"""`kh ingest transcribe`: transcribe the queued recordings (docs/spec/transcription.md).

The gateway is built from the installation profile with the shipped local model added as a
local route; the task runs on it only if the quality record says so (KH-43). `--record-quality`
measures the model on a folder of `<name>.<audio>` + `<name>.txt` pairs and writes the record.
"""

from __future__ import annotations

import argparse
import dataclasses
import sys
from pathlib import Path
from typing import Any

from knowledgeharness.clock import SystemClock
from knowledgeharness.ids import new_id
from knowledgeharness.ingest import connect, queue, transcript_handback
from knowledgeharness.ingest.pdfdoc import AUDIO_EXTENSIONS, VIDEO_EXTENSIONS
from knowledgeharness.ingest.pipeline import NOT_SENT
from knowledgeharness.ingest.transcribe import model as tmodel
from knowledgeharness.ingest.transcribe.calibrate import measure, record_quality
from knowledgeharness.ingest.transcribe.media import find_ffmpeg
from knowledgeharness.ingest.transcribe.run import TranscribeSettings, transcribe_queue
from knowledgeharness.runtime.gateway import Backend, Gateway
from knowledgeharness.runtime.profile import GatewaySettings, InstallationProfile, ModelSpec
from knowledgeharness.runtime.quality import QualityRecords
from knowledgeharness.runtime.runs import RunLog


def add_transcribe_parser(sub: Any) -> None:
    t = sub.add_parser(
        "transcribe", help="transcribe the queued recordings into time-coded sidecars"
    )
    t.add_argument(
        "--extracts",
        type=Path,
        default=None,
        help="working folder for sidecars (default: <data root>/extracts)",
    )
    t.add_argument(
        "--sources",
        type=Path,
        default=None,
        help="the sources tree: finished transcripts are handed back to ingestion and shelved "
        "there (without it, nothing is handed back)",
    )
    t.add_argument("--language", default=None, help="language code, e.g. en; default: detected")
    t.add_argument(
        "--fetch-model",
        action="store_true",
        help="download the pinned model first (huggingface.co)",
    )
    t.add_argument(
        "--model-cache",
        type=Path,
        default=None,
        help="model cache folder (default: KH_MODEL_CACHE or .cache/models)",
    )
    t.add_argument(
        "--record-quality",
        type=Path,
        default=None,
        metavar="FOLDER",
        help="measure the model on FOLDER's recording + .txt pairs and write its quality record",
    )
    t.add_argument("--cap-tokens", type=int, default=2_000_000, help="spend cap for the run")


def _gateway(
    profile: InstallationProfile, backend: Backend | None, cap: int, clock: Any
) -> Gateway:
    info = tmodel.DEFAULT_MODEL
    spec = ModelSpec(name=info.name, route="local", size=info.size_billions)
    models = (*(m for m in profile.gateway.models if m.name != spec.name), spec)
    profile = dataclasses.replace(
        profile,
        gateway=GatewaySettings(
            models=models, cli_text_may_leave=profile.gateway.cli_text_may_leave, stub=False
        ),
    )
    run_id = RunLog(profile, clock).start(trigger="manual", command=("kh", "ingest", "transcribe"))
    backends: dict[str, Backend] = {info.name: backend} if backend else {}
    return Gateway(
        profile,
        quality=QualityRecords(profile, clock),
        backends=backends,
        clock=clock,
        run_id=run_id,
        cap_tokens=cap,
    )


def run_transcribe(args: argparse.Namespace, profile: InstallationProfile) -> int:
    clock = SystemClock()
    info = tmodel.DEFAULT_MODEL
    where = tmodel.model_dir(info, args.model_cache)
    if args.fetch_model:
        try:
            tmodel.fetch_model(where, info)
        except (OSError, ValueError) as exc:
            print(
                f"not checked: the model could not be downloaded from huggingface.co ({exc})",
                file=sys.stderr,
            )
            return 2
    problem = tmodel.runtime_problem() or tmodel.model_problem(where, info)
    backend = None
    if problem is None:
        backend = tmodel.WhisperBackend(where, info)
    else:
        print(f"model unavailable: {problem}", file=sys.stderr)
    gateway = _gateway(profile, backend, args.cap_tokens, clock)
    if args.record_quality:
        if backend is None:
            return 2
        cases = []
        for audio in sorted(args.record_quality.iterdir()):
            ref = audio.with_suffix(".txt")
            if audio.suffix.lower() in AUDIO_EXTENSIONS | VIDEO_EXTENSIONS and ref.is_file():
                cases.append((audio, ref.read_text(encoding="utf-8")))
        if not cases:
            print(f"no recording with a .txt reference in {args.record_quality}", file=sys.stderr)
            return 2
        results = measure(gateway, info.name, cases)
        caught, of = record_quality(QualityRecords(profile, clock), results, info=info)
        for r in results:
            shown = (
                f"{r.errors.hits}/{r.errors.reference_words} words"
                if r.errors
                else f"not transcribed: {r.cause}"
            )
            print(f"{r.file}: {shown}")
        print(
            f"quality record written: {caught}/{of} words for task {tmodel.TASK!r} on {info.name}"
        )
        return 0
    if find_ffmpeg() is None:
        print(
            "note: ffmpeg was not found; only 16 kHz mono 16-bit WAV files can be read",
            file=sys.stderr,
        )
    extracts = args.extracts or profile.data_root / "extracts"
    outcomes = transcribe_queue(
        profile.data_root, extracts, gateway=gateway, clock=clock,
        settings=TranscribeSettings(language=args.language),
    )  # fmt: skip
    if not outcomes:
        print("nothing queued for transcription")
    code = 0
    for o in outcomes:
        tail = (
            f"({len(o.segments)} segments, {o.words} words, {o.seconds:.1f} s)"
            if o.complete
            else f": {o.cause}"
        )
        print(f"{o.path.name}: {o.status} {tail}")
        code = 1 if o.status != "transcribed" else code
    if args.sources is not None:
        code = max(code, run_hand_back(args.sources, profile, extracts))
    return code


def run_hand_back(sources: Path, profile: InstallationProfile, extracts: Path) -> int:
    """Hand every finished recording back to ingestion, through the gate and the reference-manager
    connection built from the profile (the same builder as `kh ingest ocr`). With no write key
    each write is planned and recorded as not sent, and the entry stays queued. Nothing to hand
    back builds nothing."""
    if not any(
        transcript_handback.ready_for_handback(e)
        for e in queue.read_queue(profile.data_root, queue.TRANSCRIPTION)
    ):
        return 0
    clock = SystemClock()
    try:
        with connect.open_ingest(
            profile, sources_tree=sources, clock=clock, run_id=new_id("run", clock)
        ) as conn:
            print(f"hand-back: {conn.mode}")
            done = transcript_handback.hand_back_transcripts(conn.env, extracts)
    except connect.ConnectRefused as exc:
        print(f"hand-back: not checked: {exc}; the files wait in the queue", file=sys.stderr)
        return 2
    for item in done:
        why = f" ({item.reasons[0]})" if item.reasons else ""
        key = f" record {item.record_key}" if item.record_key else ""
        sent = "" if item.disposition == NOT_SENT else " [handed back]"
        print(f"{item.name}: {item.disposition}{key}{why}{sent}")
    return 0
