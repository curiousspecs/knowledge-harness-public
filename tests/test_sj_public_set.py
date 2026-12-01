"""The public claim-support set for the calibration run, and the command's refusals. No network
and no model: a tiny file in the set's own layout."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from helpers import make_profile

from knowledgeharness.claims.calibrate_cmd import run_calibrate
from knowledgeharness.claims.public_sets import load_wice


def _write(path: Path, n: int = 60) -> Path:
    labels = ["supported"] * (n // 2) + ["partially_supported"] * (n // 4)
    labels += ["not_supported"] * (n - len(labels))
    rows = [
        {"label": lab, "claim": f"claim {i}", "evidence": [f"e{i} a.", "e b."], "meta": {}}
        for i, lab in enumerate(labels)
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return path


def test_labels_map_to_the_three_way_scheme_with_a_reason(tmp_path: Path):
    pairs = load_wice(_write(tmp_path / "w.jsonl"), 0)
    by = {p.claim: p for p in pairs}
    assert by["claim 0"].label == "SUPPORTS" and by["claim 0"].reason is None
    over = next(p for p in pairs if p.reason == "OVERSTATES")
    assert over.label == "DOES NOT"
    assert any(p.reason == "NOT IN PASSAGE" and p.label == "DOES NOT" for p in pairs)
    assert pairs[0].passage == "e0 a.\ne b."


def test_the_draw_is_fixed_stratified_and_the_size_asked_for(tmp_path: Path):
    f = _write(tmp_path / "w.jsonl", 200)
    a, b = load_wice(f, 40), load_wice(f, 40)
    assert [p.pair_id for p in a] == [p.pair_id for p in b]
    assert abs(len(a) - 40) <= 2
    assert {p.pair_id for p in a} != {p.pair_id for p in load_wice(f, 40, seed="other")}
    share = sum(p.label == "SUPPORTS" for p in a) / len(a)
    assert 0.4 <= share <= 0.6
    assert len(load_wice(f, 0)) == 200


def test_the_command_refuses_without_the_model_files(tmp_path: Path, capsys):
    args = argparse.Namespace(
        model_dir=tmp_path / "none",
        data_dir=tmp_path / "d",
        fetch=False,
        n=40,
        cap_tokens=1000,
        json=None,
    )
    assert run_calibrate(args, make_profile(tmp_path)) == 1
    assert "refused" in capsys.readouterr().err
