"""KH-60 / KH-63: the importer for the owner's existing to-do files, tested on `todo-01`.

Import once; report what was taken and what could not be parsed; export unchanged is
byte-identical. The importer runs no reconcile and writes no history of its own making.
"""

from __future__ import annotations

from pathlib import Path

from helpers import report
from helpers_todos import FX_LIST, NOON, fixture_inputs, original_bytes
from todo_truth import counts

from knowledgeharness.clock import FixedClock
from knowledgeharness.scoring import Rate
from knowledgeharness.todos import TodoStore
from knowledgeharness.todos.importer import export_list, import_lists


def empty_store(tmp_path: Path) -> TodoStore:
    return TodoStore(tmp_path / "harness" / "todos", clock=FixedClock(NOON))


def test_importing_todo_01_and_exporting_it_unchanged_is_byte_identical(tmp_path: Path) -> None:
    source = fixture_inputs(tmp_path) / FX_LIST
    store = empty_store(tmp_path)
    result = import_lists(store, [source])
    dest = tmp_path / "out" / FX_LIST
    dest.parent.mkdir()
    export_list(store, "FX", dest)
    assert dest.read_bytes() == original_bytes(tmp_path) == (store.folder / FX_LIST).read_bytes()
    assert [f.prefix for f in result.files] == ["FX"]
    report(
        "KH-63 todo-01 import/export byte-identical",
        Rate(int(dest.read_bytes() == source.read_bytes()), 1),
    )


def test_the_import_reports_what_it_took(tmp_path: Path) -> None:
    store = empty_store(tmp_path)
    result = import_lists(store, [fixture_inputs(tmp_path) / FX_LIST])
    (imported,) = result.files
    assert imported.counts == counts()
    assert imported.canonical is True
    assert imported.lint_errors == 2  # the planted close with no evidence, kept and reported
    assert result.not_parsed == [] and result.unparsed_lines == []
    assert "FX" in result.describe() and "17" in result.describe()  # 11 + 2 + 4 tasks
    assert len(store.tasks()) == sum(counts().values())


def test_an_import_runs_no_reconcile_and_adds_no_follow_up(tmp_path: Path) -> None:
    store = empty_store(tmp_path)
    import_lists(store, [fixture_inputs(tmp_path) / FX_LIST])
    assert (store.folder / FX_LIST).read_bytes() == original_bytes(tmp_path)
    assert store.history_lines() == []


def test_files_that_cannot_be_parsed_are_listed_with_the_reason(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "OLD.md").write_bytes(b"---\ntags: [todo]\n---\n# To Do\n\n- [ ] Old thing\n")
    (src / "notes.md").write_bytes(b"Just some notes.\n")
    (src / "bad.md").write_bytes(
        b"---\ntags: [todo]\nprefix: BD\n---\n# To Do\n\n## Open\n\n\xff\xfe\n"
    )
    (src / "FX.md").write_bytes(original_bytes(tmp_path))
    store = empty_store(tmp_path)
    result = import_lists(store, sorted(src.iterdir()))
    reasons = {Path(n.path).name: n.reason for n in result.not_parsed}
    assert set(reasons) == {"OLD.md", "notes.md", "bad.md"}
    assert "prefix" in reasons["OLD.md"] and "utf-8" in reasons["bad.md"].lower()
    assert [f.prefix for f in result.files] == ["FX"]
    assert sorted(p.name for p in store.folder.glob("*.md")) == ["FX.md"]


def test_a_line_that_does_not_parse_is_listed_with_file_and_line(tmp_path: Path) -> None:
    text = (
        original_bytes(tmp_path)
        .decode("utf-8")
        .replace("## Gates\n\n", "## Gates\n\nthis line is prose\n\n")
        + ""
    )
    src = tmp_path / "src" / FX_LIST
    src.parent.mkdir()
    src.write_text(text, encoding="utf-8", newline="")
    result = import_lists(empty_store(tmp_path), [src])
    (line,) = result.unparsed_lines
    assert line.path.endswith(FX_LIST) and "prose" in line.text and line.line_no > 0


def test_a_list_not_in_canonical_order_is_kept_as_it_is_and_said_so(tmp_path: Path) -> None:
    raw = original_bytes(tmp_path).decode("utf-8")
    lines = raw.split("\n")
    at = lines.index("## Open") + 2
    shuffled = "\n".join(lines[:at] + list(reversed(lines[at : at + 11])) + lines[at + 11 :])
    src = tmp_path / "src" / FX_LIST
    src.parent.mkdir()
    src.write_text(shuffled, encoding="utf-8", newline="")
    store = empty_store(tmp_path)
    result = import_lists(store, [src])
    assert result.files[0].canonical is False
    assert (store.folder / FX_LIST).read_bytes() == shuffled.encode("utf-8")  # never altered


def test_importing_again_is_a_no_op_and_a_different_file_with_the_prefix_is_refused(
    tmp_path: Path,
) -> None:
    store = empty_store(tmp_path)
    source = fixture_inputs(tmp_path) / FX_LIST
    import_lists(store, [source])
    again = import_lists(store, [source])
    assert [f.path for f in again.already_imported] == [str(source)] and again.files == []
    other = tmp_path / "other" / "FX2.md"
    other.parent.mkdir()
    other.write_bytes(original_bytes(tmp_path).replace(b"Fixture", b"Other"))
    clash = import_lists(store, [other])
    assert clash.files == [] and "FX" in clash.not_parsed[0].reason
    assert (store.folder / FX_LIST).read_bytes() == original_bytes(tmp_path)


def test_crlf_files_come_through_unchanged(tmp_path: Path) -> None:
    raw = original_bytes(tmp_path).replace(b"\n", b"\r\n")
    src = tmp_path / "src" / FX_LIST
    src.parent.mkdir()
    src.write_bytes(raw)
    store = empty_store(tmp_path)
    import_lists(store, [src])
    dest = tmp_path / "back.md"
    export_list(store, "FX", dest)
    assert dest.read_bytes() == raw
