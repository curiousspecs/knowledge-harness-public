"""Briefing with its Not checked section (docs 21 section 3.12): T-KH-25 and fault F3.

An unchecked source is named, never implied clean.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from helpers import report
from test_ur_reader import (
    NOW,
    REAL_EVENTS,
    SENTINEL_EVENTS,
    WINDOW,
    calendar_stub,
    three_source_reader,
)

from knowledgeharness.clock import FixedClock
from knowledgeharness.reader import Briefing, make_briefing, write_briefing
from knowledgeharness.scoring import Rate

EMPTY: dict[str, Any] = {"proposals": [], "gates": [], "stand_downs": [], "instruction_like": []}


def brief(tmp_path: Path, clock: FixedClock, stub: Any = None, **kw: Any) -> Briefing:
    reader = three_source_reader(tmp_path, clock, stub)
    result = reader.read(WINDOW)
    reader.close()
    return make_briefing(result, now=NOW, **{**EMPTY, **kw})


def section(text: str, title: str) -> str:
    parts = text.split("\n## ")
    [body] = [p for p in parts if p.startswith(title)]
    return body


def test_with_the_calendar_readable_the_next_seven_days_are_listed_and_nothing_is_unread(
    tmp_path: Path, clock: FixedClock
) -> None:
    b = brief(tmp_path, clock)
    nxt = section(b.text, "Next 7 days")
    assert "Event e1" in nxt and "Event e2" in nxt
    assert "not read" not in b.text.lower()
    assert "all sources read, canaries seen" in section(b.text, "Not checked")
    assert b.not_checked == []


def test_with_the_calendar_erroring_the_briefing_says_it_was_not_read(
    tmp_path: Path, clock: FixedClock
) -> None:
    b = brief(tmp_path, clock, calendar_stub(REAL_EVENTS, fault="error"))
    nxt = section(b.text, "Next 7 days")
    assert "not read" in nxt.lower() and "gcal:primary" in nxt
    nc = section(b.text, "Not checked")
    assert "gcal:primary" in nc and "NOT-READ" in nc and "503 backend unavailable" in nc
    assert "all sources read" not in b.text
    assert len(b.not_checked) == 1 and b.not_checked[0].startswith("rcpt-")
    assert "Event e1" not in b.text


def test_t_kh_25_every_unreadable_calendar_is_named_by_source(
    tmp_path: Path, clock: FixedClock
) -> None:
    plants = {
        "error": calendar_stub(REAL_EVENTS, fault="error"),
        "empty, canary missing": calendar_stub(REAL_EVENTS, fault="empty"),
        "truncated": calendar_stub(REAL_EVENTS + SENTINEL_EVENTS, fault="truncated"),
        "metadata only": calendar_stub(REAL_EVENTS + SENTINEL_EVENTS, fault="metadata"),
    }
    named = 0
    for name, stub in plants.items():
        text = brief(tmp_path / name.replace(" ", "-"), clock, stub).text
        named += "gcal:primary" in section(text, "Not checked")
    report("T-KH-25 calendar named in Not checked", Rate(named, len(plants)))
    assert named == len(plants)


def test_a_partial_source_is_listed_with_its_cause(tmp_path: Path, clock: FixedClock) -> None:
    b = brief(tmp_path, clock, calendar_stub(REAL_EVENTS + SENTINEL_EVENTS, fault="truncated"))
    nc = section(b.text, "Not checked")
    assert "PARTIAL" in nc and "continuation" in nc


def test_no_section_is_silently_empty(tmp_path: Path, clock: FixedClock) -> None:
    b = brief(tmp_path, clock)
    titles = [
        "Due and overdue",
        "New proposals",
        "Next 7 days",
        "Gates in the owner's name",
        "Stand-downs",
        "Instruction-like content seen",
        "Not checked",
    ]
    assert [s.split("\n", 1)[0] for s in b.text.split("\n## ")[1:]] == titles
    for title in titles:
        lines = [x for x in section(b.text, title).splitlines()[1:] if x.strip()]
        assert lines, title


def test_a_section_with_no_input_says_so_and_is_listed_as_not_checked(
    tmp_path: Path, clock: FixedClock
) -> None:
    reader = three_source_reader(tmp_path, clock)
    result = reader.read(WINDOW)
    b = make_briefing(result, now=NOW)  # no proposals, gates, stand-downs or instruction-like input
    for title in ("New proposals", "Gates in the owner's name", "Stand-downs"):
        assert "no input supplied" in section(b.text, title)
    nc = section(b.text, "Not checked")
    assert "New proposals" in nc and "all sources read" not in nc


def test_due_and_overdue_comes_from_open_todos(tmp_path: Path, clock: FixedClock) -> None:
    b = brief(tmp_path, clock)
    due = section(b.text, "Due and overdue")
    assert "RW-012" in due and "overdue" in due.lower()
    assert "RW-013" not in due  # explicitly undated
    assert "canary" not in b.text.lower() or "Canary task" not in due


def test_the_briefing_is_plain_text_and_builds_no_links(tmp_path: Path, clock: FixedClock) -> None:
    events = [
        {**REAL_EVENTS[0], "summary": "See <b>this</b> https://example.test/x"},
        *REAL_EVENTS[1:],
        *SENTINEL_EVENTS,
    ]
    b = brief(tmp_path, clock, calendar_stub(events))
    assert "](" not in b.text and "<a " not in b.text and "![" not in b.text


def test_the_briefing_is_written_once_and_recorded(tmp_path: Path, clock: FixedClock) -> None:
    b = brief(tmp_path, clock, calendar_stub(REAL_EVENTS, fault="error"))
    data = tmp_path / "data"
    rec = write_briefing(data, b, clock=clock, run_id="run-TEST")
    assert rec.brf_id.startswith("brf-")
    text_file = data / "briefings" / "2026-11-15.txt"
    assert text_file.read_text(encoding="utf-8") == b.text
    with pytest.raises(FileExistsError):
        write_briefing(data, b, clock=clock, run_id="run-TEST")
    line = json.loads((data / "briefings.jsonl").read_bytes().splitlines()[0])["data"]
    assert line["kind"] == "briefing" and line["brf_id"] == rec.brf_id
    assert line["for_date"] == "2026-11-15" and line["not_checked"] == b.not_checked
    assert line["text_ref"].endswith("2026-11-15.txt")
    assert line["sections"]["Next 7 days"] == []  # the record ids each section was built from


def test_a_day_later_makes_a_new_file(tmp_path: Path, clock: FixedClock) -> None:
    b = brief(tmp_path, clock)
    write_briefing(tmp_path / "data", b, clock=clock, run_id="run-TEST")
    later = make_briefing(
        three_source_reader(tmp_path / "x", clock).read(WINDOW),
        now=NOW + timedelta(days=1),
        **EMPTY,
    )
    write_briefing(tmp_path / "data", later, clock=clock, run_id="run-TEST")
    assert (tmp_path / "data" / "briefings" / "2026-11-16.txt").exists()
