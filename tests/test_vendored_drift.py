"""The record store is a vendored copy of lab-harness `labharness.records` (D9).

Each vendored file, with its provenance header removed and the module name put back,
must hash to the source hash in VENDORED.json; an edit inside a vendored file, a lost
header, an extra or a missing file are each reported.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest
from helpers import report

from knowledgeharness.scoring import Rate
from knowledgeharness.store.vendoring import (
    MANIFEST,
    drift,
    header,
    load_manifest,
    unvendor,
    vendored_dir,
)

COMMIT = "e4d9ee96ffcbf5c8ed6e1da7187b52574cb8af46"
FILES = {"__init__.py", "__main__.py", "errors.py", "locking.py", "pathguard.py", "store.py"}
_SIBLING = Path(__file__).resolve().parents[2] / "lab-harness"
LAB = Path(os.environ.get("KH_LAB_HARNESS", str(_SIBLING)))
LAB_RECORDS = LAB / "src" / "labharness" / "records"


def test_manifest_names_the_source_and_every_file() -> None:
    raw = json.loads((vendored_dir() / MANIFEST).read_bytes())
    assert raw["source_repository"] == "curiousspecs/lab-harness"
    assert raw["source_path"] == "src/labharness/records"
    assert raw["source_commit"] == COMMIT
    assert set(raw["files"]) == FILES


def test_vendored_copy_matches_the_source_hashes() -> None:
    assert drift() == []


def test_each_file_carries_the_provenance_header() -> None:
    for name in FILES:
        data = (vendored_dir() / name).read_bytes()
        assert data.startswith(header(name, COMMIT)), name
        assert b"labharness" not in data[len(header(name, COMMIT)) :], name
        assert b"\r" not in data, name


def test_planted_changes_are_reported(tmp_path: Path) -> None:
    def fresh(label: str) -> Path:
        target = tmp_path / label
        shutil.copytree(vendored_dir(), target, ignore=shutil.ignore_patterns("__pycache__"))
        return target

    plants: dict[str, Path] = {}
    d = fresh("edit")
    p = d / "store.py"
    p.write_bytes(p.read_bytes().replace(b'GENESIS_HASH = "0" * 64', b'GENESIS_HASH = "f" * 64'))
    plants["edit inside store.py"] = d
    d = fresh("header")
    p = d / "locking.py"
    p.write_bytes(p.read_bytes().split(b"\n", 4)[4])
    plants["header removed"] = d
    d = fresh("extra")
    (d / "anchor.py").write_text("x = 1\n")
    plants["extra file in the vendored folder"] = d
    d = fresh("missing")
    (d / "errors.py").unlink()
    plants["vendored file missing"] = d
    d = fresh("crlf")
    p = d / "pathguard.py"
    p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
    plants["line endings converted"] = d
    d = fresh("rename")
    p = d / "store.py"
    p.write_bytes(
        p.read_bytes().replace(b'getLogger("knowledgeharness.records")', b'getLogger("kh")')
    )
    plants["module name changed in a string"] = d

    caught = 0
    for label, target in plants.items():
        if drift(target):
            caught += 1
        else:
            print(f"missed: {label}")
    report("vendored store: planted drift caught", Rate(caught, len(plants)))
    assert caught == len(plants)


def test_unvendor_refuses_a_missing_header() -> None:
    with pytest.raises(ValueError):
        unvendor("store.py", b'"""no header"""\n', COMMIT)


@pytest.mark.skipif(
    not LAB_RECORDS.is_dir(),
    reason=f"lab-harness checkout not found at {LAB} (set KH_LAB_HARNESS to compare)",
)
def test_lab_harness_checkout_still_matches_the_vendored_commit() -> None:
    """Reports when lab-harness has changed its records package since the copy."""
    assert load_manifest().commit == COMMIT
    assert drift(source_dir=LAB_RECORDS) == []
