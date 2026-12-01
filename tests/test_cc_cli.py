"""`kh citations check`: replay by default, live only when asked, exit status 1 when flagged."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from cc_rig import ScriptedTransport, Sleeper, no_network  # noqa: F401
from cc_world import World

from knowledgeharness.citations import run_check
from knowledgeharness.citations.indexes import RecordingTransport
from knowledgeharness.cli import main
from knowledgeharness.clock import FixedClock
from knowledgeharness.refsource import FileSource

pytestmark = pytest.mark.usefixtures("no_network")

BIB = """@article{real, author = {Smith, Jane}, title = {A Study of Things in Provincial Towns},
  journal = {Journal of Tests}, year = {2018}, doi = {10.1/real}}
@article{inv, author = {Castellane, Dov}, title = {The Silent Majority Screens},
  journal = {Journal of Tests}, year = {2020}}
"""


@pytest.fixture
def rec_dir(tmp_path: Path) -> Path:
    w = World()
    w.add("10.1/real", "A Study of Things in Provincial Towns", [("Jane", "Smith")], 2018)
    bib = tmp_path / "refs.bib"
    bib.write_text(BIB, encoding="utf-8")
    clock = FixedClock(datetime(2026, 11, 21, tzinfo=UTC))
    rec = RecordingTransport(ScriptedTransport(w.get), tmp_path / "rec", clock=clock)
    run_check(FileSource(bib), transport=rec, holdings=None, clock=clock, sleep=Sleeper())
    return tmp_path


def test_check_replays_recordings_and_prints_header_and_rows(
    rec_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(
        ["citations", "check", str(rec_dir / "refs.bib"), "--recordings", str(rec_dir / "rec")]
    )
    out = capsys.readouterr().out
    assert code == 1  # the invented reference is flagged
    assert "title accept" in out and "fixed on" in out
    assert "real" in out and "CONFIRMED" in out
    assert "inv" in out and "NOT FOUND" in out


def test_exit_zero_when_nothing_is_flagged(
    rec_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bib = rec_dir / "one.bib"
    bib.write_text(BIB.split("@article{inv")[0], encoding="utf-8")
    assert main(["citations", "check", str(bib), "--recordings", str(rec_dir / "rec")]) == 0
    capsys.readouterr()


def test_json_output_is_the_records(rec_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(
        [
            "citations",
            "check",
            str(rec_dir / "refs.bib"),
            "--recordings",
            str(rec_dir / "rec"),
            "--json",
        ]
    )
    recs = json.loads(capsys.readouterr().out)
    assert [r["citation_key"] for r in recs] == ["real", "inv"]


def test_a_missing_recording_reads_unchecked_with_the_cause(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bib = tmp_path / "refs.bib"
    bib.write_text(BIB, encoding="utf-8")
    (tmp_path / "empty").mkdir()
    code = main(["citations", "check", str(bib), "--recordings", str(tmp_path / "empty")])
    out = capsys.readouterr().out
    assert code == 1 and "UNCHECKED" in out and "no recording" in out


def test_it_refuses_to_run_with_neither_recordings_nor_live(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bib = tmp_path / "refs.bib"
    bib.write_text(BIB, encoding="utf-8")
    code = main(["citations", "check", str(bib)])
    assert code == 2
    assert "--recordings" in capsys.readouterr().err


def test_a_holdings_table_can_be_given(rec_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from test_holdings_lookup import row, table

    tsv = table(
        rec_dir,
        [
            row(
                "INVKEY01",
                "journalArticle",
                "The Silent Majority Screens",
                "Castellane, Dov",
                "2020",
            )
        ],
    )
    main(
        [
            "citations",
            "check",
            str(rec_dir / "refs.bib"),
            "--recordings",
            str(rec_dir / "rec"),
            "--holdings",
            str(tsv),
        ]
    )
    assert "HELD ONLY" in capsys.readouterr().out
