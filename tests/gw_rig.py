"""A gateway rig for the tests: two stub local models of different sizes and a stub CLI."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from helpers import make_profile

from knowledgeharness.clock import FixedClock
from knowledgeharness.runtime.gateway import Completion, Gateway
from knowledgeharness.runtime.profile import GatewaySettings, InstallationProfile, ModelSpec
from knowledgeharness.runtime.quality import QualityRecords
from knowledgeharness.runtime.runs import RunLog
from knowledgeharness.runtime.stores import read_data


@dataclass
class Scripted:
    """A stand-in model. Records every prompt it is given."""

    name: str
    reply: str = "ok"
    tokens_in: int = 10
    tokens_out: int = 10
    cost: float | None = None
    finish: str = "stop"
    prompts: list[str] = field(default_factory=list)

    def complete(self, prompt: str, *, max_output_tokens: int) -> Completion:
        self.prompts.append(prompt)
        return Completion(
            text=self.reply,
            tokens_in=self.tokens_in,
            tokens_out=self.tokens_out,
            cost=self.cost,
            version=f"{self.name}-v1",
            finish_reason=self.finish,
        )


@dataclass
class Rig:
    profile: InstallationProfile
    clock: FixedClock
    quality: QualityRecords
    small: Scripted
    large: Scripted
    cli: Scripted
    stub: Scripted
    gateway: Gateway
    run_id: str

    def ledger(self) -> list[dict[str, Any]]:
        return read_data(self.profile.path("spend.jsonl"))

    def spend_rows(self) -> list[dict[str, Any]]:
        return [r for r in self.ledger() if r["kind"] == "spend"]


def make_rig(
    tmp_path: Path,
    clock: FixedClock,
    *,
    cap: int = 100_000,
    cli_may_leave: bool = False,
    stub_route: bool = False,
) -> Rig:
    profile = make_profile(
        tmp_path,
        gateway=GatewaySettings(
            models=(
                ModelSpec(name="large", route="local", size=14.0),  # listed out of order
                ModelSpec(name="small", route="local", size=3.0),
                ModelSpec(name="cli", route="cli"),
            ),
            cli_text_may_leave=cli_may_leave,
            stub=stub_route,
        ),
    )
    small, large, cli, stub = (
        Scripted("small"),
        Scripted("large"),
        Scripted("cli"),
        Scripted("stub"),
    )
    quality = QualityRecords(profile, clock)
    run_id = RunLog(profile, clock).start(trigger="manual", command=("test",))
    gateway = Gateway(
        profile,
        quality=quality,
        backends={"small": small, "large": large, "cli": cli, "stub": stub},
        clock=clock,
        run_id=run_id,
        cap_tokens=cap,
    )
    return Rig(profile, clock, quality, small, large, cli, stub, gateway, run_id)
