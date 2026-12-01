"""KH-45: the harness's own to-do store is a source for the Unified Reader, in the normalised
item shape, with a known-positive probe like any other source."""

from __future__ import annotations

from pathlib import Path

from helpers_todos import WINDOW, make_store, open_reader

from knowledgeharness.reader.items import Canary
from knowledgeharness.todos.reader import TodoStoreAdapter


def test_the_store_is_read_in_the_normalised_shape_and_the_canary_is_seen(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    adapter = TodoStoreAdapter(store, "todo:main/FX")
    reader = open_reader(tmp_path)
    reader.register(adapter, canary=Canary("FX-001"))
    result = reader.read(WINDOW)
    reader.close()
    (receipt,) = result.receipts
    assert receipt.outcome == "READ-WITH-ITEMS" and receipt.probe["seen"] is True
    assert len(result.items) == 17
    item = next(i for i in result.items if i.source_id == "FX-003")
    assert item.item_kind == "todo" and item.source == "todo:main/FX" and item.untrusted is False
    assert (item.due, item.status, item.src, item.cal) == (
        "2026-11-19",
        "open",
        "cal:evt-b02",
        "evt-b02",
    )
    done = next(i for i in result.items if i.source_id == "FX-013")
    assert done.status == "done" and done.evidence == 'mail:"registration confirmed"'
    checked = next(i for i in result.items if i.source_id == "FX-007")
    assert checked.checked is True and checked.status == "in-progress"


def test_a_store_with_no_list_is_empty_not_unread(tmp_path: Path) -> None:
    from helpers_todos import NOON

    from knowledgeharness.clock import FixedClock
    from knowledgeharness.todos import TodoStore

    store = TodoStore(tmp_path / "none", clock=FixedClock(NOON))
    reader = open_reader(tmp_path)
    reader.register(TodoStoreAdapter(store, "todo:main/FX"), canary=None)
    (receipt,) = reader.read(WINDOW).receipts
    reader.close()
    assert receipt.outcome == "PARTIAL" and "no canary" in receipt.cause  # no canary: never "clean"
