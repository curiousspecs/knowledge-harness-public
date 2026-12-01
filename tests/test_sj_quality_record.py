"""The gateway's quality record names the judge model: name, revision, licence, file hash."""

from __future__ import annotations

from pathlib import Path

from gw_rig import make_rig

from knowledgeharness.clock import FixedClock


def test_a_quality_record_keeps_the_model_details(tmp_path: Path, clock: FixedClock):
    rig = make_rig(tmp_path, clock)
    details = {
        "name": "cross-encoder/nli-deberta-v3-base",
        "revision": "abc123",
        "licence": "apache-2.0",
        "file": "onnx/model.onnx",
        "file_sha256": "f" * 64,
    }
    rig.quality.record("support_judge", "small", caught=70, of=100, threshold=0.5, details=details)
    rec = rig.quality.latest("support_judge", "small")
    assert rec is not None and rec["details"] == details
    assert rec["caught"] == 70 and rec["of"] == 100


def test_a_record_without_details_still_reads(tmp_path: Path, clock: FixedClock):
    rig = make_rig(tmp_path, clock)
    rig.quality.record("extract", "small", caught=9, of=10, threshold=0.8)
    rec = rig.quality.latest("extract", "small")
    assert rec is not None and rec.get("details") is None
