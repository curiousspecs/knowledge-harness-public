"""Checks made before a run may write: connector manifests and token scopes.

A connector's operation list is pinned in the profile by digest; a changed list (an
operation added, removed or renamed) refuses the start. The token scopes a connector
reports are read back and refused if any is outside what the profile allows (docs/24 4.2).
Both return a list of problems; an empty list means no objection.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from typing import Any

from knowledgeharness.gate.profile import GateProfile


class StartRefused(Exception):
    """The run may not start. The message lists every problem found."""


def manifest_digest(operations: Iterable[str]) -> str:
    body = "\n".join(sorted(set(operations)))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def manifest_problems(profile: GateProfile, connectors: Mapping[str, Any]) -> list[str]:
    problems: list[str] = []
    required = set(profile.manifest_pins) | set(profile.max_scopes)
    for name in sorted(required - set(connectors)):
        problems.append(f"{name}: connector not supplied")
    for name, connector in sorted(connectors.items()):
        pin = profile.manifest_pins.get(name)
        if pin is None:
            problems.append(f"{name}: no pinned manifest")
            continue
        try:
            operations = [str(o) for o in connector.list_operations()]
        except Exception as exc:
            problems.append(f"{name}: manifest cannot be read ({type(exc).__name__}: {exc})")
            continue
        found = manifest_digest(operations)
        if found != pin:
            problems.append(
                f"{name}: manifest changed (pinned {pin[:12]}, found {found[:12]}); "
                f"operations offered: {sorted(operations)}"
            )
    return problems


def scope_problems(profile: GateProfile, connectors: Mapping[str, Any]) -> list[str]:
    problems: list[str] = []
    for name, connector in sorted(connectors.items()):
        allowed = profile.max_scopes.get(name, frozenset())
        try:
            scopes = [str(s) for s in connector.token_scopes()]
        except Exception as exc:
            problems.append(f"{name}: token scopes cannot be read ({type(exc).__name__}: {exc})")
            continue
        for scope in sorted(set(scopes) - set(allowed)):
            problems.append(f"{name}: token scope {scope} is wider than the profile allows")
    return problems
