"""T-KH-27 (KH-27): a project is plain files; a no-op load and save is byte-identical, a real edit
changes only the edited file, and a run that alters one byte is reported."""

from __future__ import annotations

from pathlib import Path

import pytest
from helpers import report
from helpers_projects import fixture_projects_root, project_dir

from knowledgeharness.projects.items import (
    ItemError,
    parse_item,
    roundtrip_check,
    snapshot,
    write_atomic,
)
from knowledgeharness.projects.project import load_project
from knowledgeharness.scoring import Rate


def test_a_no_op_load_and_save_leaves_every_file_byte_identical(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    before = snapshot(root)
    project = load_project(root)
    assert project.problems == []
    assert project.save() == []  # nothing was edited, so nothing is written
    assert snapshot(root) == before
    # the stronger form: every item is rebuilt from its parsed lines and compared with the file
    assert roundtrip_check(root) == []


def test_the_fixture_byte_features_survive_the_round_trip(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    project = load_project(root)
    by_name = {Path(i.rel).name: i for i in project.items}
    crlf = by_name["2026-11-02-keynote.md"]
    assert b"\r\n" in crlf.to_bytes()
    assert "2026-11-panel-Ångström.md" in by_name  # a non-ASCII file name
    for item in project.items:
        assert item.to_bytes() == (root / item.rel).read_bytes()
    # the non-breaking spaces in a source document are untouched too
    assert b"\xc2\xa0" in (root / "sources" / "fellowship-call.md").read_bytes()


@pytest.mark.parametrize(
    "data",
    [
        b"---\nkind: decision\nid: D-1\n---\nbody\n",
        b"---\r\nkind: decision\r\nid: D-1\r\n---\r\nbody\r\n",
        b"\xef\xbb\xbf---\nkind: decision\nid: D-1\n---\nbody",  # byte-order mark, no final newline
        b'---\nkind: decision\nid: D-1\nnote: "a: b"\nl:\n  - name: x\n    after:\n  - name: y\n---\n',  # noqa: E501
        b"---\nkind: decision\nid: D-1\n---\nline\x0bwith a tab\xe2\x80\xa8and a separator\n",
    ],
)
def test_serialising_a_parsed_item_gives_back_the_same_bytes(data: bytes) -> None:
    assert parse_item(data, "decisions/x.md").to_bytes() == data


def test_a_real_edit_changes_only_the_edited_file(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    before = snapshot(root)
    raw = (root / "RECORD.md").read_bytes()
    project = load_project(root)
    project.record.set_field("stage", "SUBMITTED")
    assert project.save() == ["RECORD.md"]
    after = snapshot(root)
    assert [p for p in after if after[p] != before.get(p)] == ["RECORD.md"]
    assert (root / "RECORD.md").read_bytes() == raw.replace(b"DRAFTING", b"SUBMITTED")


def test_an_edit_to_a_crlf_file_keeps_its_line_endings(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    project = load_project(root)
    [dec] = [i for i in project.items if i.fields["id"] == "DEC-002"]
    dec.set_field("revisit_on", "2026-12-15")
    project.save()
    data = (root / dec.rel).read_bytes()
    assert b"revisit_on: 2026-12-15\r\n" in data
    assert data.count(b"\n") == data.count(b"\r\n")


def test_a_run_that_alters_one_byte_is_reported(tmp_path: Path) -> None:
    caught = 0
    cases = ["RECORD.md", "decisions/2026-11-02-keynote.md", "activities/2026-11-panel-Ångström.md"]
    for i, victim in enumerate(cases):
        root = project_dir(tmp_path / f"c{i}")

        def flip(path: Path, data: bytes, victim: str = victim, root: Path = root) -> None:
            if path == root / victim:
                data = data[:-1] + bytes([data[-1] ^ 1])
            write_atomic(path, data)

        found = roundtrip_check(root, write=flip)
        caught += found == [victim]
    report("T-KH-27 one-byte change reported", Rate(caught, len(cases)))
    assert caught == len(cases)
    clean = sum(roundtrip_check(project_dir(tmp_path / f"n{i}")) == [] for i in range(3))
    report("T-KH-27 clean round trip quiet", Rate(clean, 3))
    assert clean == 3


def test_a_file_that_does_not_parse_is_listed_with_its_line_and_left_alone(
    tmp_path: Path,
) -> None:
    root = project_dir(tmp_path)
    bad = root / "activities" / "broken.md"
    bad.write_bytes(b"---\nkind: activity\nid: ACT-9\n\ttabbed: no\n---\n")
    project = load_project(root)
    [problem] = project.problems
    assert (problem.path, problem.line) == ("activities/broken.md", 4)
    assert "ACT-001" in {i.fields["id"] for i in project.items}  # the rest still loads
    assert roundtrip_check(root) == []  # the broken file is never rewritten


@pytest.mark.parametrize(
    "data",
    [
        b"no front matter\n",
        b"---\nkind: x\n",
        b"---\nkind: x\nkind: y\n---\n",
        b"---\n  - a\n---\n",
    ],
)
def test_malformed_front_matter_is_refused(data: bytes) -> None:
    with pytest.raises(ItemError):
        parse_item(data, "decisions/x.md")


def test_the_projects_root_lists_every_project_and_names_a_folder_with_no_record(
    tmp_path: Path,
) -> None:
    from knowledgeharness.projects.project import load_projects

    root = fixture_projects_root(tmp_path)
    (root / "PRJ-777").mkdir()
    projects, problems = load_projects(root)
    assert [p.id for p in projects] == ["PRJ-001"]
    assert [(p.path, p.reason) for p in problems] == [("PRJ-777", "NO RECORD.md")]
