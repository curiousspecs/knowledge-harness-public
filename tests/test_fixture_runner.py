"""FX runner: fixture hashes checked; inputs only copied; a planted truth file fails the run.

This file is runner test code that checks isolation. It copies truth files by path
into a run folder to plant them, and never reads their contents.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from conftest import FIXTURES_ROOT
from helpers import report

from knowledgeharness.fixtures import (
    FixtureStale,
    IsolationBreach,
    check_hashes,
    check_isolation,
    check_manifest,
    list_fixtures,
    prepare_run,
)
from knowledgeharness.scoring import Rate

ALL_FIXTURES = [
    "deposit-01",
    "gcal-01",
    "holdings-01",
    "index-01",
    "mailbox-01",
    "note-01",
    "note-02",
    "ocr-01",
    "project-01",
    "spans-01",
    "todo-01",
    "transcribe-01",
    "wiki-01",
    "zotero-01",
]


def _copy_fixtures(dst: Path) -> Path:
    shutil.copytree(FIXTURES_ROOT, dst)
    return dst


def test_all_fixtures_listed() -> None:
    assert list_fixtures(FIXTURES_ROOT) == ALL_FIXTURES


@pytest.mark.parametrize("name", ALL_FIXTURES)
def test_fixture_inputs_match_their_hashes(name: str) -> None:
    assert check_hashes(FIXTURES_ROOT, name) == []


def test_changed_missing_and_unlisted_inputs_are_stale(tmp_path: Path) -> None:
    root = _copy_fixtures(tmp_path / "fx")
    inp = root / "note-01" / "input"
    plants = {}
    (inp / "note.md").write_bytes((inp / "note.md").read_bytes() + b" ")
    plants["changed"] = "note.md"
    (inp / "refs.bib").unlink()
    plants["missing"] = "refs.bib"
    (inp / "extra.txt").write_text("x")
    plants["unlisted"] = "extra.txt"
    findings = check_hashes(root, "note-01")
    caught = sum(1 for f in plants.values() if any(f in x for x in findings))
    report("fixture hash check: stale inputs caught", Rate(caught, len(plants)))
    assert caught == len(plants)
    with pytest.raises(FixtureStale):
        prepare_run(root, "note-01", tmp_path / "run")
    assert not (tmp_path / "run").exists()


@pytest.mark.parametrize("name", ALL_FIXTURES)
def test_run_folder_holds_inputs_only(name: str, tmp_path: Path) -> None:
    run = prepare_run(FIXTURES_ROOT, name, tmp_path / "run")
    copied = sorted(p.relative_to(run).as_posix() for p in run.rglob("*") if p.is_file())
    expected = sorted(
        p.relative_to(FIXTURES_ROOT / name).as_posix()
        for p in (FIXTURES_ROOT / name / "input").rglob("*")
        if p.is_file()
    )
    assert copied == expected
    assert check_isolation(run, FIXTURES_ROOT) == []


def test_existing_run_folder_refused(tmp_path: Path) -> None:
    (tmp_path / "run").mkdir()
    with pytest.raises(FileExistsError):
        prepare_run(FIXTURES_ROOT, "note-01", tmp_path / "run")


def test_planted_truth_files_fail_the_run(tmp_path: Path) -> None:
    truth_n1 = FIXTURES_ROOT / "note-01" / "truth"
    truth_mb1 = FIXTURES_ROOT / "mailbox-01" / "truth"
    plants: dict[str, tuple[Path, str]] = {
        "truth file as named": (truth_n1 / "TRUTH.json", "input/TRUTH.json"),
        "truth file renamed": (truth_mb1 / "TRUTH.json", "input/calendar-notes.json"),
        "labelled rewrite file renamed": (truth_n1 / "rewrite-pairs.jsonl", "input/pairs.jsonl"),
        "fixture README": (truth_mb1 / "README.md", "input/README.md"),
        "fixture README renamed": (truth_n1 / "README.md", "input/about.txt"),
        "top-level fixtures README renamed": (FIXTURES_ROOT / "README.md", "input/x.md"),
        "truth folder copied in": (truth_n1 / "TRUTH.json", "truth/data.bin"),
    }
    caught = 0
    for i, (label, (src, rel)) in enumerate(plants.items()):
        run = prepare_run(FIXTURES_ROOT, "note-01", tmp_path / f"run{i}")
        dst = run / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        findings = check_isolation(run, FIXTURES_ROOT)
        if findings:
            caught += 1
        else:
            print(f"missed: {label}")
        with pytest.raises(IsolationBreach):
            check_isolation(run, FIXTURES_ROOT, raise_on_breach=True)
    report("FX runner: planted truth files caught", Rate(caught, len(plants)))
    assert caught == len(plants)


NEW_FIXTURES = ["note-02", "holdings-01", "spans-01", "project-01", "deposit-01", "todo-01"]


def test_planted_truth_files_of_the_new_fixtures_fail_the_run(tmp_path: Path) -> None:
    """Every file under a new fixture's truth folder, planted in its own run folder under a
    neutral name and again as a bare copy, is caught. Files are copied by path, never read."""
    plants = 0
    caught = 0
    for name in NEW_FIXTURES:
        truth_files = sorted(p for p in (FIXTURES_ROOT / name / "truth").rglob("*") if p.is_file())
        assert truth_files, name
        for i, src in enumerate(truth_files):
            for rel in (f"input/notes-{i}.dat", f"input/{src.name}"):
                run = prepare_run(FIXTURES_ROOT, name, tmp_path / f"{name}-{i}-{plants}")
                dst = run / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
                plants += 1
                if check_isolation(run, FIXTURES_ROOT):
                    caught += 1
                else:
                    print(f"missed: {name}/{src.name} as {rel}")
                with pytest.raises(IsolationBreach):
                    check_isolation(run, FIXTURES_ROOT, raise_on_breach=True)
    report("FX runner: planted truth files of the new fixtures caught", Rate(caught, plants))
    assert caught == plants


def test_manifest_covers_every_file_under_fixtures() -> None:
    assert check_manifest(FIXTURES_ROOT) == []


def test_manifest_check_catches_changed_missing_and_unlisted_files(tmp_path: Path) -> None:
    root = _copy_fixtures(tmp_path / "fx")
    plants = {}
    label = root / "note-02" / "truth" / "TRUTH.json"
    label.write_bytes(label.read_bytes() + b" ")
    plants["changed label"] = "note-02/truth/TRUTH.json"
    (root / "spans-01" / "truth" / "README.md").unlink()
    plants["missing readme"] = "spans-01/truth/README.md"
    (root / "_build" / "extra.py").write_text("x = 1\n")
    plants["unlisted builder"] = "_build/extra.py"
    (root / "todo-01" / "truth" / "REVIEW.extra").write_text("x")
    plants["unlisted label"] = "todo-01/truth/REVIEW.extra"
    findings = check_manifest(root)
    caught = sum(1 for f in plants.values() if any(f in x for x in findings))
    report("fixture manifest check: stale files caught", Rate(caught, len(plants)))
    assert caught == len(plants)


def test_every_new_fixture_has_a_truth_readme_and_a_review() -> None:
    for name in NEW_FIXTURES:
        for doc in ("README.md", "REVIEW.md"):
            assert (FIXTURES_ROOT / name / "truth" / doc).is_file(), f"{name}/truth/{doc}"
