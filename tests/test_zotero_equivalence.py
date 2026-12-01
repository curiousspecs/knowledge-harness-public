# ruff: noqa: F811
"""KH-55 positive control: the citation-check fixtures give the same findings through the
`zotero` adapter as through the `file` adapter.

The references of each fixture bibliography are rendered as a Zotero library (by
`zotero_world.reference_to_raw`, which does not use the adapter's reader) and read back
through `ZoteroSource`. The index recordings, holdings table and clock are the same for both
runs, so the only thing that differs is the Reference Source adapter. Labels are read by the
scorer helpers at test time; the detector never sees a truth file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from cc_rig import FIXTURES_ROOT, Sleeper, fixed_clock, no_network  # noqa: F401
from helpers import report
from test_cc_fixture_scores import (
    NOTE_BIB,
    TRUTH_PLANTS,
    holdings_table,
    print_score,
    replay,
    score_reference_plants,
)
from zotero_world import library_of

from knowledgeharness.citations import run_check
from knowledgeharness.refsource import FileSource, ReferenceSource
from knowledgeharness.refsource.zotero import ZoteroSource

pytestmark = pytest.mark.usefixtures("no_network")

BIBS = {
    "note-01": NOTE_BIB["note-01"],
    "note-02": NOTE_BIB["note-02"],
    "retraction": FIXTURES_ROOT / "index-01" / "input" / "retraction.bib",
}


def through_zotero(bib: Path) -> ZoteroSource:
    return ZoteroSource(
        "groups/30", library_of(FileSource(bib).list_items()), page_size=3, sleep=Sleeper()
    )


def records(source: ReferenceSource, clock: Any, *, holdings: Any = None) -> list[dict[str, Any]]:
    return run_check(
        source, transport=replay(), holdings=holdings, clock=clock, sleep=Sleeper()
    ).records()


@pytest.mark.parametrize("name", sorted(BIBS))
def test_the_zotero_adapter_reads_the_same_references_as_the_file_adapter(name: str) -> None:
    assert through_zotero(BIBS[name]).list_items() == FileSource(BIBS[name]).list_items()


@pytest.mark.parametrize("name", sorted(BIBS))
def test_citation_check_records_are_identical_through_both_adapters(
    name: str, fixed_clock: Any
) -> None:
    holdings = holdings_table() if name == "note-02" else None
    via_file = records(FileSource(BIBS[name]), fixed_clock, holdings=holdings)
    via_zotero = records(through_zotero(BIBS[name]), fixed_clock, holdings=holdings)
    assert via_file and via_zotero == via_file


@pytest.mark.parametrize("note", ["note-01", "note-02"])
def test_t_kh_02_scores_are_the_same_through_zotero(note: str, fixed_clock: Any) -> None:
    plants = TRUTH_PLANTS[note]()
    holdings = holdings_table() if note == "note-02" else None
    file_score = score_reference_plants(
        records(FileSource(NOTE_BIB[note]), fixed_clock, holdings=holdings), plants
    )
    zotero_score = score_reference_plants(
        records(through_zotero(NOTE_BIB[note]), fixed_clock, holdings=holdings), plants
    )
    print_score(f"zotero {note}", zotero_score)
    report(f"zotero {note} equal findings", file_score.sensitivity())
    assert zotero_score == file_score
    assert len(zotero_score.caught) == zotero_score.plants > 0
    assert zotero_score.false_alarms == []


def test_the_check_sends_the_library_nothing_but_reads(fixed_clock: Any) -> None:
    fake = library_of(FileSource(BIBS["note-01"]).list_items())
    src = ZoteroSource("groups/30", fake, sleep=Sleeper())
    assert records(src, fixed_clock)
    assert fake.requests and {r.method for r in fake.requests} == {"GET"}
