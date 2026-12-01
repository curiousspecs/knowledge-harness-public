"""KH-55, KH-62, KH-41 as amended: Zotero writes (create item, attach a linked file, add to a
collection, move to trash) exist only behind the Write Gate, and a hard delete does not exist.

Everything runs against `FakeZotero`, a recording stub: no write call is ever made to Zotero.
The fake records every request and fails the test on a DELETE.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from cc_rig import Sleeper, no_network  # noqa: F401
from helpers_gate import (
    ATTENDED,
    GRANT,
    attempts,
    make_calendar,
    make_profile,
    refusals,
)
from zotero_world import FakeZotero, raw_item

from knowledgeharness.clock import FixedClock
from knowledgeharness.gate import GateRefused, StartRefused, WriteGate, manifest_digest
from knowledgeharness.refsource.zotero import ZoteroClient, ZoteroError, ZoteroSource
from knowledgeharness.refsource.zotero_http import (
    LiveZoteroTransport,
    MethodRefused,
    ZoteroResponse,
    ZoteroTransportError,
)
from knowledgeharness.refsource.zotero_write import (
    ZOTERO_OPERATIONS,
    ZoteroConflict,
    ZoteroConnector,
    ZoteroWriteError,
    scopes_from_access,
)

pytestmark = pytest.mark.usefixtures("no_network")

WRITE_KEY = {"user": {}, "groups": {"30": {"library": True, "write": True}}}
RW = {"library": True, "write": True}
READ_KEY = {"user": {}, "groups": {"30": {"library": True, "write": False}}}
ITEM = {"itemType": "book", "title": "A Book", "date": "2020", "publisher": "Press"}
PDF = "C:\\Sources\\indexed\\Lee - 2015.pdf"


def make_fake(access: dict[str, Any] | None = None) -> FakeZotero:
    fake = FakeZotero(key_access=WRITE_KEY if access is None else access)
    fake.add_collection("COLL0001", "Inbox")
    fake.add(raw_item("EXIST001", "book", version=5, title="Existing"))
    return fake


def connector(fake: FakeZotero, **kw: Any) -> ZoteroConnector:
    kw.setdefault("api_key", "WRITEKEY")
    kw.setdefault("sleep", Sleeper())
    return ZoteroConnector("groups/30", fake, **kw)


def start(
    tmp_path: Path, clock: FixedClock, fake: FakeZotero | None = None, **kw: Any
) -> tuple[WriteGate, FakeZotero, ZoteroConnector]:
    fake = fake or make_fake()
    conn = kw.pop("conn", None) or connector(fake)
    profile = make_profile(
        tmp_path,
        manifest_pins={
            "cal": manifest_digest(make_calendar()[0].list_operations()),
            "ref": manifest_digest(ZOTERO_OPERATIONS),
        },
        **kw,
    )
    gate = WriteGate.start(
        profile,
        tmp_path / "data",
        {"cal": make_calendar()[0], "ref": conn},
        clock=clock,
        run_id="run-Z",
    )
    return gate, fake, conn


def run(gate: WriteGate, op: str, args: dict[str, Any], **kw: Any) -> Any:
    kw.setdefault("gates_passed", True)
    return gate.execute(op, args, approval=GRANT, caller=ATTENDED, **kw)


# -- the four writes, through the gate ---------------------------------------------------------


def test_create_attach_collect_and_trash_through_the_gate(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, fake, _ = start(tmp_path, clock)
    created = run(gate, "ref.create_item", {"item": ITEM})
    key = created.provider_ref
    assert key and created.readback is True
    post = fake.writes()[0]
    assert (post.method, post.path) == ("POST", "/groups/30/items")
    assert post.json == [ITEM]
    assert re.fullmatch(r"[0-9a-f]{32}", post.headers["zotero-write-token"])

    attached = run(gate, "ref.attach_linked_file", {"key": key, "path": PDF})
    assert attached.readback is True
    child = fake.writes()[1].json[0]
    assert child == {
        "itemType": "attachment", "parentItem": key, "linkMode": "linked_file",
        "title": "Lee - 2015.pdf", "path": PDF, "contentType": "application/pdf", "tags": [],
    }  # fmt: skip

    seen_version = fake.items[key]["data"]["version"]
    added = run(gate, "ref.add_to_collection", {"key": key, "collection": "COLL0001"})
    assert added.readback is True
    patch = fake.writes()[2]
    assert (patch.method, patch.path, patch.json) == (
        "PATCH", f"/groups/30/items/{key}", {"collections": ["COLL0001"]},
    )  # fmt: skip
    assert patch.headers["if-unmodified-since-version"] == str(seen_version)

    trashed = run(gate, "ref.trash_item", {"key": key})
    assert trashed.readback is True
    assert fake.writes()[3].json == {"deleted": 1}
    assert fake.items[key]["data"]["deleted"] == 1  # still there: trash, not delete
    assert {r.method for r in fake.requests} <= {"GET", "POST", "PATCH"}
    for req in fake.writes():
        assert req.headers["zotero-api-key"] == "WRITEKEY"
        assert "WRITEKEY" not in req.url and "WRITEKEY" not in (req.body or b"").decode()
    gate.close()
    done = [a for a in attempts(tmp_path / "data") if a.get("kind") == "write_result"]
    assert [d["readback"] for d in done] == ["yes"] * 4


def test_each_write_takes_a_new_write_token(tmp_path: Path, clock: FixedClock) -> None:
    gate, fake, _ = start(tmp_path, clock)
    run(gate, "ref.create_item", {"item": ITEM})
    run(gate, "ref.create_item", {"item": {**ITEM, "title": "Another"}})
    tokens = [r.headers["zotero-write-token"] for r in fake.writes()]
    assert len(set(tokens)) == 2


def test_get_item_is_a_flat_record_with_children_collections_and_trash_state(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, fake, conn = start(tmp_path, clock)
    key = run(gate, "ref.create_item", {"item": ITEM}).provider_ref
    run(gate, "ref.attach_linked_file", {"key": key, "path": PDF})
    got = conn.get_item(key=key)
    assert got["key"] == key and got["itemType"] == "book" and got["title"] == "A Book"
    assert got["linked_files"] == [PDF] and got["collections"] == [] and got["deleted"] is False
    assert conn.get_item(key="ZZZZZZZZ") is None
    assert {r.method for r in fake.gets()} == {"GET"}


# -- every write without a plan token is refused  ---

UNPLANNED = [
    ("create_item", {"item": ITEM}),
    ("attach_linked_file", {"key": "EXIST001", "path": PDF}),
    ("add_to_collection", {"key": "EXIST001", "collection": "COLL0001"}),
    ("trash_item", {"key": "EXIST001"}),
]


@pytest.mark.parametrize(("method", "kwargs"), UNPLANNED)
def test_a_write_without_a_plan_token_is_refused_and_reaches_nothing(
    method: str, kwargs: dict[str, Any], tmp_path: Path, clock: FixedClock
) -> None:
    gate, fake, _ = start(tmp_path, clock)
    before = len(fake.requests)
    with pytest.raises(GateRefused) as err:
        getattr(gate.connector("ref"), method)(**kwargs)
    assert err.value.rule == "no-plan-token"
    assert len(fake.requests) == before and fake.writes() == []
    gate.close()
    assert [r["rule"] for r in refusals(tmp_path / "data")] == ["no-plan-token"]


@pytest.mark.parametrize(("method", "kwargs"), UNPLANNED)
def test_a_token_for_another_operation_or_used_twice_is_refused(
    method: str, kwargs: dict[str, Any], tmp_path: Path, clock: FixedClock
) -> None:
    gate, fake, _ = start(tmp_path, clock)
    plan = gate.plan("ref.trash_item", {"key": "OTHER001"}, approval=GRANT, caller=ATTENDED,
                     gates_passed=True)  # fmt: skip
    if method == "trash_item":
        plan = gate.plan("ref.create_item", {"item": ITEM}, approval=GRANT, caller=ATTENDED,
                         gates_passed=True)  # fmt: skip
    with pytest.raises(GateRefused) as err:
        getattr(gate.connector("ref"), method)(plan_token=plan.token, **kwargs)
    assert err.value.rule == "bad-plan-token"
    assert fake.writes() == []


def test_a_write_through_the_gate_still_needs_the_items_gates_to_have_passed(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, fake, _ = start(tmp_path, clock)
    with pytest.raises(GateRefused) as err:
        run(gate, "ref.create_item", {"item": ITEM}, gates_passed=False)
    assert err.value.rule == "item-not-gated" and fake.writes() == []


def test_reads_through_the_gate_need_no_token(tmp_path: Path, clock: FixedClock) -> None:
    gate, fake, _ = start(tmp_path, clock)
    ref = gate.connector("ref")
    assert ref.get_item(key="EXIST001")["title"] == "Existing"
    assert [i["key"] for i in ref.list_items()] == ["EXIST001"]
    assert [c["key"] for c in ref.list_collections()] == ["COLL0001"]
    assert fake.writes() == []


# -- a hard delete does not exist  ---

DELETE_WORDS = re.compile(r"delete|purge|erase|destroy|remove|hard|empty_trash|wipe", re.IGNORECASE)


def test_no_class_of_the_adapter_has_a_delete_operation() -> None:
    fake = make_fake()
    for obj in (connector(fake), ZoteroSource("groups/30", fake), ZoteroClient("groups/30", fake)):
        names = [n for n in dir(obj) if not n.startswith("_")]
        assert not [n for n in names if DELETE_WORDS.search(n)], (type(obj), names)
    assert not [o for o in ZOTERO_OPERATIONS if DELETE_WORDS.search(o)]


def test_the_manifest_lists_what_the_connector_offers_and_nothing_else() -> None:
    conn = connector(make_fake())
    offered = {n for n in dir(conn) if not n.startswith("_") and callable(getattr(conn, n))}
    assert offered - {"list_operations"} == set(conn.list_operations()) == set(ZOTERO_OPERATIONS)
    writes = {"create_item", "attach_linked_file", "add_to_collection", "trash_item"}
    assert set(ZOTERO_OPERATIONS) >= writes | {"get_item", "list_items", "token_scopes"}


@pytest.mark.parametrize(
    "op", ["ref.hard_delete", "ref.delete_item", "ref.delete", "ref.empty_trash"]
)
def test_a_delete_through_the_gate_is_refused(op: str, tmp_path: Path, clock: FixedClock) -> None:
    gate, fake, _ = start(tmp_path, clock)
    with pytest.raises(GateRefused):
        run(gate, op, {"key": "EXIST001"})
    assert fake.writes() == []


@pytest.mark.parametrize("method", ["delete_item", "hard_delete", "delete", "empty_trash"])
def test_a_delete_method_on_the_guarded_connector_is_refused(
    method: str, tmp_path: Path, clock: FixedClock
) -> None:
    gate, fake, _ = start(tmp_path, clock)
    with pytest.raises(GateRefused):
        getattr(gate.connector("ref"), method)(key="EXIST001")
    assert fake.writes() == []


@pytest.mark.parametrize("method", ["DELETE", "delete", "PUT", "HEAD"])
def test_the_client_never_sends_any_method_but_get_post_and_patch(method: str) -> None:
    fake = make_fake()
    client = ZoteroClient("groups/30", fake, api_key="K", sleep=Sleeper())
    with pytest.raises(MethodRefused):
        client.call(method, "items/EXIST001")
    assert fake.requests == []


def test_the_live_transport_refuses_delete_and_other_hosts_before_any_socket() -> None:
    live = LiveZoteroTransport()
    with pytest.raises(ZoteroTransportError, match="DELETE"):
        live.send("DELETE", "https://api.zotero.org/groups/30/items/EXIST001", {}, None)
    with pytest.raises(ZoteroTransportError, match="host"):
        live.get("https://example.org/groups/30/items", {})
    with pytest.raises(ZoteroTransportError, match="host"):
        live.send("POST", "https://example.org/groups/30/items", {}, b"[]")


# -- what the connector itself refuses (before any request)  ---


@pytest.mark.parametrize(
    "item",
    [
        {"itemType": "attachment", "title": "a.pdf"},
        {"itemType": "note", "note": "<p>x</p>"},
        {"itemType": "annotation"},
        {"title": "no type"},
        {"itemType": "book", "title": "T", "deleted": 1},
        {"itemType": "book", "title": "T", "key": "ABCD1234"},
        {"itemType": "book", "title": "T", "parentItem": "ABCD1234"},
        {"itemType": "book", "title": "T", "collections": ["Inbox"]},
        "not a mapping",
    ],
)  # fmt: skip
def test_create_item_refuses_what_must_not_be_created(item: Any) -> None:
    fake = make_fake()
    with pytest.raises(ZoteroWriteError):
        connector(fake).create_item(item=item)
    assert fake.requests == []


@pytest.mark.parametrize(
    "path",
    [
        "Sources/a.pdf", "a.pdf", "..\\a.pdf", "C:a.pdf", "C:\\Sources\\a<b>.pdf",
        "C:\\Sources\\what?.pdf", "C:\\Sources\\a\x00.pdf", "C:\\" + "x" * 260 + ".pdf", "",
    ],
)  # fmt: skip
def test_attach_refuses_a_path_that_is_relative_illegal_or_too_long(path: str) -> None:
    fake = make_fake()
    with pytest.raises(ZoteroWriteError):
        connector(fake).attach_linked_file(key="EXIST001", path=path)
    assert fake.writes() == []


@pytest.mark.parametrize("path", [PDF, "\\\\server\\share\\a.epub", "/home/x/Sources/a.pdf"])
def test_attach_accepts_absolute_windows_unc_and_posix_paths(path: str) -> None:
    fake = make_fake()
    connector(fake).attach_linked_file(key="EXIST001", path=path)
    assert fake.writes()[0].json[0]["path"] == path


def test_attach_content_types() -> None:
    fake = make_fake()
    conn = connector(fake)
    for name in ("a.pdf", "b.epub", "c.txt", "d.unknown"):
        conn.attach_linked_file(key="EXIST001", path=f"/s/{name}")
    types = [w.json[0]["contentType"] for w in fake.writes()]
    assert types == [
        "application/pdf",
        "application/epub+zip",
        "text/plain",
        "application/octet-stream",
    ]


def test_attach_to_a_missing_parent_is_refused_without_a_write() -> None:
    fake = make_fake()
    with pytest.raises(ZoteroWriteError, match="not found"):
        connector(fake).attach_linked_file(key="ZZZZZZZZ", path=PDF)
    assert fake.writes() == []


@pytest.mark.parametrize("collection", ["Inbox", "", "coll0001", "COLL00012"])
def test_add_to_collection_takes_a_collection_key_only(collection: str) -> None:
    fake = make_fake()
    with pytest.raises(ZoteroWriteError):
        connector(fake).add_to_collection(key="EXIST001", collection=collection)
    assert fake.writes() == []


def test_add_to_an_unknown_collection_or_item_is_refused_without_a_write() -> None:
    fake = make_fake()
    conn = connector(fake)
    with pytest.raises(ZoteroWriteError, match="not found"):
        conn.add_to_collection(key="EXIST001", collection="NOSUCHKY")
    with pytest.raises(ZoteroWriteError, match="not found"):
        conn.add_to_collection(key="ZZZZZZZZ", collection="COLL0001")
    assert fake.writes() == []


def test_add_keeps_existing_collections_and_is_a_no_op_when_already_a_member() -> None:
    fake = make_fake()
    fake.add_collection("COLL0002", "Other")
    fake.items["EXIST001"]["data"]["collections"] = ["COLL0002"]
    conn = connector(fake)
    conn.add_to_collection(key="EXIST001", collection="COLL0001")
    assert fake.writes()[0].json == {"collections": ["COLL0002", "COLL0001"]}
    conn.add_to_collection(key="EXIST001", collection="COLL0001")
    assert len(fake.writes()) == 1


def test_trash_is_a_no_op_when_already_in_the_trash_and_refused_for_an_unknown_item() -> None:
    fake = make_fake()
    conn = connector(fake)
    conn.trash_item(key="EXIST001")
    conn.trash_item(key="EXIST001")
    assert len(fake.writes()) == 1
    with pytest.raises(ZoteroWriteError, match="not found"):
        conn.trash_item(key="ZZZZZZZZ")


# -- what Zotero does (versions, failures, no hidden retries)  ---


def test_a_change_made_by_someone_else_in_between_is_a_conflict_and_changes_nothing() -> None:
    fake = make_fake()

    def someone_else(f: FakeZotero, key: str) -> None:
        f.items[key]["data"]["version"] += 1

    fake.before_patch = someone_else
    with pytest.raises(ZoteroConflict):
        connector(fake).trash_item(key="EXIST001")
    assert "deleted" not in fake.items["EXIST001"]["data"]
    assert len([w for w in fake.writes() if w.method == "PATCH"]) == 1  # not retried


def test_a_create_zotero_refuses_in_its_failed_section_is_an_error_naming_the_field() -> None:
    fake = make_fake()
    with pytest.raises(ZoteroWriteError, match="bogus"):
        connector(fake).create_item(item={**ITEM, "bogus": "x"})
    assert not [k for k in fake.items if k.startswith("NEW")]


def test_a_dead_network_on_a_write_is_one_attempt_and_an_error() -> None:
    class Dies:
        def __init__(self) -> None:
            self.sent = 0

        def get(self, url: str, headers: Any = None) -> ZoteroResponse:
            return ZoteroResponse(200, {"content-type": "application/json"}, b"[]")

        def send(self, *a: Any, **k: Any) -> ZoteroResponse:
            self.sent += 1
            raise ZoteroTransportError("network unreachable (test)")

    dead = Dies()
    with pytest.raises(ZoteroWriteError, match="network unreachable"):
        ZoteroConnector("groups/30", dead, api_key="K", sleep=Sleeper()).create_item(item=ITEM)  # type: ignore[arg-type]
    assert dead.sent == 1


@pytest.mark.parametrize("status", [429, 500, 503])
def test_a_rate_limit_or_server_error_on_a_write_is_not_retried(status: int) -> None:
    fake = make_fake()
    fake.fail[("POST", "/groups/30/items")] = (status, b"busy")
    with pytest.raises(ZoteroWriteError, match=str(status)):
        connector(fake).create_item(item=ITEM)
    assert len(fake.writes()) == 1


def test_a_write_the_account_does_not_show_back_is_recorded_as_not_read_back(
    tmp_path: Path, clock: FixedClock
) -> None:
    fake = make_fake()
    fake.drop_collection_on_patch = True
    gate, _, _ = start(tmp_path, clock, fake)
    out = run(gate, "ref.add_to_collection", {"key": "EXIST001", "collection": "COLL0001"})
    assert out.readback is False
    gate.close()
    assert [
        a["readback"] for a in attempts(tmp_path / "data") if a.get("kind") == "write_result"
    ] == ["no"]


def test_an_error_from_the_connector_is_recorded_by_the_gate(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _fake, _ = start(tmp_path, clock)
    with pytest.raises(ZoteroWriteError):
        run(gate, "ref.create_item", {"item": {**ITEM, "bogus": "x"}})
    gate.close()
    results = [a for a in attempts(tmp_path / "data") if a.get("kind") == "write_result"]
    assert len(results) == 1 and results[0]["result"].startswith("error:ZoteroWriteError")


# -- start checks: manifest and token scopes  ---


def test_the_connectors_scopes_are_read_back_from_the_key() -> None:
    assert connector(make_fake(WRITE_KEY)).token_scopes() == ["library.read", "library.write"]
    assert connector(make_fake(READ_KEY)).token_scopes() == ["library.read"]


def test_no_key_means_public_read_and_no_request() -> None:
    fake = make_fake()
    assert ZoteroConnector("groups/30", fake, sleep=Sleeper()).token_scopes() == ["library.read"]
    assert fake.requests == []


@pytest.mark.parametrize(
    ("access", "library", "extra"),
    [
        ({"user": {"library": True, "write": True}, "groups": {"30": RW}},
         "groups/30", {"user-library.read", "user-library.write"}),
        ({"user": {"files": True, "notes": True}, "groups": {"30": RW}},
         "groups/30", {"files", "notes"}),
        ({"user": {}, "groups": {"all": {"library": True, "write": True}}},
         "groups/30", {"all-groups.read", "all-groups.write"}),
        ({"user": {}, "groups": {"30": {"library": True, "write": True}, "31": {"library": True}}},
         "groups/30", {"other-groups.read"}),
        ({"user": {"library": True, "write": True}, "groups": {"5": {"library": True}}},
         "users/1", {"groups.read"}),
    ],
)  # fmt: skip
def test_wider_keys_report_the_extra_scopes(
    access: dict[str, Any], library: str, extra: set[str]
) -> None:
    got = set(scopes_from_access(access, library, user_id=1))
    assert extra <= got
    assert got & {"library.read", "library.write"}


def test_a_key_wider_than_the_profile_allows_refuses_the_start(
    tmp_path: Path, clock: FixedClock
) -> None:
    wide = {"user": {"library": True, "write": True, "files": True},
            "groups": {"30": {"library": True, "write": True}}}  # fmt: skip
    with pytest.raises(StartRefused, match="wider"):
        start(tmp_path, clock, make_fake(wide))


def test_a_key_zotero_rejects_refuses_the_start(tmp_path: Path, clock: FixedClock) -> None:
    fake = make_fake()
    fake.key_access = None
    with pytest.raises(StartRefused, match="scopes cannot be read"):
        start(tmp_path, clock, fake)


def test_a_changed_manifest_refuses_the_start(
    tmp_path: Path, clock: FixedClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    conn = connector(make_fake())
    monkeypatch.setattr(conn, "list_operations", lambda: [*ZOTERO_OPERATIONS, "hard_delete"])
    with pytest.raises(StartRefused, match="manifest changed"):
        start(tmp_path, clock, conn=conn)


def test_an_error_message_never_holds_the_key() -> None:
    fake = make_fake()
    fake.fail[("POST", "/groups/30/items")] = (403, b"Forbidden WRITEKEY")
    with pytest.raises(ZoteroError) as err:
        connector(fake).create_item(item=ITEM)
    assert "WRITEKEY" not in str(err.value)
