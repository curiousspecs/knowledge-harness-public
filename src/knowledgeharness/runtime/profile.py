"""The installation profile: which modules are on, which models, where the data root and vault are.

One TOML file per installation (decision D14: the data root defaults to one folder beside the
code). Unknown keys are refused so a typo cannot silently leave a default in force. The numbers
are decision D15's provisional defaults. No API route to a hosted model can be named (D7).
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any

ROUTES = ("local", "cli")


class ProfileError(ValueError):
    """The profile cannot be used."""


class _SystemLocal(tzinfo):
    """The machine's own zone, following its daylight-saving rules."""

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        if dt is None:
            return datetime.now().astimezone().utcoffset()
        return dt.replace(tzinfo=None).astimezone().utcoffset()

    def dst(self, dt: datetime | None) -> timedelta | None:
        return timedelta(0)

    def tzname(self, dt: datetime | None) -> str | None:
        return "local"

    def fromutc(self, dt: datetime) -> datetime:
        return dt.replace(tzinfo=UTC).astimezone().replace(tzinfo=self)


def parse_timezone(text: str) -> tzinfo:
    """`local`, `UTC`, `UTC+HH:MM` / `UTC-HH:MM`, or an IANA name (which needs the zone database;
    Windows has none unless the `tzdata` package is installed)."""
    if text == "local":
        return _SystemLocal()
    if text == "UTC":
        return UTC
    if text.startswith(("UTC+", "UTC-")):
        sign = 1 if text[3] == "+" else -1
        try:
            hh, mm = text[4:].split(":")
            return timezone(sign * timedelta(hours=int(hh), minutes=int(mm)))
        except ValueError as exc:
            raise ProfileError(f"timezone {text!r}: expected UTC+HH:MM") from exc
    try:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    except ImportError as exc:  # pragma: no cover
        raise ProfileError(f"timezone {text!r}: no zone database") from exc
    try:
        return ZoneInfo(text)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ProfileError(f"timezone {text!r} is not known on this machine") from exc


@dataclass(frozen=True)
class Numbers:
    """D15 defaults, provisional until the owner answers."""

    heartbeat_s: float = 60.0
    stale_s: float = 300.0
    cutoff_daily_s: float = 24 * 3600.0
    cutoff_clock_s: float = 2 * 3600.0
    max_writes_per_run: int = 20  # read by the Write Gate (increment 7)
    on_time_s: float = 120.0  # a due time handled within this is "ran", later is "caught-up"

    def __post_init__(self) -> None:
        for name in ("heartbeat_s", "stale_s", "cutoff_daily_s", "cutoff_clock_s", "on_time_s"):
            if getattr(self, name) <= 0:
                raise ProfileError(f"numbers.{name} must be positive")
        if self.max_writes_per_run < 0:
            raise ProfileError("numbers.max_writes_per_run must not be negative")
        if self.stale_s <= self.heartbeat_s:
            raise ProfileError("numbers.stale_s must be longer than numbers.heartbeat_s")


@dataclass(frozen=True)
class ModelSpec:
    name: str
    route: str  # "local" or "cli"
    size: float = 0.0  # parameters, in billions; orders the local models

    def __post_init__(self) -> None:
        if self.route not in ROUTES:
            raise ProfileError(
                f"model {self.name!r}: route {self.route!r} does not exist; there is no API "
                f"route to a hosted model (D7); routes are {ROUTES}"
            )
        if not self.name:
            raise ProfileError("a model needs a name")
        if self.route == "local" and self.size <= 0:
            raise ProfileError(f"model {self.name!r}: a local model needs a size above 0")


@dataclass(frozen=True)
class GatewaySettings:
    models: tuple[ModelSpec, ...] = ()
    cli_text_may_leave: bool = False  # D7: text goes to the logged-in CLI only if the owner says so
    stub: bool = False  # the gateway's own stub route, for tests and for tasks with no record yet

    def __post_init__(self) -> None:
        names = [m.name for m in self.models]
        for n in names:
            if names.count(n) > 1:
                raise ProfileError(f"model {n!r} is listed twice")
        if sum(1 for m in self.models if m.route == "cli") > 1:
            raise ProfileError("only one logged-in CLI route may be configured")


