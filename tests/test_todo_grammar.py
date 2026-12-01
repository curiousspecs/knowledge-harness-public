"""KH-63: the to-do line and file grammar, and a byte-identical round trip (increment T exit)."""

from __future__ import annotations

from pathlib import Path

import pytest
from helpers import report
from helpers_todos import FX_LIST, fixture_inputs, original_bytes
from todo_truth import counts

from knowledgeharness.scoring import Rate
from knowledgeharness.todos.grammar import (
    PRIORITY_EMOJI,
    parse_task_line,
    render_task,
    word_jaccard,
)
from knowledgeharness.todos.listfile import LegacyList, ListFile, ListFormatError

LINE = (
    '- [ ] Email the archivist @src:mail:2026-11-05 @evidence:said:"two words here" '
    "@contact:records-office #admin #people 🆔 FX-004 ⛔ FX-G001,FX-007 ⏫ ➕ 2026-11-05 "
    "🛫 2026-11-06 ⏳ 2026-11-10 📅 2026-11-18"
)


def test_a_line_is_parsed_into_its_parts_and_rendered_back() -> None:
    task = parse_task_line(LINE)
    assert task is not None
    assert (task.status, task.id, task.priority) == (" ", "FX-004", "high")
    assert task.action == "Email the archivist"
    assert task.deps == ["FX-G001", "FX-007"]
    assert task.tags == ["admin", "people"]
    assert (task.created, task.start, task.followup, task.due) == (
        "2026-11-05",
        "2026-11-06",
        "2026-11-10",
        "2026-11-18",
    )
    assert task.field("src") == "mail:2026-11-05"
    assert task.field("evidence") == 'said:"two words here"'
    assert task.field("contact") == "records-office"
    assert task.problems == []
    assert render_task(task) == LINE


def test_every_fixture_task_line_round_trips() -> None:
    lines = [ln for ln in original_bytes_text().splitlines() if ln.startswith("- [")]
    assert len(lines) == sum(counts().values())
    for line in lines:
        task = parse_task_line(line)
        assert task is not None and task.problems == [], line
        assert render_task(task) == line
    report("grammar: fixture lines round-trip", Rate(len(lines), len(lines)))


def original_bytes_text() -> str:
    return (Path(__file__).resolve().parents[1] / "fixtures/todo-01/input" / FX_LIST).read_text(
        encoding="utf-8"
    )


def test_all_five_priorities_and_all_four_statuses_parse() -> None:
    assert set(PRIORITY_EMOJI) == {"highest", "high", "medium", "low", "lowest"}
    for name, emoji in PRIORITY_EMOJI.items():
        task = parse_task_line(
            f"- [ ] Read it @src:talk:2026-11-01 🆔 FX-001 {emoji} ➕ 2026-11-01"
        )
        assert task is not None and task.priority == name
    for status in (" ", "/", "x", "-"):
        task = parse_task_line(f"- [{status}] Read it 🆔 FX-001 ➕ 2026-11-01")
        assert task is not None and task.status == status
    odd = parse_task_line("- [?] Read it 🆔 FX-001 ➕ 2026-11-01")
    assert odd is not None and any("status" in p for p in odd.problems)


def test_a_line_that_is_not_a_checkbox_is_not_a_task() -> None:
    assert parse_task_line("Some prose") is None
    assert parse_task_line("## Open") is None
    assert parse_task_line("- plain bullet") is None


def test_the_recurrence_rule_is_read_with_all_its_words() -> None:
    line = (
        "- [ ] Water the plants @src:talk:2026-11-01 🆔 FX-001 🔼 🔁 every second Friday "
        "➕ 2026-11-01 📅 2026-11-06"
    )
    task = parse_task_line(line)
    assert task is not None
    assert task.recur == "every second Friday"
    assert task.due == "2026-11-06" and task.created == "2026-11-01"
    assert render_task(task) == line


