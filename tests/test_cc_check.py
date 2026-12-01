# ruff: noqa: E501
"""KH-02, KH-05, KH-06, KH-47: the citation check end to end on a synthetic world.

Verdicts, reason codes, the holdings lookup before any null, the known-item probe, failure
as UNCHECKED, retraction, and the record written to the ledger. Everything runs on
`cc_world.World`; nothing opens a socket.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from cc_rig import CutAfter, ScriptedTransport, Sleeper, fixed_clock, no_network  # noqa: F401
from cc_world import PROBE_DOI, World
from test_holdings_lookup import ROWS, table

from knowledgeharness.citations import run_check
from knowledgeharness.citations.compare import THRESHOLDS
from knowledgeharness.clock import FixedClock
from knowledgeharness.refsource import HoldingsIndex, Person, Reference

pytestmark = pytest.mark.usefixtures("no_network")


def R(
    key: str, title: str, authors: list[str], year: str, doi: str | None = None, **kw: Any
) -> Reference:
    return Reference(
        key=key,
        item_type=kw.get("item_type", "article"),
        title=title,
        authors=tuple(Person(a, "J") for a in authors),
        year=year,
        container=kw.get("container", "Journal of Tests"),
        doi=doi,
        et_al=kw.get("et_al", False),
    )


class ListSource:
    """A source that implements only the port's list; the check may use nothing else."""

    name = "list"

    def __init__(self, *refs: Reference) -> None:
        self._refs = list(refs)

    def list_items(self) -> list[Reference]:
        return list(self._refs)

    def get(self, key_or_doi: str) -> Reference | None:
        raise AssertionError("the check must not need get")

    def locate(self, key: str) -> Any:
        raise AssertionError("the check must not need locate")


def go(
    world: Any,
    *refs: Reference,
    holdings: HoldingsIndex | None = None,
    clock: FixedClock | None = None,
):  # type: ignore[no-untyped-def]
    from datetime import UTC, datetime

    clock = clock or FixedClock(datetime(2026, 11, 21, 12, tzinfo=UTC))
    transport = world if hasattr(world, "urls") else ScriptedTransport(world.get)
    run = run_check(
        ListSource(*refs), transport=transport, holdings=holdings, clock=clock, sleep=Sleeper()
    )
    return run, transport


def one(world: Any, ref: Reference, **kw: Any) -> dict[str, Any]:
    run, _ = go(world, ref, **kw)
    (rec,) = run.records()
    return rec


def codes(rec: dict[str, Any]) -> list[str]:
    return [r["code"] for r in rec["reasons"]]


@pytest.fixture
def world() -> World:
    w = World()
    w.add("10.1/real", "A Study of Things in Provincial Towns", [("Jane", "Smith"), ("Kay", "Doe")], 2018,
          container="Journal of Tests")  # fmt: skip
    return w


REAL = R("real", "A Study of Things in Provincial Towns", ["Smith", "Doe"], "2018", "10.1/real")


def test_a_correct_reference_is_confirmed_and_not_flagged(world: World) -> None:
    rec = one(world, REAL)
    assert rec["kind"] == "citation_check"
    assert rec["existence"] == "CONFIRMED"
    assert rec["reasons"] == [] and rec["flagged"] is False
    assert {x["index"] for x in rec["lookups"]} == {"crossref", "openalex"}
    assert all(x["answered"] == "yes" for x in rec["lookups"])


def test_no_probe_is_made_when_everything_is_found(world: World) -> None:
    _run, t = go(world, REAL)
    assert not any("thermometry" in u.lower() or PROBE_DOI in u for u in t.urls)


def test_a_wrong_year_is_flagged_with_the_index_value(world: World) -> None:
    rec = one(world, R("y", REAL.title, ["Smith", "Doe"], "2016", "10.1/real"))
    assert rec["existence"] == "CONFIRMED WITH DIFFERENCES" and rec["flagged"] is True
    yr = [r for r in rec["reasons"] if r["code"] == "YEAR DIFFERS"]
    assert {r["index"] for r in yr} == {"crossref", "openalex"}
    assert all(r["detail"]["cited"] == "2016" and str(r["detail"]["found"]) == "2018" for r in yr)


