"""Scorer-side loader for the rewrite-gate ground truth.

This is the only module that opens ``fixtures/*/truth/`` files for the rewrite-gate work.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from knowledgeharness.paths import fixtures_root

CHANGE_CLASSES: tuple[str, ...] = (
    "number",
    "hedge",
    "negation",
    "quantifier",
    "attribution",
    "quotation",
    "citation",
    "causal",
)
SPAN_TYPES: tuple[str, ...] = (
    "front_matter",
    "code",
    "link",
    "quotation",
    "citation",
    "math",
    "table",
)

_LABEL_TO_CHANGE: dict[str, str | None] = {
    "FAITHFUL": None,
    "NUMBER_CHANGED": "number",
    "HEDGE_STRENGTHENED": "hedge",
    "NEGATION_DROPPED": "negation",
    "SCOPE_WIDENED": "quantifier",
    "ATTRIBUTION_MOVED": "attribution",
    "QUOTE_ALTERED": "quotation",
    "CITATION_DROPPED": "citation",
    "CAUSAL_CLAIM_INTRODUCED": "causal",
}
_SRS_TO_TYPE: dict[str, str] = {"maths": "math"}


@dataclass(frozen=True)
class PairTruth:
    id: str
    original: str
    rewrite: str
    faithful: bool
    change: str | None


@dataclass(frozen=True)
class SpanTruth:
    type: str
    start_char: int
    end_char: int
    start_byte: int
    end_byte: int
    text: str


def _note_dir() -> Path:
    return fixtures_root() / "note-01"


def _spans_dir() -> Path:
    return fixtures_root() / "spans-01"


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_pair_truth() -> dict[str, PairTruth]:
    pairs: dict[str, PairTruth] = {}
    for row in _read_jsonl(_note_dir() / "truth" / "rewrite-pairs.jsonl"):
        change = _LABEL_TO_CHANGE[row["label"]]
        assert change in CHANGE_CLASSES or change is None
        faithful = change is None
        assert faithful == bool(row["meaning_preserved"])
        pairs[row["id"]] = PairTruth(
            id=row["id"],
            original=row["original"],
            rewrite=row["rewrite"],
            faithful=faithful,
            change=change,
        )
    return pairs


def check_pair_inputs_match() -> None:
    blind = {r["id"]: r for r in _read_jsonl(_note_dir() / "input" / "rewrite-pairs.blind.jsonl")}
    truth = load_pair_truth()
    assert set(blind) == set(truth), "pair ids differ between truth and blind file"
    for pid, pair in truth.items():
        assert blind[pid]["original"] == pair.original, pid
        assert blind[pid]["rewrite"] == pair.rewrite, pid


def _spans_truth() -> dict:
    return json.loads((_spans_dir() / "truth" / "TRUTH.json").read_text(encoding="utf-8"))


def load_span_truth() -> list[SpanTruth]:
    raw = _spans_truth()
    doc_bytes = (_spans_dir() / "input" / "doc.md").read_bytes()
    assert hashlib.sha256(doc_bytes).hexdigest() == raw["doc_sha256"], "doc.md hash mismatch"
    doc = doc_bytes.decode("utf-8")
    spans: list[SpanTruth] = []
    for s in raw["spans"]:
        start_char, end_char = s["start_char"], s["end_char"]
        start_byte = len(doc[:start_char].encode("utf-8"))
        end_byte = len(doc[:end_char].encode("utf-8"))
        assert (start_byte, end_byte) == (s["start_byte"], s["end_byte"]), s["id"]
        span_type = _SRS_TO_TYPE.get(s["srs_type"], s["srs_type"])
        assert span_type in SPAN_TYPES, span_type
        spans.append(
            SpanTruth(
                type=span_type,
                start_char=start_char,
                end_char=end_char,
                start_byte=start_byte,
                end_byte=end_byte,
                text=doc[start_char:end_char],
            )
        )
    return spans


def load_not_spans() -> list[str]:
    return [n["text"] for n in _spans_truth()["negatives"]]


def load_lint_phrases() -> tuple[list[str], list[str]]:
    raw = _spans_truth()
    plain = [t["phrase"] for t in raw["plain_prose_tells"]]
    inside = [t["phrase"] for t in raw["tells_inside_protected_spans"]]
    return plain, inside