def test_a_value_with_an_inner_double_quote_is_a_problem_unless_in_the_kind_form() -> None:
    bad = parse_task_line('- [ ] Read it @loc:a"b"c 🆔 FX-001 ➕ 2026-11-01')
    assert bad is not None and any("quote" in p for p in bad.problems)
    ok = parse_task_line('- [ ] Read it @src:file:"a b.md" 🆔 FX-001 ➕ 2026-11-01')
    assert ok is not None and ok.problems == [] and ok.field("src") == 'file:"a b.md"'
    unbalanced = parse_task_line('- [ ] Read it @src:file:"a b.md 🆔 FX-001 ➕ 2026-11-01')
    assert unbalanced is not None and any("quote" in p for p in unbalanced.problems)


def test_word_jaccard_is_over_lowercase_word_sets() -> None:
    a = "Email the archivist about opening hours for the reading room"
    b = "Email the archivist about the opening hours of the reading room"
    c = "Email the archivist about a photocopying quote"
    assert word_jaccard(a, b) == pytest.approx(0.8)
    assert word_jaccard(a, c) == pytest.approx(1 / 3, abs=0.001)
    assert word_jaccard("", "") == 0.0


# -- the file ---------------------------------------------------------------------------


def test_import_then_export_of_todo_01_is_byte_identical(tmp_path: Path) -> None:
    raw = original_bytes(tmp_path)
    parsed = ListFile.parse(raw.decode("utf-8"), FX_LIST)
    assert parsed.render().encode("utf-8") == raw
    assert parsed.prefix == "FX"
    assert {k: len(v) for k, v in parsed.sections().items()} == {
        "open": counts()["open"],
        "gates": counts()["gates"],
        "closed": counts()["closed"],
    }
    report("grammar: todo-01 round trip byte-identical", Rate(1, 1))


def test_the_canonical_order_is_restored_from_a_shuffled_file(tmp_path: Path) -> None:
    raw = original_bytes(tmp_path).decode("utf-8")
    lines = raw.split("\n")
    open_at = lines.index("## Open") + 2
    block = lines[open_at : open_at + 11]
    shuffled = lines[:open_at] + list(reversed(block)) + lines[open_at + 11 :]
    parsed = ListFile.parse("\n".join(shuffled), FX_LIST)
    assert parsed.render() == raw


def test_crlf_line_ends_are_kept(tmp_path: Path) -> None:
    raw = original_bytes(tmp_path).decode("utf-8").replace("\n", "\r\n")
    parsed = ListFile.parse(raw, FX_LIST)
    assert parsed.eol == "\r\n"
    assert parsed.render() == raw
    assert parsed.prefix == "FX"


def test_a_file_with_no_prefix_is_legacy_and_never_parsed() -> None:
    text = "---\ntags: [todo]\n---\n# To Do\n\n## Open\n\n- [ ] Read it 🆔 X-001 ➕ 2026-11-01\n"
    with pytest.raises(LegacyList):
        ListFile.parse(text, "old.md")
    assert issubclass(LegacyList, ListFormatError)


def test_a_file_that_is_not_a_list_is_refused() -> None:
    with pytest.raises(ListFormatError):
        ListFile.parse("just some notes\n", "notes.md")


def test_an_empty_section_renders_as_a_header_and_blank_line() -> None:
    text = (
        "---\ntags: [todo]\norgan: x\nprefix: AB\n---\n# To Do — X\n\n"
        "Rules: [[SPEC]]. Written only by the to-do tool; the owner ticks.\n\n"
        "## Open\n\n## Gates\n\n## Closed\n"
    )
    parsed = ListFile.parse(text, "AB.md")
    assert parsed.tasks == []
    assert parsed.render() == text


def test_the_fixture_file_is_in_the_runner_copy(tmp_path: Path) -> None:
    assert (fixture_inputs(tmp_path) / FX_LIST).exists()
    assert not any("truth" in p.parts for p in fixture_inputs(tmp_path).rglob("*"))
