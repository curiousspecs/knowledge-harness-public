"""Quality records (KH-43): per task type and per model, how many cases the model got right.

A record is `kind: quality` in `quality.jsonl`: `task_type`, `model`, `caught`, `of`, `threshold`
(the adequacy bar for that task type, a fraction), `version`, and optionally `details` (for a
model: its name, revision, licence and file hash). The latest record for a task type and model
governs; an older one is not deleted. Increment 11 writes them from runs on the owner's
models; until then a task type has none and the gateway does not run it locally.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from knowledgeharness.clock import Clock
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.stores import append_record, read_data, stamp


class QualityRecords:
    def __init__(self, profile: InstallationProfile, clock: Clock) -> None:
        self._clock = clock
        self.path = profile.path("quality.jsonl")

    def record(
        self,
        task_type: str,
        model: str,
        *,
        caught: int,
        of: int,
        threshold: float,
        version: str | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        if not 0 <= caught <= of or not 0 < threshold <= 1:
            raise ValueError(f"bad quality record {caught}/{of} against {threshold}")
        append_record(
            self.path,
            stamp(
                "GW",
                {
                    "kind": "quality",
                    "task_type": task_type,
                    "model": model,
                    "version": version,
                    "details": dict(details) if details is not None else None,
                    "caught": caught,
                    "of": of,
                    "threshold": threshold,
                    "measured": self._clock.now().isoformat(),
                    "run_id": None,
                },
            ),
            clock=self._clock,
        )

    def latest(self, task_type: str, model: str) -> dict[str, Any] | None:
        found: dict[str, Any] | None = None
        for rec in read_data(self.path, "quality"):
            if rec["task_type"] == task_type and rec["model"] == model:
                found = rec
        return found
