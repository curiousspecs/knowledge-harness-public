"""Builders for the memory wiki tests: vault copies, a gate, a stub model, a gateway."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gw_rig import Scripted, make_rig
from helpers_gate import ATTENDED, GRANT, make_profile, start_gate

from knowledgeharness.clock import FixedClock
from knowledgeharness.fixtures import prepare_run
from knowledgeharness.gate import GateProfile, WriteGate
from knowledgeharness.paths import fixtures_root
from knowledgeharness.runtime.gateway import Completion, Gateway

FIXTURE = "wiki-01"
TODAY = "2026-11-20"


def fixture_vault(tmp_path: Path) -> Path:
    """A copy of wiki-01's inputs (the runner copies inputs only)."""
    run = prepare_run(fixtures_root(), FIXTURE, tmp_path / "fx-run")
    return run / "input"


def raw_only_vault(tmp_path: Path) -> Path:
    """An empty vault holding only the fixture's raw sources."""
    vault = tmp_path / "vault"
    shutil.copytree(fixture_vault(tmp_path) / "raw", vault / "raw")
    return vault


def tree_hashes(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def gate_for(vault: Path, tmp_path: Path, clock: FixedClock) -> WriteGate:
    profile: GateProfile = make_profile(tmp_path, vault=vault)
    gate, _cal, _ref = start_gate(tmp_path, clock, profile=profile)
    return gate


def writer_for(gate: WriteGate) -> Callable[[str, str], Any]:
    from knowledgeharness.memory import gate_writer

    return gate_writer(gate, approval=GRANT, caller=ATTENDED)


class FnBackend:
    """A stand-in model whose reply is computed from the prompt. Records every prompt."""

    def __init__(self, fn: Callable[[str], str]) -> None:
        self.fn = fn
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, max_output_tokens: int) -> Completion:
        self.prompts.append(prompt)
        return Completion(
            text=self.fn(prompt), tokens_in=10, tokens_out=10, version="fn-v1", finish_reason="stop"
        )


@dataclass
class WikiRig:
    vault: Path
    data_root: Path
    gate: WriteGate
    gateway: Gateway
    backend: FnBackend
    clock: FixedClock
    spend: Callable[[], list[dict[str, Any]]]


def make_wiki_rig(
    tmp_path: Path,
    clock: FixedClock,
    vault: Path,
    reply: Callable[[str], str],
    *,
    cap: int = 1_000_000,
) -> WikiRig:
    """A gate over `vault` and a gateway whose stub route is `reply`."""
    rig = make_rig(tmp_path / "gw", clock, cap=cap, stub_route=True)
    backend = FnBackend(reply)
    gateway = Gateway(
        rig.profile,
        quality=rig.quality,
        backends={"stub": backend},
        clock=clock,
        run_id=rig.run_id,
        cap_tokens=cap,
    )
    gate = gate_for(vault, tmp_path / "gate", clock)
    return WikiRig(vault, tmp_path / "wiki-data", gate, gateway, backend, clock, rig.spend_rows)


_FIELD = re.compile(r"^(source|page): (.+)$", re.M)


def prompt_fields(prompt: str) -> dict[str, str]:
    return {m.group(1): m.group(2).strip() for m in _FIELD.finditer(prompt)}


def extraction_reply(table: dict[tuple[str, int], list[dict[str, Any]]]) -> Callable[[str], str]:
    """A stub for `wiki.extract`: statements by (source id, page number); none otherwise."""

    def reply(prompt: str) -> str:
        f = prompt_fields(prompt)
        key = (f.get("source", ""), int(f.get("page", "0") or 0))
        return json.dumps({"statements": table.get(key, [])})

    return reply


__all__ = [
    "ATTENDED",
    "GRANT",
    "TODAY",
    "FnBackend",
    "Scripted",
    "WikiRig",
    "extraction_reply",
    "fixture_vault",
    "gate_for",
    "make_wiki_rig",
    "prompt_fields",
    "raw_only_vault",
    "tree_hashes",
    "writer_for",
]