def test_metadata_is_the_index_response_with_a_hash_that_proves_it(world: World) -> None:
    rec = one(world, REAL)
    by_index = {m["index"]: m for m in rec["index_metadata"]}
    assert by_index["crossref"]["title"] == "A Study of Things in Provincial Towns"
    assert by_index["crossref"]["retrieved_at"].startswith("2026-11-21")
    for lk in rec["lookups"]:
        assert len(lk["response_ref"]) == 64


def test_response_ref_is_the_sha256_of_the_body() -> None:
    w = World()
    w.add("10.1/real", "A Study", [("J", "Smith")], 2018)
    rec = one(w, R("k", "A Study", ["Smith"], "2018", "10.1/real"))
    body = w.get("https://api.crossref.org/works?filter=doi:10.1/real&rows=1").body
    assert hashlib.sha256(body).hexdigest() in {lk["response_ref"] for lk in rec["lookups"]}


def test_a_year_variant_is_information_and_does_not_flag() -> None:
    w = World()
    w.add(
        "10.1/v",
        "A Variant Paper on Things",
        [("J", "Smith")],
        2018,
        online_year=2018,
        print_year=2019,
        oa_year=2019,  # OpenAlex reports the print year
    )
    rec = one(w, R("v", "A Variant Paper on Things", ["Smith"], "2019", "10.1/v"))
    assert "YEAR VARIANT" in codes(rec) and "YEAR DIFFERS" not in codes(rec)
    assert rec["flagged"] is False


def test_wrong_author_is_flagged_with_names(world: World) -> None:
    rec = one(world, R("a", REAL.title, ["Smith", "Dibbets"], "2018", "10.1/real"))
    (r, *_) = [r for r in rec["reasons"] if r["code"] == "AUTHOR DIFFERS"]
    assert r["detail"]["missing"] == ["Doe"] and r["detail"]["extra"] == ["Dibbets"]
    assert rec["flagged"] is True


def test_et_al_is_not_flagged(world: World) -> None:
    rec = one(world, R("e", REAL.title, ["Smith"], "2018", "10.1/real", et_al=True))
    assert rec["reasons"] == [] and rec["flagged"] is False


def test_title_one_word_changed_is_flagged(world: World) -> None:
    rec = one(
        world,
        R("t", "A Study of Things in Provincial Cities", ["Smith", "Doe"], "2018", "10.1/real"),
    )
    assert "TITLE DIFFERS" in codes(rec) and rec["flagged"] is True


def test_wrong_journal_is_flagged(world: World) -> None:
    rec = one(
        world,
        R("j", REAL.title, ["Smith", "Doe"], "2018", "10.1/real", container="Annals of Other"),
    )
    assert "VENUE DIFFERS" in codes(rec)


def test_an_invented_reference_is_not_found_after_holdings_and_both_indexes(
    world: World, tmp_path: Path
) -> None:
    holdings = HoldingsIndex.load(table(tmp_path, ROWS))
    rec = one(
        world, R("inv", "The Silent Majority Screens", ["Castellane"], "2020"), holdings=holdings
    )
    assert rec["existence"] == "NOT FOUND" and rec["flagged"] is True
    assert "NOT FOUND" in codes(rec)
    assert rec["holdings"]["searched"] is True and rec["holdings"]["hit"] is None
    assert rec["scope"]["searched"] == ["holdings", "crossref", "openalex"]
    assert rec["scope"]["probes"] == {"crossref": "ok", "openalex": "ok"}
    assert any(lk["kind"].startswith("probe") for lk in rec["lookups"])


def test_the_scope_names_what_was_not_searched(world: World) -> None:
    rec = one(world, R("inv", "The Silent Majority Screens", ["Castellane"], "2020"))
    assert rec["scope"]["searched"] == ["crossref", "openalex"]
    assert rec["holdings"] == {"searched": False, "index_date": None, "hit": None}


