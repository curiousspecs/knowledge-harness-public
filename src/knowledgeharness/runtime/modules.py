"""The module registry (KH-61): optional modules are on or off per installation.

A module is declared as data: its commands, scheduled jobs, credential scopes and adapter
factories. The installation profile names the modules that are on. A module that is off is
never touched: none of its commands, jobs or scopes is exposed and none of its adapter
factories is called, so no adapter loads and no credential is asked for. Switching one on is a
line in the profile, not a code change.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.schedule import JobDef

Handler = Callable[[Sequence[str]], int]


class UnknownModule(ValueError):
    """The profile switches on a module the catalogue does not list."""


class ModuleNotBuilt(RuntimeError):
    """The module is listed but this version does not contain it."""


@dataclass(frozen=True)
class ModuleSpec:
    name: str
    summary: str
    commands: Mapping[str, Handler] = field(default_factory=dict)
    jobs: tuple[JobDef, ...] = ()
    scopes: tuple[str, ...] = ()  # credential scopes the module would ask for
    adapters: Mapping[str, Callable[[], object]] = field(default_factory=dict)
    built: bool = True


# Listed so a profile can name them and be refused plainly; built in group D
# (docs/25-build-order.md).
BUILTIN_CATALOGUE: Mapping[str, ModuleSpec] = {
    "mail": ModuleSpec(
        name="mail",
        summary="mail triage: reading mail, obligations, labels and archive",
        built=False,
    ),
    "chat-notifications": ModuleSpec(
        name="chat-notifications",
        summary="a message to the user's own chat for stand-downs",
        built=False,
    ),
}


@dataclass(frozen=True)
class LoadedModules:
    enabled: tuple[str, ...]
    commands: dict[str, Handler]  # "<module> <command>" -> handler
    jobs: tuple[JobDef, ...]
    scopes: tuple[str, ...]
    adapters: dict[str, Any]  # "<module>.<role>" -> the constructed adapter


def _enabled(profile: InstallationProfile, catalogue: Mapping[str, ModuleSpec]) -> tuple[str, ...]:
    """The modules the profile switches on."""
    return tuple(sorted(profile.modules))


def load_modules(
    profile: InstallationProfile, catalogue: Mapping[str, ModuleSpec] = BUILTIN_CATALOGUE
) -> LoadedModules:
    enabled = _enabled(profile, catalogue)
    commands: dict[str, Handler] = {}
    jobs: list[JobDef] = []
    scopes: list[str] = []
    adapters: dict[str, Any] = {}
    for name in enabled:
        if name not in catalogue:
            raise UnknownModule(f"module {name!r} is not in the catalogue ({sorted(catalogue)})")
        spec = catalogue[name]
        if not spec.built:
            raise ModuleNotBuilt(f"module {name!r} is not built in this version")
        for job in spec.jobs:
            if not job.id.startswith(f"{name}."):
                raise ValueError(f"module {name!r}: job id {job.id!r} must start with '{name}.'")
        commands.update({f"{name} {cmd}": h for cmd, h in spec.commands.items()})
        jobs.extend(spec.jobs)
        scopes.extend(spec.scopes)
        adapters.update({f"{name}.{role}": factory() for role, factory in spec.adapters.items()})
    return LoadedModules(enabled, commands, tuple(jobs), tuple(scopes), adapters)
