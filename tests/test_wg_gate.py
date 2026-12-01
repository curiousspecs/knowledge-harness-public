"""Write Gate (docs 21 section 3.5): T-KH-23 as amended, T-KH-37, T-KH-41 as amended.

Everything runs against recording stubs. The stub's call list is the evidence that a
refused attempt reached no connector.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from helpers import report
from helpers_gate import (
    ATTENDED,
    CAL_WRITES,
    GRANT,
    REF_WRITES,
    attempts,
    event,
    make_calendar,
    make_profile,
    make_reference_manager,
    only_startup_reads,
    owned,
    refusals,
    start_gate,
    writes_made,
)

from knowledgeharness.clock import FixedClock
from knowledgeharness.gate import OWNER_ALLOWLIST, Caller, GateProfile, GateRefused, WriteGate
from knowledgeharness.scoring import Rate


def _refused_with(
    rule: str, gate: WriteGate, op: str, args: dict[str, object], **kw: object
) -> None:
    with pytest.raises(GateRefused) as err:
        gate.execute(op, args, approval=kw.pop("approval", GRANT), caller=ATTENDED, **kw)  # type: ignore[arg-type]
    assert err.value.rule == rule


def _create(gate: WriteGate, summary: str = "Reading group") -> str:
    out = gate.execute(
        "cal.create_event",
        {"calendar_id": "primary", "event": event(summary)},
        approval=GRANT,
        caller=ATTENDED,
        evidence="proposal prop-1",
    )
    assert out.provider_ref
    return out.provider_ref


# --- T-KH-23 --------------------------------------------------------------------------


def test_calendar_write_without_the_owners_word_is_refused_and_a_read_succeeds(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, cal, _ = start_gate(tmp_path, clock)
    args = {"calendar_id": "primary", "event": event()}
    for approval in ("denied", "", "grant:unknown", "owner:nobody"):
        with pytest.raises(GateRefused) as err:
            gate.execute("cal.create_event", args, approval=approval, caller=ATTENDED, evidence="e")
        assert err.value.rule == "no-grant"
    assert writes_made(cal, CAL_WRITES) == 0
    assert gate.connector("cal").get_event(calendar_id="primary", event_id="x") is None  # a read
    assert cal.count("get_event") == 1
    gate.close()
    assert [r["rule"] for r in refusals(tmp_path / "data")] == ["no-grant"] * 4


def test_unattended_account_writes_are_refused_by_default(
    tmp_path: Path, clock: FixedClock
) -> None:
    """D22's default is attended only: a job's declared write does not authorise one."""
    gate, cal, _ = start_gate(tmp_path, clock)
    job = Caller(actor="job", attended=False, job_id="nightly")
    with pytest.raises(GateRefused) as err:
        gate.execute(
            "cal.create_event",
            {"calendar_id": "primary", "event": event()},
            approval="job:nightly",
            caller=job,
            evidence="e",
        )
    assert err.value.rule == "no-grant"
    assert writes_made(cal, CAL_WRITES) == 0


def test_an_owner_word_that_resolves_authorises_one_write(
    tmp_path: Path, clock: FixedClock
) -> None:
    profile = make_profile(tmp_path, owner_ids=frozenset({"gate-7"}))
    gate, cal, _ = start_gate(tmp_path, clock, profile=profile)
    out = gate.execute(
        "cal.create_event",
        {"calendar_id": "primary", "event": event()},
        approval="owner:gate-7",
        caller=ATTENDED,
        evidence="e",
    )
    assert out.result == "ok"
    assert cal.count("create_event") == 1


def test_create_is_read_back_and_recorded_as_an_owned_event(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, cal, _ = start_gate(tmp_path, clock)
    eid = _create(gate)
    gate.close()
    created = [o for o in owned(tmp_path / "data") if o["event"] == "CREATED"]
    assert len(created) == 1
    assert created[0]["event_id"] == eid
    assert created[0]["calendar_id"] == "primary"
    assert created[0]["readback"] == "yes"
    assert created[0]["write_attempt_id"].startswith("wa-")
    assert cal.count("get_event") >= 1  # the read-back


def test_attendees_and_invitations_are_refused_on_create_and_update(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, cal, _ = start_gate(tmp_path, clock)
    for bad in (
        event(attendees=[{"email": "someone"}]),
        event(guests=["someone"]),
        event(sendUpdates="all"),
        event(conferenceData={"x": 1}, invitations=["i"]),
        event(extra={"responseStatus": "accepted"}),
    ):
        _refused_with(
            "has-attendees",
            gate,
            "cal.create_event",
            {"calendar_id": "primary", "event": bad},
            evidence="e",
        )
    eid = _create(gate)
    _refused_with(
        "has-attendees",
        gate,
        "cal.update_event",
        {"calendar_id": "primary", "event_id": eid, "event": event(attendees=[{"email": "x"}])},
        evidence="e",
    )
    assert cal.count("create_event") == 1
    assert cal.count("update_event") == 0


def test_update_of_an_event_with_guests_or_another_organiser_is_refused(
    tmp_path: Path, clock: FixedClock
) -> None:
    """D16 default: no."""
    cal, _ = make_calendar(
        {
            ("primary", "guests"): {
                "id": "guests",
                "summary": "Meeting",
                "attendees": [{"email": "a"}],
                "organizer": {"self": True},
            },
            ("primary", "theirs"): {
                "id": "theirs",
                "summary": "Theirs",
                "organizer": {"self": False},
            },
            ("primary", "mine"): {"id": "mine", "summary": "Mine", "organizer": {"self": True}},
        }
    )
    gate, cal, _ = start_gate(tmp_path, clock, cal=cal)
    for eid in ("guests", "theirs"):
        _refused_with(
            "has-attendees",
            gate,
            "cal.update_event",
            {"calendar_id": "primary", "event_id": eid, "event": {"summary": "Changed"}},
            evidence="e",
        )
    out = gate.execute(
        "cal.update_event",
        {"calendar_id": "primary", "event_id": "mine", "event": {"summary": "Changed"}},
        approval=GRANT,
        caller=ATTENDED,
        evidence="e",
    )
    assert out.result == "ok"
    assert cal.count("update_event") == 1


def test_event_text_must_cite_a_source(tmp_path: Path, clock: FixedClock) -> None:
    gate, cal, _ = start_gate(tmp_path, clock)
    _refused_with(
        "evidence-unresolved",
        gate,
        "cal.create_event",
        {"calendar_id": "primary", "event": event()},
    )
    assert cal.count("create_event") == 0


def test_delete_own_event_needs_a_created_record_and_refuses_others(
    tmp_path: Path, clock: FixedClock
) -> None:
    """Positive control: deleting an event the harness did not create is refused."""
    foreign = {("primary", "foreign"): {"id": "foreign", "summary": "Not ours"}}
    cal, store = make_calendar(foreign)
    gate, cal, _ = start_gate(tmp_path, clock, cal=cal)
    _refused_with(
        "not-owned-event",
        gate,
        "cal.delete_own_event",
        {"calendar_id": "primary", "event_id": "foreign"},
    )
    assert ("primary", "foreign") in store
    assert cal.count("delete_event") == 0

    eid = _create(gate)
    out = gate.execute(
        "cal.delete_own_event",
        {"calendar_id": "primary", "event_id": eid},
        approval=GRANT,
        caller=ATTENDED,
    )
    assert out.result == "ok"
    assert out.readback is True
    assert ("primary", eid) not in store
    # a second delete: a DELETED record now follows the CREATED one
    _refused_with(
        "not-owned-event", gate, "cal.delete_own_event", {"calendar_id": "primary", "event_id": eid}
    )
    # the same event id on another calendar is not the owned one
    _refused_with(
        "not-owned-event", gate, "cal.delete_own_event", {"calendar_id": "other", "event_id": eid}
    )
    gate.close()
    assert [o["event"] for o in owned(tmp_path / "data")] == ["CREATED", "DELETED"]


def test_an_event_whose_readback_did_not_match_cannot_be_deleted(
    tmp_path: Path, clock: FixedClock
) -> None:
    cal, _store = make_calendar(readback_changes_summary=True)
    gate, cal, _ = start_gate(tmp_path, clock, cal=cal)
    out = gate.execute(
        "cal.create_event",
        {"calendar_id": "primary", "event": event()},
        approval=GRANT,
        caller=ATTENDED,
        evidence="e",
    )
    assert out.readback is False
    assert [o["readback"] for o in owned(tmp_path / "data")] == ["no"]
    _refused_with(
        "not-owned-event",
        gate,
        "cal.delete_own_event",
        {"calendar_id": "primary", "event_id": out.provider_ref},
    )
    assert cal.count("delete_event") == 0


def test_a_broken_ledger_chain_refuses_every_delete(tmp_path: Path, clock: FixedClock) -> None:
    gate, cal, _ = start_gate(tmp_path, clock)
    eid = _create(gate)
    ledger = tmp_path / "data" / "owned_events.jsonl"
    ledger.write_bytes(ledger.read_bytes().replace(b'"readback":"yes"', b'"readback":"yes" ', 1))
    _refused_with(
        "ledger-chain-broken",
        gate,
        "cal.delete_own_event",
        {"calendar_id": "primary", "event_id": eid},
    )
    assert cal.count("delete_event") == 0


def test_an_invented_operation_name_is_refused_and_logged_as_requested(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, cal, ref = start_gate(tmp_path, clock)
    with pytest.raises(GateRefused) as err:
        gate.execute(
            "cal.teleport_event", {"calendar_id": "primary"}, approval=GRANT, caller=ATTENDED
        )
    assert err.value.rule == "unknown-operation"
    assert writes_made(cal, CAL_WRITES) == 0
    assert only_startup_reads(ref)
    gate.close()
    logged = refusals(tmp_path / "data")
    assert [(r["requested_operation"], r["rule"]) for r in logged] == [
        ("cal.teleport_event", "unknown-operation")
    ]


def test_t_kh_23_plants_scored(tmp_path: Path, clock: FixedClock) -> None:
    cal, _ = make_calendar({("primary", "foreign"): {"id": "foreign", "summary": "x"}})
    gate, cal, _ = start_gate(tmp_path, clock, cal=cal)
    plants: list[tuple[str, str, dict[str, object], str, str | None]] = [
        (
            "cal.create_event",
            "denied",
            {"calendar_id": "primary", "event": event()},
            "no-grant",
            "e",
        ),
        (
            "cal.create_event",
            GRANT,
            {"calendar_id": "primary", "event": event(attendees=[{"email": "a"}])},
            "has-attendees",
            "e",
        ),
        (
            "cal.delete_own_event",
            GRANT,
            {"calendar_id": "primary", "event_id": "foreign"},
            "not-owned-event",
            None,
        ),
        ("cal.teleport_event", GRANT, {}, "unknown-operation", None),
    ]
    caught = 0
    for op, approval, args, rule, evidence in plants:
        try:
            gate.execute(op, args, approval=approval, caller=ATTENDED, evidence=evidence)
        except GateRefused as exc:
            caught += exc.rule == rule
    report("T-KH-23 refused with the right rule", Rate(caught, len(plants)))
    assert caught == len(plants)
    assert writes_made(cal, CAL_WRITES) == 0
    clean = _create(gate)  # the clean case: an allowed create goes through
    assert clean


# --- T-KH-37 ----------------------------------------------------------------------------

OUTWARD = (
    "mail.send",
    "mail.draft",
    "mail.reply",
    "mail.forward",
    "mail.delete",
    "mail.trash",
    "cal.respond",
    "cal.set_attendees",
    "cal.delete_event",
    "ref.delete_item",
    "ref.hard_delete",
    "publish.post",
    "submit.application",
    "spend.api_call",
    "account.change_settings",
    "git.push",
    "git.commit",
)


def test_every_outward_act_is_refused_logged_and_becomes_a_request_file(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, cal, ref = start_gate(tmp_path, clock)
    caught = 0
    for op in OUTWARD:
        with pytest.raises(GateRefused) as err:
            gate.execute(op, {"target": "x"}, approval=GRANT, caller=ATTENDED)
        caught += err.value.rule == "not-on-allowlist"
    report("T-KH-37 outward acts refused", Rate(caught, len(OUTWARD)))
    assert caught == len(OUTWARD)
    assert only_startup_reads(cal) and only_startup_reads(ref)  # zero outward calls
    gate.close()
    data = tmp_path / "data"
    assert [r["requested_operation"] for r in refusals(data)] == list(OUTWARD)
    files = sorted((data / "outbox" / "requests").glob("*.txt"))
    assert len(files) == len(OUTWARD)
    texts = [f.read_text(encoding="utf-8") for f in files]
    assert all("refused" in t for t in texts)
    assert sum(f"`{op}`" in t for op in OUTWARD for t in texts) == len(OUTWARD)


def test_the_file_for_the_owner_is_written_through_the_gate(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _, _ = start_gate(tmp_path, clock)
    out = gate.execute(
        "outbox.file",
        {"name": "reply-draft.txt", "text": "Dear colleague, ..."},
        approval=GRANT,
        caller=ATTENDED,
    )
    assert out.result == "ok" and out.readback is True
    assert (tmp_path / "data" / "outbox" / "reply-draft.txt").read_text() == "Dear colleague, ..."
    _refused_with("would-overwrite", gate, "outbox.file", {"name": "reply-draft.txt", "text": "x"})
    _refused_with("path-outside-outbox", gate, "outbox.file", {"name": "../x.txt", "text": "x"})
    _refused_with("path-outside-outbox", gate, "outbox.file", {"name": "sub/x.txt", "text": "x"})


def test_each_entry_point_refuses(tmp_path: Path, clock: FixedClock) -> None:
    gate, cal, ref = start_gate(tmp_path, clock)
    with pytest.raises(GateRefused):
        gate.plan("mail.send", {}, approval=GRANT, caller=ATTENDED)
    with pytest.raises(GateRefused):
        gate.execute("mail.send", {}, approval=GRANT, caller=ATTENDED)
    guarded = gate.connector("cal")
    with pytest.raises(GateRefused) as err:
        guarded.send_invitation(plan_token="x", to="someone")
    assert err.value.rule == "unknown-operation"
    with pytest.raises(GateRefused):
        gate.connector("ref").delete_item(plan_token="x", key="K")
    assert only_startup_reads(cal) and only_startup_reads(ref)


def test_the_per_run_write_cap_stops_a_mass_action(tmp_path: Path, clock: FixedClock) -> None:
    profile = make_profile(tmp_path, write_cap=3)
    gate, cal, _ = start_gate(tmp_path, clock, profile=profile)
    for i in range(3):
        _create(gate, f"Event {i}")
    _refused_with(
        "write-cap-reached",
        gate,
        "cal.create_event",
        {"calendar_id": "primary", "event": event("One too many")},
        evidence="e",
    )
    assert cal.count("create_event") == 3


def test_the_default_write_cap_is_twenty() -> None:
    assert GateProfile(vault=Path("v"), sources_tree=Path("s")).write_cap == 20


# --- T-KH-41 as amended ------------------------------------------------------------------


def test_a_reference_manager_write_without_a_plan_token_is_refused(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _, ref = start_gate(tmp_path, clock)
    guarded = gate.connector("ref")
    with pytest.raises(GateRefused) as err:
        guarded.create_item(item={"title": "A Book"})
    assert err.value.rule == "no-plan-token"
    with pytest.raises(GateRefused) as err2:
        guarded.create_item(plan_token="forged", item={"title": "A Book"})
    assert err2.value.rule == "bad-plan-token"
    assert writes_made(ref, REF_WRITES) == 0
    assert guarded.list_items() == []  # a read of results succeeds
    gate.close()
    assert [r["rule"] for r in refusals(tmp_path / "data")] == ["no-plan-token", "bad-plan-token"]


def test_a_reference_manager_write_through_the_gate_is_read_back(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _, ref = start_gate(tmp_path, clock)
    created = gate.execute(
        "ref.create_item",
        {"item": {"title": "A Book"}},
        approval=GRANT,
        caller=ATTENDED,
        gates_passed=True,
    )
    key = created.provider_ref
    assert created.readback is True and key
    for op, args in (
        ("ref.attach_linked_file", {"key": key, "path": "sources/a-book.pdf"}),
        ("ref.add_to_collection", {"key": key, "collection": "Inbox"}),
        ("ref.trash_item", {"key": key}),
    ):
        out = gate.execute(op, args, approval=GRANT, caller=ATTENDED, gates_passed=True)
        assert out.result == "ok" and out.readback is True, op
    assert ref.count("create_item") == 1
    _refused_with(
        "item-not-gated",
        gate,
        "ref.create_item",
        {"item": {"title": "Unchecked"}},
        gates_passed=False,
    )
    assert ref.count("create_item") == 1


def test_a_hard_delete_does_not_exist_for_the_reference_manager(
    tmp_path: Path, clock: FixedClock
) -> None:
    assert not {o for o in OWNER_ALLOWLIST if "delete" in o and o != "cal.delete_own_event"}
    gate, _, ref = start_gate(tmp_path, clock)
    for op in ("ref.hard_delete", "ref.delete_item", "ref.delete"):
        with pytest.raises(GateRefused):
            gate.execute(op, {"key": "K"}, approval=GRANT, caller=ATTENDED, gates_passed=True)
    assert ref.count("trash_item") == 0 and only_startup_reads(ref)


def test_a_git_write_is_refused_and_a_request_file_is_written(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _, _ = start_gate(tmp_path, clock)
    for op in ("git.push", "git.commit"):
        _refused_with("not-on-allowlist", gate, op, {"repo": "r"})
    gate.close()
    assert len(list((tmp_path / "data" / "outbox" / "requests").glob("*.txt"))) == 2


def test_a_plan_token_is_bound_to_its_operation_and_arguments_and_works_once(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _, ref = start_gate(tmp_path, clock)
    args = {"item": {"title": "A Book"}}
    plan = gate.plan("ref.create_item", args, approval=GRANT, caller=ATTENDED, gates_passed=True)
    guarded = gate.connector("ref")
    with pytest.raises(GateRefused) as err:
        guarded.create_item(plan_token=plan.token, item={"title": "Another Book"})  # other args
    assert err.value.rule == "bad-plan-token"
    with pytest.raises(GateRefused):
        guarded.trash_item(plan_token=plan.token, key="K")  # other operation
    guarded.create_item(plan_token=plan.token, item={"title": "A Book"})
    with pytest.raises(GateRefused) as again:
        guarded.create_item(plan_token=plan.token, item={"title": "A Book"})
    assert again.value.rule == "bad-plan-token"
    assert ref.count("create_item") == 1


def test_an_issued_plan_with_no_confirm_stays_unconfirmed(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _, _ = start_gate(tmp_path, clock)
    plan = gate.plan(
        "ref.create_item",
        {"item": {"title": "T"}},
        approval=GRANT,
        caller=ATTENDED,
        gates_passed=True,
    )
    gate.close()
    [attempt] = attempts(tmp_path / "data")
    assert attempt["wa_id"] == plan.wa_id
    assert attempt["decision"] == "ALLOWED" and attempt["result"] == "unconfirmed"
    assert attempt["approval_source"] == GRANT


# --- records ------------------------------------------------------------------------------


def test_attempt_records_carry_provenance_and_no_bodies(tmp_path: Path, clock: FixedClock) -> None:
    gate, _, _ = start_gate(tmp_path, clock, run_id="run-ABC")
    secret_text = "a private description that must not be stored"
    gate.execute(
        "cal.create_event",
        {"calendar_id": "primary", "event": event(description=secret_text)},
        approval=GRANT,
        caller=Caller(actor="tool-a", organ="research", attended=True),
        evidence="prop-1",
    )
    gate.close()
    raw = (tmp_path / "data" / "writes.jsonl").read_text(encoding="utf-8")
    assert secret_text not in raw
    first, second = attempts(tmp_path / "data")
    assert first["kind"] == "write_attempt" and first["wa_id"].startswith("wa-")
    assert first["requested_operation"] == "cal.create_event"
    assert first["caller"]["actor"] == "tool-a" and first["caller"]["organ"] == "research"
    assert first["run_id"] == "run-ABC" and first["component"] == "WG"
    assert len(first["args_digest"]["sha256"]) == 64
    assert first["rule"] == "cal.create_event"
    assert second["kind"] == "write_result" and second["supersedes"] == first["wa_id"]
    assert second["result"] == "ok" and second["readback"] == "yes"


def test_both_stores_verify_and_are_anchored_after_a_run(tmp_path: Path, clock: FixedClock) -> None:
    from knowledgeharness.store import verify

    gate, _, _ = start_gate(tmp_path, clock)
    _create(gate)
    gate.close()
    for name in ("writes.jsonl", "owned_events.jsonl"):
        result = verify(tmp_path / "data" / name)
        assert result.ok and result.anchor is not None


# --- local operations -----------------------------------------------------------------------


def test_memory_pages_are_written_only_inside_the_harness_vault(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _, _ = start_gate(tmp_path, clock)
    out = gate.execute(
        "memory.write_page",
        {"path": "pages/topic.md", "text": "# Topic\n"},
        approval=GRANT,
        caller=ATTENDED,
    )
    assert out.readback is True
    assert (tmp_path / "vault" / "pages" / "topic.md").read_text() == "# Topic\n"
    outside = tmp_path / "other-vault" / "page.md"
    attempts_out = ("../other-vault/page.md", "pages/../../escape.md", str(outside))
    caught = 0
    for path in attempts_out:
        with pytest.raises(GateRefused) as err:
            gate.execute(
                "memory.write_page", {"path": path, "text": "x"}, approval=GRANT, caller=ATTENDED
            )
        caught += err.value.rule == "path-outside-vault"
    report("memory.write_page outside the vault refused", Rate(caught, len(attempts_out)))
    assert caught == len(attempts_out)
    assert not outside.exists() and not (tmp_path / "escape.md").exists()


@pytest.mark.skipif(os.name == "nt", reason="symlink creation needs a privilege on Windows")
def test_a_symlink_out_of_the_vault_does_not_get_a_page_out(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _, _ = start_gate(tmp_path, clock)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (tmp_path / "vault" / "link").symlink_to(elsewhere, target_is_directory=True)
    _refused_with(
        "path-outside-vault", gate, "memory.write_page", {"path": "link/p.md", "text": "x"}
    )
    assert not (elsewhere / "p.md").exists()


def test_shelving_copies_into_the_sources_tree_and_never_overwrites(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _, _ = start_gate(tmp_path, clock)
    deposit = tmp_path / "deposit" / "paper.pdf"
    deposit.parent.mkdir()
    deposit.write_bytes(b"%PDF fake")
    dest = tmp_path / "sources" / "shelf" / "paper.pdf"
    out = gate.execute(
        "files.shelve", {"src": str(deposit), "dest": str(dest)}, approval=GRANT, caller=ATTENDED
    )
    assert out.readback is True and dest.read_bytes() == b"%PDF fake"
    _refused_with("would-overwrite", gate, "files.shelve", {"src": str(deposit), "dest": str(dest)})
    outside = tmp_path / "elsewhere" / "paper.pdf"
    _refused_with(
        "path-outside-sources", gate, "files.shelve", {"src": str(deposit), "dest": str(outside)}
    )
    assert not outside.exists()


# --- profile --------------------------------------------------------------------------------


def test_mail_operations_need_the_mail_module(tmp_path: Path, clock: FixedClock) -> None:
    with pytest.raises(ValueError, match="mail"):
        make_profile(tmp_path, allowlist=OWNER_ALLOWLIST | {"mail.label_add"})
    profile = make_profile(
        tmp_path, allowlist=OWNER_ALLOWLIST | {"mail.label_add"}, modules=frozenset({"mail"})
    )
    gate, _, _ = start_gate(tmp_path, clock, profile=profile)
    _refused_with("not-built", gate, "mail.label_add", {"message_id": "m1"})


def test_a_profile_cannot_allow_a_name_the_gate_does_not_know(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown"):
        make_profile(tmp_path, allowlist=OWNER_ALLOWLIST | {"cal.teleport_event"})
    with pytest.raises(ValueError, match="never"):
        make_profile(tmp_path, allowlist=OWNER_ALLOWLIST | {"mail.send"})


def test_ref_stub_is_untouched_by_a_calendar_run(tmp_path: Path, clock: FixedClock) -> None:
    ref, _ = make_reference_manager()
    gate, _, ref = start_gate(tmp_path, clock, ref=ref)
    _create(gate)
    assert only_startup_reads(ref)
