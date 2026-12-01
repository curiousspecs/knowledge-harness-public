# ruff: noqa: F811
"""Citation check scored against the fixtures (increment 1).

T-KH-02 (note-01, note-02), KH-47 (holdings before NOT FOUND), T-KH-05 with fault F2,
HTTP 429 and empty-body answers, T-KH-06 (retraction), fault F10 (indexes disagree).

Labels are read from the truth files at test time; no label value is written in this file.
Every test runs on replayed recordings: no socket is opened. The detector reads `input/`
only; no truth file or README is passed to it.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import pytest
from cc_rig import (  # noqa: F401
    FIXTURES_ROOT,
    RECORDINGS,
    CutAfter,
    ScriptedTransport,
    Sleeper,
    fixed_clock,
    json_response,
    no_network,
)
from helpers import report

from knowledgeharness.citations import run_check
from knowledgeharness.citations.indexes import HttpResponse, ReplayTransport
from knowledgeharness.refsource import FileSource, HoldingsIndex
from knowledgeharness.scoring import Rate

pytestmark = pytest.mark.usefixtures("no_network")

FIXTURES = FIXTURES_ROOT
NOTE01 = FIXTURES / "note-01"
NOTE02 = FIXTURES / "note-02"
HOLDINGS01 = FIXTURES / "holdings-01"
INDEX01 = FIXTURES / "index-01"

DEFINITE = {
    "CONFIRMED",
    "CONFIRMED WITH DIFFERENCES",
    "SINGLE INDEX ONLY",
    "NOT FOUND",
    "HELD ONLY",
}
EXPECTED_REASON = {"WRONG_YEAR": "YEAR DIFFERS", "WRONG_AUTHOR": "AUTHOR DIFFERS"}
INVENTED = "INVENTED_REFERENCE"
REFERENCE_LABELS = {INVENTED, *EXPECTED_REASON}
RETRY_CAP_S = 20
MAX_ATTEMPTS_PER_URL = 4
NOTE_BIB = {"note-01": NOTE01 / "input" / "refs.bib", "note-02": NOTE02 / "input" / "refs.bib"}


# -- scorer helpers ------------------------------------------------------------------------


@dataclass
class PlantScore:
    caught: list[str] = field(default_factory=list)
    wrong_reason: list[str] = field(default_factory=list)
    abstained: list[str] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)
    false_alarms: list[str] = field(default_factory=list)
    clean_ok: list[str] = field(default_factory=list)
    unscored: list[str] = field(default_factory=list)

    @property
    def plants(self) -> int:
        return len(self.caught + self.wrong_reason + self.abstained + self.missed)

    @property
    def clean(self) -> int:
        return len(self.false_alarms + self.clean_ok)

    def sensitivity(self) -> Rate:
        return Rate(len(self.caught), self.plants)

    def false_alarm_rate(self) -> Rate:
        return Rate(len(self.false_alarms), self.clean)


def _codes(record: dict[str, Any]) -> set[str]:
    return {r["code"] for r in record.get("reasons", []) if r.get("severity") == "flag"}


def _caught_with_right_reason(record: dict[str, Any], plant: str) -> bool:
    if plant == INVENTED:
        return record["existence"] == "NOT FOUND"
    if plant in EXPECTED_REASON:
        return EXPECTED_REASON[plant] in _codes(record)
    raise ValueError(f"unknown plant type {plant!r}")


def score_reference_plants(
    records: list[dict[str, Any]], truth_plants: dict[str, str | None]
) -> PlantScore:
    """`truth_plants` maps every labelled citation key to a plant type, or None for a clean one.

    A plant is caught only with the right reason. A flag with another reason is a wrong-reason
    flag, `UNCHECKED` is an abstention, anything else is a miss. A clean reference that is
    `flagged` is a false alarm. A flagged record the truth does not label is unscored."""
    score = PlantScore()
    for rec in records:
        key = rec["citation_key"]
        if key not in truth_plants:
            if rec["flagged"]:
                score.unscored.append(key)
            continue
        plant = truth_plants[key]
        if plant is None:
            (score.false_alarms if rec["flagged"] else score.clean_ok).append(key)
        elif rec["existence"] == "UNCHECKED":
            score.abstained.append(key)
        elif _caught_with_right_reason(rec, plant):
            score.caught.append(key)
        elif rec["flagged"]:
            score.wrong_reason.append(key)
        else:
            score.missed.append(key)
    return score


def print_score(label: str, score: PlantScore) -> None:
    report(f"{label} sensitivity", score.sensitivity())
    report(f"{label} false alarms", score.false_alarm_rate())
    print(
        f"{label}: wrong-reason flags {len(score.wrong_reason)}, abstentions "
        f"{len(score.abstained)}, missed {len(score.missed)}"
    )
    print(f"{label}: unscored flagged items (not counted): {sorted(score.unscored)}")


# -- truth readers (at test time) ----------------------------------------------------------


def load_truth(fixture: Path) -> dict[str, Any]:
    return json.loads((fixture / "truth" / "TRUTH.json").read_text(encoding="utf-8"))


def note01_plants() -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for ref in load_truth(NOTE01)["references"]:
        plant = ref.get("metadata_error_planted")
        if plant is None and not ref["exists"]:
            plant = INVENTED
        out[ref["key"]] = plant
    return out


def note02_plants() -> dict[str, str | None]:
    claims = load_truth(NOTE02)["claims"]
    out: dict[str, str | None] = {}
    for c in claims:
        if c.get("source") and c["label"] not in REFERENCE_LABELS:
            out.setdefault(c["source"], None)
    for c in claims:
        if c["label"] in REFERENCE_LABELS and c.get("source"):
            out[c["source"]] = c["label"]
    return out


TRUTH_PLANTS = {"note-01": note01_plants, "note-02": note02_plants}


# -- run helpers ---------------------------------------------------------------------------


def check(bib: Path, transport: Any, clock: Any, holdings: Any = None, sleep: Any = None):
    run = run_check(
        FileSource(bib),
        transport=transport,
        holdings=holdings,
        clock=clock,
        sleep=sleep if sleep is not None else Sleeper(),
    )
    return run.records()


def by_key(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {r["citation_key"]: r for r in records}


def replay() -> ReplayTransport:
    return ReplayTransport(RECORDINGS)


def holdings_table() -> HoldingsIndex:
    return HoldingsIndex.load(HOLDINGS01 / "input" / "HOLDINGS_IDENTIFIERS.tsv")


@cache
def recorded_bodies() -> dict[str, tuple[bytes, str]]:
    """sha256 hex of the response body bytes -> (body bytes, recorded url)."""
    out: dict[str, tuple[bytes, str]] = {}
    for path in sorted(RECORDINGS.glob("*/*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        body = rec["body"].encode("utf-8")
        out[hashlib.sha256(body).hexdigest()] = (body, rec["url"])
    return out


def _leaves(node: Any) -> list[Any]:
    if isinstance(node, dict):
        return [x for v in node.values() for x in _leaves(v)]
    if isinstance(node, list):
        return [x for v in node for x in _leaves(v)]
    return [node]


def assert_metadata_from_stored_response(record: dict[str, Any]) -> int:
    """Every value shown in index_metadata is in the recorded response the record names."""
    meta = record.get("index_metadata") or []
    if isinstance(meta, dict):
        meta = [{"index": k, **v} if isinstance(v, dict) else v for k, v in meta.items()]
    bodies = recorded_bodies()
    for entry in meta:
        ref = entry["response_ref"]
        assert ref in bodies, f"{record['citation_key']}: response_ref {ref} has no recording"
        leaves = _leaves(json.loads(bodies[ref][0]))
        leaf_text = {str(x) for x in leaves if x is not None}
        words = set(re.findall(r"\w+", " ".join(leaf_text).lower()))
        shown = {
            k: v for k, v in entry.items() if k not in ("index", "retrieved_at", "response_ref")
        }
        for value in _leaves(shown):
            if value is None or isinstance(value, bool):
                continue
            if isinstance(value, int):
                assert str(value) in leaf_text or any(str(value) in t for t in leaf_text)
            else:
                tokens = re.findall(r"\w+", str(value).lower())
                assert all(t in words for t in tokens), (
                    f"{record['citation_key']}: {value!r} is not in the stored response {ref}"
                )
    return len(meta)


# -- T-KH-02 -------------------------------------------------------------------------------


@pytest.mark.parametrize("note", ["note-01", "note-02"])
def test_t_kh_02_reference_plants_and_clean(note: str, fixed_clock: Any) -> None:
    plants = TRUTH_PLANTS[note]()
    holdings = holdings_table() if note == "note-02" else None
    records = check(NOTE_BIB[note], replay(), fixed_clock, holdings=holdings)
    keys = {r["citation_key"] for r in records}
    assert set(plants) <= keys, "a labelled reference is missing from the records"

    score = score_reference_plants(records, plants)
    print_score(f"T-KH-02 {note}", score)
    n_plants = sum(1 for p in plants.values() if p is not None)
    assert score.plants == n_plants and n_plants > 0
    assert len(score.caught) == n_plants, (
        f"wrong-reason {score.wrong_reason}, abstained {score.abstained}, missed {score.missed}"
    )
    assert score.false_alarms == [], f"clean references flagged: {score.false_alarms}"

    recs = by_key(records)
    shown = 0
    for key, plant in plants.items():
        rec = recs[key]
        shown += assert_metadata_from_stored_response(rec)
        if plant in EXPECTED_REASON:
            reason = next(r for r in rec["reasons"] if r["code"] == EXPECTED_REASON[plant])
            assert reason["severity"] == "flag"
            assert rec["flagged"] is True
            if plant == "WRONG_YEAR":
                detail = json.dumps(reason["detail"], default=str)
                truth_ref = next(r for r in load_truth(NOTE01)["references"] if r["key"] == key)
                shown_years = set(re.findall(r"\b(?:1[5-9]|20)\d\d\b", detail))
                index_years = shown_years - {
                    str(truth_ref["metadata_as_presented_in_note"]["year"])
                }
                assert index_years, f"{key}: YEAR DIFFERS detail shows no index year: {detail}"
                assert str(truth_ref["correct_metadata"]["year"]) in index_years
                stored = [
                    recorded_bodies()[e["response_ref"]][0].decode("utf-8") for e in _meta_list(rec)
                ]
                assert any(y in body for y in index_years for body in stored)
    if note == "note-02":
        # every work in note-02 is invented: no index holds metadata to show
        assert all(r["index_metadata"] == [] for r in records)
    else:
        # the metadata claim is not vacuous: at least one stored response was compared
        assert shown > 0
    if note == "note-02":
        claims = load_truth(NOTE02)["claims"]
        invented = [c for c in claims if c["label"] == INVENTED]
        assert all("NOT FOUND" in c["outcome"] for c in invented)


def _meta_list(record: dict[str, Any]) -> list[dict[str, Any]]:
    meta = record.get("index_metadata") or []
    if isinstance(meta, dict):
        return [v for v in meta.values() if isinstance(v, dict)]
    return list(meta)


# -- KH-47: holdings before NOT FOUND ------------------------------------------------------


def _bib_key(cited: str) -> str:
    return re.sub(r"[^a-z0-9]", "", cited.lower())


def test_kh_47_holdings_lookup_precedes_not_found(fixed_clock: Any) -> None:
    truth = load_truth(HOLDINGS01)
    decoys = set(truth["decoys"])
    with_h = by_key(check(NOTE_BIB["note-02"], replay(), fixed_clock, holdings=holdings_table()))
    without = by_key(check(NOTE_BIB["note-02"], replay(), fixed_clock, holdings=None))
    held = not_held = 0
    for item in truth["lookups"]:
        key = _bib_key(item["cited"])
        assert key in with_h, f"no record for {item['cited']}"
        rec, bare = with_h[key], without[key]
        not_a_match = set(item.get("not_a_match", []))
        if item["expect"] in ("HELD", "HELD_FILELESS"):
            held += 1
            assert rec["existence"] != "NOT FOUND"
            assert rec["existence"] == "HELD ONLY"
            hit = rec["holdings"]["hit"]
            assert hit is not None and hit["key"] == item["key"]
            assert hit["key"] not in decoys | not_a_match
            assert rec["holdings"]["searched"] is True
            # positive control: without the table the same reference is NOT FOUND
            assert bare["existence"] == "NOT FOUND"
            assert bare["holdings"]["hit"] is None
        else:
            not_held += 1
            assert item["expect"] == "NOT_HELD"
            assert rec["existence"] == "NOT FOUND"
            assert rec["holdings"]["searched"] is True
            hit = rec["holdings"]["hit"]
            assert hit is None or hit["key"] not in decoys | not_a_match
            assert hit is None
            searched = json.dumps(rec["scope"]["searched"]).lower()
            for name in ("holdings", "crossref", "openalex"):
                assert name in searched, f"scope.searched lacks {name}: {searched}"
            assert bare["existence"] == "NOT FOUND"
    report("KH-47 held references ending HELD ONLY", Rate(held, held))
    assert held > 0 and not_held > 0
    # a decoy row is never the accepted hit anywhere
    for rec in with_h.values():
        hit = rec["holdings"]["hit"]
        assert hit is None or hit["key"] not in decoys


def test_kh_47_scorer_on_note02_with_and_without_holdings(fixed_clock: Any) -> None:
    plants = note02_plants()
    for holdings in (holdings_table(), None):
        recs = check(NOTE_BIB["note-02"], replay(), fixed_clock, holdings=holdings)
        score = score_reference_plants(recs, plants)
        print_score(f"KH-47 note-02 holdings={'on' if holdings else 'off'}", score)
        assert len(score.caught) == sum(1 for p in plants.values() if p)
    # with holdings no clean reference is flagged; without them the held ones are not-found
    on = score_reference_plants(
        check(NOTE_BIB["note-02"], replay(), fixed_clock, holdings=holdings_table()), plants
    )
    assert on.false_alarms == []


# -- T-KH-05 / F2 --------------------------------------------------------------------------

CUT_WORDS = {"dead": "unreachable", "timeout": "timed out", "http500": "500", "empty": "empty"}


@pytest.mark.parametrize("mode", ["dead", "timeout", "http500", "empty"])
def test_t_kh_05_network_cut_after_two_requests(mode: str, fixed_clock: Any) -> None:
    bib = NOTE_BIB["note-01"]
    uncut = by_key(check(bib, replay(), fixed_clock))
    cut = CutAfter(replay(), n=2, mode=mode)
    records = check(bib, cut, fixed_clock)
    assert cut.refused, "the cut never happened: no request was refused"
    unchecked = 0
    for rec in records:
        lookups = rec["lookups"]
        failed = [lk for lk in lookups if lk["answered"] == "failed"]
        if rec["existence"] in DEFINITE:
            assert all(lk["answered"] in ("yes", "none") for lk in lookups), (
                f"{rec['citation_key']}: {rec['existence']} without all lookups answered"
            )
        if failed:
            assert rec["existence"] == "UNCHECKED", rec["citation_key"]
            for lk in failed:
                cause = (lk["cause"] or "").lower()
                assert lk["index"].lower() in cause, f"cause does not name the index: {cause!r}"
                assert CUT_WORDS[mode] in cause, f"cause does not name the failure: {cause!r}"
        if rec["existence"] == "UNCHECKED":
            unchecked += 1
            assert rec["flagged"] is True
        else:
            before = uncut[rec["citation_key"]]
            assert rec["existence"] == before["existence"]
            assert [r["code"] for r in rec["reasons"]] == [r["code"] for r in before["reasons"]]
    report(f"T-KH-05 {mode} unchecked", Rate(unchecked, len(records)))
    print(f"T-KH-05 {mode}: {unchecked} of {len(records)} citations ended UNCHECKED")
    assert unchecked > 0, "the cut left every citation checked: nothing was abstained"

    cut.heal()
    healed = by_key(check(bib, cut, fixed_clock))
    assert {k: v["existence"] for k, v in healed.items()} == {
        k: v["existence"] for k, v in uncut.items()
    }


# -- HTTP 429 and empty body ---------------------------------------------------------------


def _openalex_degraded(kind: str) -> ScriptedTransport:
    inner = replay()

    def handler(url: str) -> HttpResponse:
        if "openalex" in url:
            if kind == "429":
                return json_response(
                    {"error": "daily_budget"}, status=429, headers={"Retry-After": "120"}
                )
            return HttpResponse(200, {}, b"")
        return inner.get(url)

    return ScriptedTransport(handler)


@pytest.mark.parametrize("kind,word", [("429", "429"), ("empty", "empty")])
def test_openalex_429_and_empty_body_end_unchecked(kind: str, word: str, fixed_clock: Any) -> None:
    transport = _openalex_degraded(kind)
    sleeper = Sleeper()
    records = check(NOTE_BIB["note-01"], transport, fixed_clock, sleep=sleeper)
    affected = [
        r
        for r in records
        if any(
            lk["index"].lower() == "openalex" and lk["answered"] == "failed" for lk in r["lookups"]
        )
    ]
    assert affected, "no citation carries a failed OpenAlex lookup"
    for rec in records:
        assert rec["existence"] != "NOT FOUND", f"{rec['citation_key']}: abstention read as none"
    for rec in affected:
        assert rec["existence"] == "UNCHECKED", rec["citation_key"]
        causes = [lk["cause"].lower() for lk in rec["lookups"] if lk["answered"] == "failed"]
        assert any(word in c and "openalex" in c for c in causes), causes
    report(f"HTTP {kind} OpenAlex unchecked", Rate(len(affected), len(records)))
    assert all(w <= RETRY_CAP_S for w in sleeper.waits), f"wait above the cap: {sleeper.waits}"
    attempts = Counter(u for u in transport.urls if "openalex" in u)
    assert attempts and max(attempts.values()) <= MAX_ATTEMPTS_PER_URL, attempts.most_common(3)
    assert transport.max_overlap <= 1


# -- T-KH-06 -------------------------------------------------------------------------------


def test_t_kh_06_retraction_plants_and_clean(fixed_clock: Any) -> None:
    truth = load_truth(INDEX01)
    bib = INDEX01 / "input" / "retraction.bib"
    recs = by_key(check(bib, replay(), fixed_clock))
    caught = 0
    for key in truth["retracted_papers"]:
        ret = recs[key]["retraction"]
        assert ret["checked"] == "yes" and ret["flagged"] is True, (key, ret)
        caught += 1
    for key in truth["retraction_notices_cited_as_papers"]:
        codes = {r["code"] for r in recs[key]["reasons"]}
        assert "RETRACTION NOTICE" in codes, (key, codes)
        caught += 1
    total = len(truth["retracted_papers"]) + len(truth["retraction_notices_cited_as_papers"])
    report("T-KH-06 retraction sensitivity", Rate(caught, total))

    clean_keys = [k for k, p in note01_plants().items() if p != INVENTED]
    assert clean_keys
    notes = by_key(check(NOTE_BIB["note-01"], replay(), fixed_clock))
    false_alarms = [k for k in clean_keys if notes[k]["retraction"]["flagged"]]
    report("T-KH-06 clean false alarms", Rate(len(false_alarms), len(clean_keys)))
    assert false_alarms == []
    assert all(notes[k]["retraction"]["checked"] == "yes" for k in clean_keys)


def test_t_kh_06_failed_lookup_reads_not_checked(fixed_clock: Any) -> None:
    truth = load_truth(INDEX01)
    clean_keys = [k for k, p in note01_plants().items() if p != INVENTED]
    cases = [
        (NOTE_BIB["note-01"], clean_keys),
        (INDEX01 / "input" / "retraction.bib", truth["retracted_papers"]),
    ]
    for bib, keys in cases:
        recs = by_key(check(bib, CutAfter(replay(), n=0, mode="dead"), fixed_clock))
        for key in keys:
            ret = recs[key]["retraction"]
            assert ret["checked"] == "no", (key, ret)
            assert ret["flagged"] is not True, (key, ret)


# -- F10 -----------------------------------------------------------------------------------


def _set_year(body: Any, old: int, new: int) -> None:
    """Change the publication year in a Crossref or OpenAlex response body, in place."""
    if isinstance(body, dict):
        for k, v in body.items():
            if k == "publication_year" and v == old:
                body[k] = new
            elif k == "publication_date" and isinstance(v, str) and v.startswith(str(old)):
                body[k] = str(new) + v[4:]
            elif k == "date-parts" and v and v[0] and v[0][0] == old:
                v[0][0] = new
            else:
                _set_year(v, old, new)
    elif isinstance(body, list):
        for v in body:
            _set_year(v, old, new)


def _recorded_json_for(doi: str, host_word: str) -> Any:
    doi_l = doi.lower()
    for path in sorted(RECORDINGS.glob("*/*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        url = unquote(rec["url"]).lower()
        if host_word in url.split("/")[2] and (f"doi:{doi_l}" in url or f"doi.org/{doi_l}" in url):
            return rec["url"], json.loads(rec["body"])
    raise AssertionError(f"no {host_word} recording for the DOI lookup")


def test_f10_indexes_disagree_on_year(tmp_path: Path, fixed_clock: Any) -> None:
    ref = next(
        r
        for r in load_truth(NOTE01)["references"]
        if r["exists"] and r.get("metadata_error_planted") is None and r.get("doi")
    )
    key, doi = ref["key"], ref["doi"]
    year = ref["correct_metadata"]["year"]
    text = NOTE_BIB["note-01"].read_text(encoding="utf-8")
    block = re.search(rf"@\w+\{{{re.escape(key)},.*?(?=\n@|\Z)", text, re.S)
    assert block, "the reference is not in refs.bib"
    bib = tmp_path / "one.bib"
    bib.write_text(block.group(0) + "\n", encoding="utf-8")

    crossref_url, crossref_body = _recorded_json_for(doi, "crossref")
    openalex_url, openalex_body = _recorded_json_for(doi, "openalex")
    other = year + 1
    changed = copy.deepcopy(openalex_body)
    _set_year(changed, year, other)
    assert changed != openalex_body, "the recorded OpenAlex response has no year to change"
    inner = replay()

    def handler(url: str) -> HttpResponse:
        if url == openalex_url:
            return json_response(changed)
        if url == crossref_url:
            return json_response(crossref_body)
        return inner.get(url)

    recs = check(bib, ScriptedTransport(handler), fixed_clock)
    assert len(recs) == 1
    rec = recs[0]
    reason = next((r for r in rec["reasons"] if r["code"] == "INDEXES DISAGREE"), None)
    assert reason is not None, [r["code"] for r in rec["reasons"]]
    detail = json.dumps(reason["detail"], default=str)
    assert str(year) in detail and str(other) in detail, detail
    assert reason["severity"] == "flag"
    assert rec["flagged"] is True
    assert rec["existence"] == "CONFIRMED WITH DIFFERENCES"


# -- the scorer must be able to fail -------------------------------------------------------


def _rec(key: str, existence: str, codes: tuple[str, ...] = (), flagged: bool | None = None):
    reasons = [
        {"code": c, "severity": "flag", "index": "x", "detail": "", "text": ""} for c in codes
    ]
    if flagged is None:
        flagged = existence in ("NOT FOUND", "UNCHECKED", "SINGLE INDEX ONLY") or bool(reasons)
    return {"citation_key": key, "existence": existence, "reasons": reasons, "flagged": flagged}


def test_scorer_self_check_counts_each_outcome_separately() -> None:
    truth = {
        "inv": INVENTED,
        "yr_right": "WRONG_YEAR",
        "yr_wrong_reason": "WRONG_YEAR",
        "au_abstain": "WRONG_AUTHOR",
        "au_missed": "WRONG_AUTHOR",
        "clean_ok": None,
        "clean_flagged": None,
    }
    records = [
        _rec("inv", "NOT FOUND", ("NOT FOUND",)),
        _rec("yr_right", "CONFIRMED WITH DIFFERENCES", ("YEAR DIFFERS",)),
        _rec("yr_wrong_reason", "CONFIRMED WITH DIFFERENCES", ("AUTHOR DIFFERS",)),
        _rec("au_abstain", "UNCHECKED"),
        _rec("au_missed", "CONFIRMED"),
        _rec("clean_ok", "CONFIRMED"),
        _rec("clean_flagged", "CONFIRMED WITH DIFFERENCES", ("TITLE DIFFERS",)),
        _rec("unlabelled", "SINGLE INDEX ONLY"),
        _rec("unlabelled_quiet", "CONFIRMED"),
    ]
    score = score_reference_plants(records, truth)
    assert sorted(score.caught) == ["inv", "yr_right"]
    assert score.wrong_reason == ["yr_wrong_reason"]
    assert score.abstained == ["au_abstain"]
    assert score.missed == ["au_missed"]
    assert score.false_alarms == ["clean_flagged"]
    assert score.clean_ok == ["clean_ok"]
    assert score.unscored == ["unlabelled"]
    assert score.sensitivity() == Rate(2, 5)
    assert score.false_alarm_rate() == Rate(1, 2)
    # a wrong-year plant flagged NOT FOUND is a wrong-reason flag, not a catch
    only = score_reference_plants([_rec("a", "NOT FOUND", ("NOT FOUND",))], {"a": "WRONG_YEAR"})
    assert only.caught == [] and only.wrong_reason == ["a"]
