"""`kh claims calibrate`: the real-model calibration run, a command of its own and never part of
the default test run. It needs the optional `judge` dependency group (`uv sync --group judge`)."""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import time

from knowledgeharness.claims.calibrate import (
    CalibrationStore,
    Pair,
    RawJudgement,
    calibrate,
    describe,
)
from knowledgeharness.claims.judge import TASK, SupportJudge
from knowledgeharness.claims.public_sets import (
    WICE_LICENCE,
    WICE_REPO,
    WICE_REVISION,
    fetch_model,
    fetch_wice,
    file_digest,
    load_wice,
)
from knowledgeharness.clock import SystemClock
from knowledgeharness.runtime.gateway import Gateway
from knowledgeharness.runtime.nli_backend import DEFAULT_MODEL, NliBackend
from knowledgeharness.runtime.profile import GatewaySettings, InstallationProfile, ModelSpec
from knowledgeharness.runtime.quality import QualityRecords
from knowledgeharness.runtime.runs import RunLog

SHADOW_BAR = 0.5  # the quality record's bar for running the judge in shadow: better than a coin


def run_calibrate(args: argparse.Namespace, profile: InstallationProfile) -> int:
    clock = SystemClock()
    info = DEFAULT_MODEL
    if args.fetch:
        fetch_model(args.model_dir, info)
        fetch_wice(args.data_dir)
    data_file = args.data_dir / "wice_test.jsonl"
    try:
        backend = NliBackend(args.model_dir, info)
    except (ImportError, OSError, ValueError) as exc:
        print(
            f"refused: the judge model cannot be loaded ({exc}); `uv sync --group judge`",
            file=sys.stderr,
        )
        return 1
    if not data_file.exists():
        print(f"refused: {data_file} is missing; use --fetch", file=sys.stderr)
        return 1
    spec = ModelSpec(name=info.name, route="local", size=info.parameters_m / 1000)
    models = (*(m for m in profile.gateway.models if m.name != spec.name), spec)
    profile = dataclasses.replace(
        profile, gateway=GatewaySettings(models=models, cli_text_may_leave=False, stub=False)
    )
    quality = QualityRecords(profile, clock)
    run_id = RunLog(profile, clock).start(trigger="manual", command=("kh", "claims", "calibrate"))
    gateway = Gateway(
        profile,
        quality=quality,
        backends={info.name: backend},
        clock=clock,
        run_id=run_id,
        cap_tokens=args.cap_tokens,
    )
    config = backend.config
    judge = SupportJudge(gateway, config=config, calibration=None)
    pairs = load_wice(data_file, args.n)

    def scorer(p: Pair) -> RawJudgement:
        return judge.raw(p.claim, p.passage, model=info.name)

    started = time.monotonic()
    run = calibrate(
        pairs,
        scorer,
        config=config,
        set_id=f"{WICE_REPO}@{WICE_REVISION[:12]} test, {len(pairs)} pairs drawn",
        set_date=clock.now().date().isoformat(),
        set_licence=WICE_LICENCE,
        clock=clock,
        extra={
            "set_file_sha256": file_digest(data_file),
            "set_field": "Wikipedia claims against cited web pages: not the owner's field",
            "label_mapping": "supported=SUPPORTS; partially_supported=DOES NOT/OVERSTATES (nearest "
            "reason, an approximation); not_supported=DOES NOT/NOT IN PASSAGE",
            "model": info.details(),
            "elapsed_s": None,
        },
    )
    elapsed = time.monotonic() - started
    run.data["elapsed_s"] = round(elapsed, 1)
    run.data["calls"] = gateway.calls_made
    run.data["cpu_count"] = __import__("os").cpu_count()
    CalibrationStore(profile, clock).append(run)
    held = run.data["heldout_n"]
    correct = run.data["sensitivity"]["caught"] + (
        run.data["false_alarm"]["of"] - run.data["false_alarm"]["caught"]
    )
    quality.record(
        TASK,
        info.name,
        caught=correct,
        of=held,
        threshold=SHADOW_BAR,
        version=info.revision,
        details={**info.details(), "calibration_id": run.calibration_id, "shadow_only": True},
    )
    RunLog(profile, clock).finish(run_id, "DONE")
    for line in describe(run):
        print(line)
    print(
        f"elapsed {elapsed:.0f} s for {gateway.calls_made} judge calls "
        f"on {run.data['cpu_count']} CPU(s)"
    )
    if args.json is not None:
        args.json.write_text(
            json.dumps(run.as_record(), indent=2, sort_keys=True), encoding="utf-8"
        )
    return 0
