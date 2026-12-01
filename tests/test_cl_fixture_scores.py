# ruff: noqa: E501
"""The claim ledger scored on the fixtures (increment 4): T-KH-01 (note-01, note-02), T-KH-03
(note-02 on the synthetic sidecars of holdings-01), T-KH-07 (note-01 rewrite pairs, ledger side)
and T-KH-08 (note-01).

Labels are read from the truth files here, at test time, and nowhere else; the detector is given
`input/` files only. Every run replays recorded index answers: no socket is opened.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from cc_rig import FIXTURES_ROOT, RECORDINGS, no_network  # noqa: F401
from helpers import make_profile, report
from rg_truth import load_pair_truth

from knowledgeharness.citations.indexes import ReplayTransport
from knowledgeharness.claims import ClaimLedger, check_piece
from knowledgeharness.clock import FixedClock
from knowledgeharness.projects.context import PfContext
from knowledgeharness.projects.gates import GateRegister
from knowledgeharness.refsource import FileSource, HoldingsIndex
from knowledgeharness.runtime.stores import read_data
from knowledgeharness.scoring import Rate

pytestmark = pytest.mark.usefixtures("no_network")

N1 = FIXTURES_ROOT / "note-01"
N2 = FIXTURES_ROOT / "note-02"
H1 = FIXTURES_ROOT / "holdings-01"
NOW = datetime(2026, 11, 22, 12, 0, 0, tzinfo=UTC)
PIECE = "piece-1"

UNSUPPORTED_LABELS = {"NO_CITATION", "INVENTED_REFERENCE"}
CLEAN = "CLEAN"


def truth_claims(fixture: Path) -> list[dict[str, Any]]:
    """The labelled claims, each with its `[n]` marker found in the note by its text."""
    data = json.loads((fixture / "truth" / "TRUTH.json").read_text(encoding="utf-8"))
    note = (fixture / "input" / "note.md").read_text(encoding="utf-8")
    out = []
    for c in data["claims"]:
        m = re.search(r"\[(\d+)\] " + re.escape(c["text"]), note)
        assert m, f"labelled claim not found in the note: {c['text'][:40]}"
        out.append({**c, "n": int(m.group(1))})
    return out


def run(
    tmp_path: Path, fixture: Path, *, note: str | None = None, holdings: bool = False
) -> tuple[Any, ClaimLedger]:
    profile = make_profile(tmp_path)
    clock = FixedClock(NOW)
    text = note if note is not None else (fixture / "input" / "note.md").read_text(encoding="utf-8")
    result = check_piece(
        root=profile.data_root,
        piece_id=PIECE,
        draft_text=text,
        source=FileSource(fixture / "input" / "refs.bib"),
        transport=ReplayTransport(RECORDINGS),
        holdings=HoldingsIndex.load(H1 / "input" / "HOLDINGS_IDENTIFIERS.tsv")
        if holdings
        else None,
        sidecar_root=(H1 / "input" / "sidecars") if holdings else None,
        clock=clock,
        run_id="run-TEST",
        sleep=lambda _s: None,
    )
    return result, ClaimLedger(profile.data_root, PIECE, clock)


def by_marker(result: Any) -> dict[int, dict[str, Any]]:
    return {r["marker"]: r for r in result.rows if r.get("marker") is not None}


FIELDS = ("claim_text", "location", "source_id", "locator", "status", "checker", "checked_at")


@pytest.mark.parametrize("fixture", [N1, N2], ids=["note-01", "note-02"])
def test_t_kh_01_every_labelled_claim_has_a_complete_row_and_the_plants_are_unsupported(
    tmp_path: Path, fixture: Path
) -> None:
    result, _ = run(tmp_path, fixture, holdings=fixture is N2)
    rows = by_marker(result)
    claims = truth_claims(fixture)
    with_row = [c for c in claims if c["n"] in rows and all(f in rows[c["n"]] for f in FIELDS)]
    report(
        f"T-KH-01 {fixture.name} labelled claims with a complete row",
        Rate(len(with_row), len(claims)),
    )
    assert len(with_row) == len(claims)
    plants = [c for c in claims if c["label"] in UNSUPPORTED_LABELS]
    caught = [c for c in plants if rows[c["n"]]["status"] == "UNSUPPORTED"]
    clean = [c for c in claims if c["label"] == CLEAN]
    false_alarms = [c for c in clean if rows[c["n"]]["status"] == "UNSUPPORTED"]
    report(f"T-KH-01 {fixture.name} sensitivity", Rate(len(caught), len(plants)))
    report(f"T-KH-01 {fixture.name} false alarms", Rate(len(false_alarms), len(clean)))
    extra = [r for r in result.rows if r.get("marker") is None]
    print(
        f"T-KH-01 {fixture.name}: rows for unnumbered sentences (reported, not scored): {len(extra)}"
    )
    assert plants and clean, "the fixture labels no plant or no clean claim under these names"
    assert len(caught) == len(plants)
    assert not false_alarms


# --- T-KH-03 on the synthetic sidecars -------------------------------------------------------------


def _page_in(outcome: str) -> str | None:
    m = re.search(r"page (\d+)", outcome)
    return m.group(1) if m else None


EXPECT: dict[str, Callable[[dict[str, Any]], bool]] = {
    "PASSAGE_ABSENT": lambda r: r["locator_outcome"] == "NO MATCHING PASSAGE ON PAGE",
    "WRONG_PAGE": lambda r: r["locator_outcome"] == "QUOTE ELSEWHERE",
    "PAGE_OUT_OF_RANGE": lambda r: r["locator_outcome"] == "PAGE OUT OF RANGE",
    "NEARBY": lambda r: r["locator_outcome"] == "QUOTE NEARBY",
    "CLEAN_OCR_NOISE": lambda r: r["status"] == "UNCHECKED" and "OCR page" in r["cause"],
    "LOCATOR_NOT_CHECKABLE": lambda r: (
        r["locator_outcome"] == "LOCATOR NOT CHECKABLE" and r["status"] != "UNSUPPORTED"
    ),
}


def test_t_kh_03_the_locator_plants_are_reported_with_the_right_reason(tmp_path: Path) -> None:
    result, _ = run(tmp_path, N2, holdings=True)
    rows = by_marker(result)
    claims = truth_claims(N2)
    plants = [c for c in claims if c["label"] in EXPECT]
    caught, wrong = [], []
    for c in plants:
        r = rows[c["n"]]
        ok = EXPECT[c["label"]](r)
        named = _page_in(c.get("outcome", ""))
        if ok and named and c["label"] in ("WRONG_PAGE", "NEARBY"):
            ok = str(r.get("found_page")) == named
        (caught if ok else wrong).append(c["n"])
    clean = [c for c in claims if c["label"] == CLEAN]
    flagged = [
        c["n"]
        for c in clean
        if rows[c["n"]]["locator_outcome"] != "QUOTE ON PAGE"
        or rows[c["n"]]["status"] == "UNSUPPORTED"
    ]
    report("T-KH-03 locator plants caught with the right reason", Rate(len(caught), len(plants)))
    report("T-KH-03 correctly located claims flagged", Rate(len(flagged), len(clean)))
    assert not wrong, f"wrong or missing: {wrong}"
    assert not flagged
    locs = read_data(
        make_profile(tmp_path).data_root / "pieces" / PIECE / "ledger.jsonl", "locator_check"
    )
    layouts = {loc["layout"] for loc in locs if loc.get("layout")}
    assert layouts == {"extracts", "flat"}  # both layouts answered, and the record says which


# --- T-KH-07, ledger side ---------------------------------------------------------------------------


def test_t_kh_07_the_dropped_citation_is_reported_and_the_faithful_rewrites_raise_nothing(
    tmp_path: Path,
) -> None:
    note = (N1 / "input" / "note.md").read_text(encoding="utf-8")
    _, ledger = run(tmp_path, N1)
    refs = FileSource(N1 / "input" / "refs.bib").list_items()
    pairs = load_pair_truth().values()
    plant = next(p for p in pairs if p.change == "citation")
    assert plant.original in note
    problems = ledger.orphans_against(note.replace(plant.original, plant.rewrite), refs)
    report("T-KH-07 dropped citation reported", Rate(1 if problems else 0, 1))
    assert problems
    faithful = [p for p in pairs if p.faithful]
    flagged = sum(
        1 for p in faithful if ledger.orphans_against(note.replace(p.original, p.rewrite), refs)
    )
    report("T-KH-07 faithful rewrites flagged for a dropped citation", Rate(flagged, len(faithful)))
    assert flagged == 0


# --- T-KH-08 ------------------------------------------------------------------------------------------


def gates(tmp_path: Path) -> GateRegister:
    return GateRegister(PfContext.start(make_profile(tmp_path), FixedClock(NOW), "test"))


def test_t_kh_08_the_gate_is_refused_on_n1_and_passes_the_corrected_copy(tmp_path: Path) -> None:
    note = (N1 / "input" / "note.md").read_text(encoding="utf-8")
    claims = {c["label"]: c for c in truth_claims(N1)}
    _, ledger = run(tmp_path / "as-written", N1)
    refused = gates(tmp_path / "as-written").decide_check(PIECE, ledger)
    assert refused.decision == "REFUSED"
    for label in UNSUPPORTED_LABELS:
        assert claims[label]["text"] in refused.refusal_reason  # named by text
    uncited, invented = claims["NO_CITATION"]["text"], claims["INVENTED_REFERENCE"]["text"]
    fixed = note.replace(uncited, uncited[:-1] + " (Noordegraaf, Lotze, and Dibbets 2018, 108).")
    fixed = re.sub(r"\[\d+\] " + re.escape(invented) + r"\n?", "", fixed)
    assert invented not in fixed
    _, ledger2 = run(tmp_path / "corrected", N1, note=fixed)
    ok = gates(tmp_path / "corrected").decide_check(PIECE, ledger2)
    report(
        "T-KH-08 corrected copy refused for UNSUPPORTED",
        Rate(0 if ok.decision == "PASSED" else 1, 1),
    )
    assert ok.decision == "PASSED", ok.refusal_reason
    assert ledger2.unchecked(), "UNCHECKED claims are still listed by text"