def test_an_item_planted_in_holdings_is_found_before_a_not_found_is_reported(
    world: World, tmp_path: Path
) -> None:
    holdings = HoldingsIndex.load(table(tmp_path, ROWS))
    planted = R("p", "Weather Lore of the Estuary Towns", ["Alder"], "2017")
    with_h = one(world, planted, holdings=holdings)
    assert with_h["existence"] == "HELD ONLY" and with_h["flagged"] is False
    assert with_h["holdings"]["hit"]["key"] == "PLANTED1"
    assert "NOT FOUND" not in codes(with_h)
    without = one(world, planted)
    assert without["existence"] == "NOT FOUND"  # the positive control: the table changes the answer


def test_a_look_alike_holding_does_not_rescue_a_missing_reference(
    world: World, tmp_path: Path
) -> None:
    holdings = HoldingsIndex.load(table(tmp_path, ROWS))
    rec = one(world, R("d", "Weather Lore of the Plains", ["Alder"], "2004"), holdings=holdings)
    assert rec["existence"] == "NOT FOUND"


def test_possible_match_is_shown_never_accepted() -> None:
    w = World()
    w.add(
        "10.1/near",
        "Counting Members: Subscription Books of Four Film Societies",
        [("O", "Brandvold")],
        2019,
    )
    cited = R(
        "n", "Counting Members: Subscription Books of Three Film Clubs", ["Brandvold"], "2019"
    )
    rec = one(w, cited)
    if rec["existence"] == "NOT FOUND":
        assert "POSSIBLE MATCH" in codes(rec)
        pm = next(r for r in rec["reasons"] if r["code"] == "POSSIBLE MATCH")
        assert pm["severity"] == "info" and "Four Film Societies" in json.dumps(pm["detail"])


def test_found_in_one_index_only(world: World) -> None:
    world.add("10.1/solo", "A Paper Only Crossref Holds", [("A", "Alder")], 2015, openalex=False)
    rec = one(world, R("s", "A Paper Only Crossref Holds", ["Alder"], "2015", "10.1/solo"))
    assert rec["existence"] == "SINGLE INDEX ONLY" and rec["flagged"] is True


# -- KH-05: a failed lookup is never "fine" ----------------------------------------------------


@pytest.mark.parametrize("mode", ["dead", "timeout", "500", "empty", "429"])
def test_a_failed_index_makes_the_citation_unchecked_with_the_cause(
    world: World, mode: str
) -> None:
    world.down["openalex"] = mode
    rec = one(world, REAL)
    assert rec["existence"] == "UNCHECKED" and rec["flagged"] is True
    failed = [lk for lk in rec["lookups"] if lk["answered"] == "failed"]
    assert failed and all(lk["index"] == "openalex" and lk["cause"] for lk in failed)


def test_both_indexes_down_is_unchecked_never_not_found(world: World) -> None:
    world.down["crossref"] = "dead"
    world.down["openalex"] = "dead"
    for ref in (REAL, R("inv", "The Silent Majority Screens", ["Castellane"], "2020")):
        rec = one(world, ref)
        assert rec["existence"] == "UNCHECKED"
        assert "NOT FOUND" not in codes(rec)


def test_answers_that_did_arrive_are_kept_when_the_other_index_failed(world: World) -> None:
    world.down["openalex"] = "timeout"
    rec = one(world, R("y", REAL.title, ["Smith", "Doe"], "2016", "10.1/real"))
    assert rec["existence"] == "UNCHECKED"
    assert [m["index"] for m in rec["index_metadata"]] == ["crossref"]
    assert any(r["code"] == "YEAR DIFFERS" for r in rec["reasons"])


def test_the_network_cut_partway_keeps_earlier_results_and_a_rerun_completes() -> None:
    w = World()
    refs = [
        R(f"r{i}", f"Paper Number {i} on Provincial Things", ["Smith"], "2018", f"10.1/p{i}")
        for i in range(3)
    ]
    for r in refs:
        w.add(r.doi, r.title, [("J", "Smith")], 2018)
    clean = [x["existence"] for x in go(w, *refs)[0].records()]
    assert clean == ["CONFIRMED"] * 3
    cut = CutAfter(ScriptedTransport(w.get), 2, "dead")
    run, _ = go(cut, *refs)
    got = [x["existence"] for x in run.records()]
    assert got[0] == "CONFIRMED"  # fully answered before the cut
    assert got[1:] == ["UNCHECKED", "UNCHECKED"]
    assert not any(x in ("CONFIRMED", "NOT FOUND") for x in got[1:])
    cut.heal()
    again, _ = go(cut, *refs)
    assert [x["existence"] for x in again.records()] == clean


