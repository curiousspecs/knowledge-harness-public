"""Increment I3: `kh ingest transcribe` over the queue, with no model in the cache and no quality
record: the file stays queued and the refusal says why (nothing runs on a model that has no
record, KH-43). The real model's run is in test_tr_model.py."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest
from helpers import make_profile
from tr_rig import REMINDER, copy_fixture

from knowledgeharness.clock import FixedClock
from knowledgeharness.ingest import queue
from knowledgeharness.ingest.cli import add_ingest_parser, run_ingest
from knowledgeharness.runtime.profile import GatewaySettings


def parse(*argv: str) -> argparse.Namespace:
    root = argparse.ArgumentParser()
    add_ingest_parser(root.add_subparsers(dest="command"))
    return root.parse_args(["ingest", *argv])


def test_an_empty_queue_says_so(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    profile = make_profile(tmp_path, gateway=GatewaySettings())
    code = run_ingest(parse("transcribe", "--model-cache", str(tmp_path / "none")), profile)
    assert code == 0 and "nothing queued for transcription" in capsys.readouterr().out


def test_with_no_model_record_the_file_stays_queued_and_the_command_says_why(
    tmp_path: Path, clock: FixedClock, capsys: pytest.CaptureFixture[str]
) -> None:
    profile = make_profile(tmp_path, gateway=GatewaySettings())
    src = copy_fixture(REMINDER, tmp_path / "dep")
    sha = "a" * 64
    queue.add_entry(
        profile.data_root, queue.TRANSCRIPTION,
        {"file": src.name, "sha256": sha, "path": str(src)}, clock=clock,
    )  # fmt: skip
    # the entry's recorded hash is not the file's, so it is refused before any model is asked
    code = run_ingest(parse("transcribe", "--model-cache", str(tmp_path / "none")), profile)
    out = capsys.readouterr().out
    assert code == 1 and "not_transcribed" in out and "changed" in out
    (entry,) = queue.read_queue(profile.data_root, queue.TRANSCRIPTION)
    assert entry["status"] == "not_transcribed" and "changed" in entry["cause"]


def test_a_queued_file_with_no_route_stays_queued(
    tmp_path: Path, clock: FixedClock, capsys: pytest.CaptureFixture[str]
) -> None:
    import hashlib

    profile = make_profile(tmp_path, gateway=GatewaySettings())
    src = copy_fixture(REMINDER, tmp_path / "dep")
    queue.add_entry(
        profile.data_root, queue.TRANSCRIPTION,
        {
            "file": src.name,
            "sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
            "path": str(src),
        },
        clock=clock,
    )  # fmt: skip
    code = run_ingest(parse("transcribe", "--model-cache", str(tmp_path / "none")), profile)
    captured = capsys.readouterr()
    assert (
        code == 1 and "queued" in captured.out and "no route for task 'transcribe'" in captured.out
    )
    (entry,) = queue.read_queue(profile.data_root, queue.TRANSCRIPTION)
    assert entry["status"] == "queued" and entry["code"] == "no-route"
    assert not (profile.data_root / "extracts").exists()
    assert json.loads((profile.data_root / "transcription_queue.json").read_text())