@dataclass(frozen=True)
class IngestSettings:
    """When the ingestion report is written (KH-65): every N days at a local time. The owner's
    cadence is weekly."""

    report_every_days: int = 7
    report_at: str = "08:00"

    def __post_init__(self) -> None:
        if self.report_every_days < 1:
            raise ProfileError("ingest.report_every_days must be at least 1")
        try:
            hh, mm = self.report_at.split(":")
            time(int(hh), int(mm))
        except ValueError as exc:
            raise ProfileError(f"ingest.report_at must be HH:MM, got {self.report_at!r}") from exc


@dataclass(frozen=True)
class ReferenceSettings:
    """The reference manager the command line connects to: a Zotero library (`groups/<id>` or
    `users/<id>`) and the NAMES of the environment variables that hold its keys. A key is never
    written in the profile (D32: the read key and the write key are different keys). With no
    write key set, the harness sends nothing to the library."""

    library: str | None = None
    read_key_env: str | None = None
    write_key_env: str | None = None

    def __post_init__(self) -> None:
        if self.library is not None and self.library.partition("/")[0] not in ("groups", "users"):
            raise ProfileError("reference.library must be groups/<id> or users/<id>")
        for name in (self.read_key_env, self.write_key_env):
            if name is not None and not name.strip():
                raise ProfileError("reference.*_key_env must name an environment variable")


@dataclass(frozen=True)
class InstallationProfile:
    data_root: Path
    vault: Path | None = None
    timezone: str = "local"
    modules: frozenset[str] = frozenset()
    adapters: Mapping[str, str] = field(default_factory=dict)
    gateway: GatewaySettings = field(default_factory=GatewaySettings)
    notice_channel: str | None = None
    numbers: Numbers = field(default_factory=Numbers)
    ingest: IngestSettings = field(default_factory=IngestSettings)
    reference: ReferenceSettings = field(default_factory=ReferenceSettings)

    @property
    def tzinfo(self) -> tzinfo:
        return parse_timezone(self.timezone)

    def local_date(self, now: datetime) -> date:
        """The calendar day of `now` in the profile's zone (D15: "same day")."""
        return now.astimezone(self.tzinfo).date()

    def path(self, *parts: str) -> Path:
        return self.data_root.joinpath(*parts)


_TOP = {
    "data_root",
    "vault",
    "timezone",
    "modules",
    "notice_channel",
    "adapters",
    "numbers",
    "gateway",
    "ingest",
    "reference",
}
_GATEWAY = {"cli_text_may_leave", "stub", "models"}
_MODEL = {"name", "route", "size"}
_NUMBERS = set(Numbers.__dataclass_fields__)
_INGEST = set(IngestSettings.__dataclass_fields__)
_REFERENCE = set(ReferenceSettings.__dataclass_fields__)


def _only(table: Mapping[str, Any], allowed: set[str], where: str) -> None:
    extra = sorted(set(table) - allowed)
    if extra:
        raise ProfileError(f"{where}: unknown key {extra[0]!r}")


def load_profile(path: Path) -> InstallationProfile:
    path = Path(path)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ProfileError(f"{path}: cannot read the profile: {exc}") from exc
    _only(raw, _TOP, str(path))
    if "data_root" not in raw:
        raise ProfileError(f"{path}: data_root is required")

    def resolve(value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else (path.parent / p).resolve()

    gw = raw.get("gateway", {})
    _only(gw, _GATEWAY, "gateway")
    models = []
    for m in gw.get("models", []):
        _only(m, _MODEL, "gateway.models")
        models.append(
            ModelSpec(
                name=m.get("name", ""), route=m.get("route", ""), size=float(m.get("size", 0.0))
            )
        )
    nums = raw.get("numbers", {})
    _only(nums, _NUMBERS, "numbers")
    ingest = raw.get("ingest", {})
    _only(ingest, _INGEST, "ingest")
    reference = raw.get("reference", {})
    _only(reference, _REFERENCE, "reference")
    return InstallationProfile(
        data_root=resolve(raw["data_root"]),
        vault=resolve(raw["vault"]) if "vault" in raw else None,
        timezone=raw.get("timezone", "local"),
        modules=frozenset(raw.get("modules", [])),
        adapters=dict(raw.get("adapters", {})),
        gateway=GatewaySettings(
            models=tuple(models),
            cli_text_may_leave=bool(gw.get("cli_text_may_leave", False)),
            stub=bool(gw.get("stub", False)),
        ),
        notice_channel=raw.get("notice_channel"),
        numbers=Numbers(**nums),
        ingest=IngestSettings(**ingest),
        reference=ReferenceSettings(**reference),
    )