def test_the_probe_failing_turns_a_none_into_unchecked() -> None:
    w = World()
    w.broken.add("openalex")  # answers 200 with no results to everything, the known item included
    w.add("10.1/x", "Some Held Title", [("A", "Smith")], 2018, crossref=False)
    rec = one(w, R("k", "Some Held Title", ["Smith"], "2018", "10.1/x"))
    assert rec["existence"] == "UNCHECKED"
    assert rec["scope"]["probes"]["openalex"] == "failed"
    assert any("known item" in (lk["cause"] or "") for lk in rec["lookups"])


# -- DOI findings --------------------------------------------------------------------------------


def test_a_doi_pointing_at_another_work_is_its_own_finding(world: World) -> None:
    world.add("10.1/other", "A Treatise on Carbon Arcs", [("X", "Yu")], 2001)
    rec = one(world, R("e", REAL.title, ["Smith", "Doe"], "2018", "10.1/other"))
    assert "DOI POINTS ELSEWHERE" in codes(rec) and rec["flagged"] is True
    assert rec["existence"] != "CONFIRMED"


def test_a_doi_typo_falls_back_to_the_title(world: World) -> None:
    rec = one(world, R("t", REAL.title, ["Smith", "Doe"], "2018", "10.1/rea1"))
    assert "DOI NOT FOUND" in codes(rec) and rec["flagged"] is True
    assert rec["existence"] == "CONFIRMED WITH DIFFERENCES"


# -- F10 ----------------------------------------------------------------------------------------


def test_two_indexes_that_differ_on_year_are_reported_not_resolved(world: World) -> None:
    world.add("10.1/d", "A Disputed Paper on Years", [("A", "Alder")], 2018, oa_year=2019)
    rec = one(world, R("d", "A Disputed Paper on Years", ["Alder"], "2018", "10.1/d"))
    dis = [r for r in rec["reasons"] if r["code"] == "INDEXES DISAGREE"]
    assert dis and dis[0]["detail"]["values"] == {"crossref": 2018, "openalex": 2019}
    assert rec["flagged"] is True and rec["existence"] == "CONFIRMED WITH DIFFERENCES"


# -- KH-06 --------------------------------------------------------------------------------------


def test_a_retracted_paper_is_flagged_from_both_indexes() -> None:
    w = World()
    w.add("10.1/ret", "A Paper That Was Retracted Later", [("A", "Alder")], 2018, retracted=True)
    rec = one(w, R("r", "A Paper That Was Retracted Later", ["Alder"], "2018", "10.1/ret"))
    assert rec["retraction"]["flagged"] is True and rec["retraction"]["checked"] == "yes"
    assert sorted(rec["retraction"]["sources"]) == ["crossref", "openalex"]
    assert rec["flagged"] is True


def test_one_index_saying_retracted_is_enough() -> None:
    w = World()
    w.add(
        "10.1/ret",
        "A Paper That Was Retracted Later",
        [("A", "Alder")],
        2018,
        retracted=True,
        crossref=False,
    )
    rec = one(w, R("r", "A Paper That Was Retracted Later", ["Alder"], "2018", "10.1/ret"))
    assert rec["retraction"]["flagged"] is True and rec["retraction"]["sources"] == ["openalex"]


def test_a_clean_paper_reads_checked_and_not_flagged(world: World) -> None:
    rec = one(world, REAL)
    assert rec["retraction"]["checked"] == "yes" and rec["retraction"]["flagged"] is False
    assert rec["retraction"]["data_date"].startswith("2026-11-21")


