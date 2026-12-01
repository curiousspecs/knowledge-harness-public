"""docs/spec/records.md test vectors: every vector verifies as its expected file says,
and the clean vectors regenerate byte for byte (the format-drift check)."""

from __future__ import annotations

from pathlib import Path

from helpers import report

from knowledgeharness.scoring import Rate
from knowledgeharness.store.conformance import check_vectors, regenerate_diff

VECTORS = Path(__file__).resolve().parents[1] / "docs" / "spec" / "vectors"


def test_vectors_behave_as_specified() -> None:
    results = check_vectors(VECTORS)
    assert results, "no vectors found"
    bad = [r for r in results if not r.agrees]
    tampered = [r for r in results if r.expected_ok is False]
    caught = sum(1 for r in tampered if r.agrees)
    report("records spec vectors: tampered vectors caught", Rate(caught, len(tampered)))
    assert bad == []


def test_clean_vectors_regenerate_identically(tmp_path: Path) -> None:
    assert regenerate_diff(VECTORS, tmp_path) == []
