"""What every record-writing function here needs: the installation, the clock and the run.

Every record names a run (data model section 1), so a command that writes starts a manual run
first and finishes it when done.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from knowledgeharness.clock import Clock
from knowledgeharness.records import JsonValue
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.runs import RunLog
from knowledgeharness.runtime.stores import append_record, read_data, stamp


@dataclass(frozen=True)
class PfContext:
    profile: InstallationProfile
    clock: Clock
    run_id: str

    @classmethod
    def start(cls, profile: InstallationProfile, clock: Clock, command: str) -> PfContext:
        run_id = RunLog(profile, clock).start(trigger="manual", command=(command,))
        return cls(profile, clock, run_id)

    def finish(self, state: str = "DONE", reason: str | None = None) -> None:
        RunLog(self.profile, self.clock).finish(self.run_id, state, reason)

    def today(self) -> date:
        return self.profile.local_date(self.clock.now())

    def append(self, store: str, component: str, data: Mapping[str, Any]) -> None:
        """One record in `<data root>/<store>`, carrying the run and the component."""
        payload: dict[str, JsonValue] = {**data, "run_id": self.run_id}
        append_record(self.profile.path(store), stamp(component, payload), clock=self.clock)

    def rows(self, store: str, kind: str) -> list[dict[str, Any]]:
        return read_data(self.profile.path(store), kind)