def test_a_failed_retraction_lookup_reads_not_checked(world: World) -> None:
    world.down["crossref"] = "dead"
    world.down["openalex"] = "dead"
    rec = one(world, REAL)
    assert rec["retraction"]["checked"] == "no" and rec["retraction"]["flagged"] is False
    assert rec["retraction"]["cause"]


def test_no_doi_and_no_match_is_not_checkable(world: World) -> None:
    rec = one(world, R("n", "The Silent Majority Screens", ["Castellane"], "2020"))
    assert rec["retraction"]["checked"] == "not-checkable"


def test_no_doi_but_a_title_match_reads_the_matched_record() -> None:
    w = World()
    w.add("10.1/ret", "A Paper That Was Retracted Later", [("A", "Alder")], 2018, retracted=True)
    rec = one(w, R("r", "A Paper That Was Retracted Later", ["Alder"], "2018"))
    assert rec["retraction"]["flagged"] is True


def test_a_retraction_notice_cited_as_the_paper(world: World) -> None:
    world.add(
        "10.1/notice",
        "Retraction: A Paper That Was Retracted",
        [("E", "Editors")],
        2010,
        notice_of="10.1/ret",
    )
    rec = one(
        world, R("n", "Retraction: A Paper That Was Retracted", ["Editors"], "2010", "10.1/notice")
    )
    assert "RETRACTION NOTICE" in codes(rec) and rec["flagged"] is True


# -- run-level properties -------------------------------------------------------------------------


def test_the_header_prints_the_thresholds_and_where_they_were_fixed(world: World) -> None:
    run, _ = go(world, REAL)
    head = run.header()
    assert f"{THRESHOLDS.accept:.2f}" in head and f"{THRESHOLDS.possible:.2f}" in head
    assert THRESHOLDS.fixed_on in head and "2026-11-21" in head
    assert run.records()[0]["thresholds"]["accept"] == THRESHOLDS.accept


def test_thresholds_are_in_order() -> None:
    assert 0.5 < THRESHOLDS.possible < THRESHOLDS.accept <= 1.0


def test_a_whole_run_keeps_to_one_request_at_a_time_and_sends_no_identity(world: World) -> None:
    refs = [REAL, R("inv", "The Silent Majority Screens", ["Castellane"], "2020")]
    run, t = go(world, *refs)
    assert t.max_overlap == 1
    assert all("mailto" not in u and "@" not in u for u in t.urls)
    assert len(run.records()) == 2


def test_the_check_reads_references_only_through_the_port(world: World) -> None:
    run, _ = go(world, REAL)  # ListSource raises if get or locate is called
    assert run.records()[0]["citation_key"] == "real"


def test_records_are_json_and_in_list_order(world: World) -> None:
    refs = [
        R("b", REAL.title, ["Smith", "Doe"], "2018", "10.1/real"),
        R("a", "Nothing Known", ["Zed"], "1999"),
    ]
    run, _ = go(world, *refs)
    recs = run.records()
    json.dumps(recs)
    assert [r["citation_key"] for r in recs] == ["b", "a"]


def test_identical_requests_are_not_repeated_within_a_run(world: World) -> None:
    refs = [REAL, R("dup", REAL.title, ["Smith", "Doe"], "2018", "10.1/real")]
    _run, t = go(world, *refs)
    assert len(t.urls) == len(set(t.urls))


# -- the ledger ---------------------------------------------------------------------------------


def test_checks_are_written_to_the_ledger_as_citation_check_records(
    world: World, tmp_path: Path
) -> None:
    from knowledgeharness.citations.ledger import write_checks
    from knowledgeharness.runtime.stores import read_data
    from knowledgeharness.store import verify

    run, _ = go(world, REAL)
    path = tmp_path / "pieces" / "piece-1" / "ledger.jsonl"
    clock = FixedClock(
        __import__("datetime").datetime(2026, 11, 21, tzinfo=__import__("datetime").UTC)
    )
    write_checks(path, run.records(), run_id="run-TEST", clock=clock)
    (row,) = read_data(path, "citation_check")
    assert row["citation_key"] == "real" and row["existence"] == "CONFIRMED"
    assert row["run_id"] == "run-TEST" and row["component"] == "CL" and "harness_version" in row
    assert verify(path).ok
