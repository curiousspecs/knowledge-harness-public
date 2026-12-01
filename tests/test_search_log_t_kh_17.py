"""T-KH-17 (KH-17): search and screening logs are append-only. An edit to one earlier line is
detected and the line named; an untouched log and a log with lines appended only are not
flagged."""

from __future__ import annotations

from pathlib import Path

from helpers import report

from knowledgeharness.clock import FixedClock
from knowledgeharness.runtime.searchlog import SearchLog, check_search_log
from knowledgeharness.scoring import Rate
from knowledgeharness.store.conformance import rechain


def make_log(path: Path, clock: FixedClock, n: int = 5) -> SearchLog:
    log = SearchLog(path, clock)
    for i in range(n):
        log.append(query=f"query {i}", index="crossref", count=10 + i, decision="screened")
        clock.advance_seconds(60)
    return log


def test_an_untouched_log_is_not_flagged(store_path: Path, clock: FixedClock) -> None:
    make_log(store_path, clock)
    assert check_search_log(store_path) == []
    report("T-KH-17 untouched log flagged", Rate(0, 1))


def test_lines_appended_only_are_not_flagged(store_path: Path, clock: FixedClock) -> None:
    log = make_log(store_path, clock, 3)
    assert check_search_log(store_path) == []
    log.append(query="later", index="openalex", count=0, decision="none found")
    log.append(query="later still", index="openalex", count=4, decision="screened")
    assert check_search_log(store_path) == []
    report("T-KH-17 append-only log flagged", Rate(0, 2))


def test_an_edit_to_one_earlier_line_is_detected_and_the_line_named(
    store_path: Path, clock: FixedClock
) -> None:
    make_log(store_path, clock)
    lines = store_path.read_bytes().splitlines(keepends=True)
    assert b'"count":12' in lines[2]
    lines[2] = lines[2].replace(b'"count":12', b'"count":99')  # a count quietly changed
    store_path.write_bytes(b"".join(lines))
    (finding,) = check_search_log(store_path)
    assert finding.line == 3 and finding.kind == "seal"
    assert "line 3" in finding.describe()
    report("T-KH-17 edited earlier line detected", Rate(1, 1))


def test_an_edit_with_every_hash_recomputed_is_still_caught_by_the_anchor(
    store_path: Path, clock: FixedClock
) -> None:
    make_log(store_path, clock)
    lines = store_path.read_bytes().splitlines(keepends=True)
    lines[1] = lines[1].replace(b'"decision":"screened"', b'"decision":"included"')
    store_path.write_bytes(b"".join(rechain(lines)))
    findings = check_search_log(store_path)
    assert [f.kind for f in findings] == ["anchor"]


def test_a_deleted_earlier_line_is_detected(store_path: Path, clock: FixedClock) -> None:
    make_log(store_path, clock)
    lines = store_path.read_bytes().splitlines(keepends=True)
    store_path.write_bytes(b"".join(lines[:1] + lines[2:]))
    (finding,) = check_search_log(store_path)
    assert finding.line == 2 and finding.kind == "chain"


def test_a_log_row_carries_what_a_search_log_records(store_path: Path, clock: FixedClock) -> None:
    from knowledgeharness.runtime.stores import read_data

    SearchLog(store_path, clock).append(
        query="humanities harness", index="openalex", count=7, decision="screened 7, kept 2"
    )
    (row,) = read_data(store_path, "search")
    assert row["query"] == "humanities harness" and row["index"] == "openalex"
    assert row["count"] == 7 and row["decision"] == "screened 7, kept 2"
    assert row["date"] == "2026-11-15"
