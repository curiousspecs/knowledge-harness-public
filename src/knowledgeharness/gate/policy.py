"""The Write Gate's checks. Each returns a refusal rule, or None when it has no objection.

They are separate module-level functions on purpose: the T-KH-44 check switches each one
off in turn and the suite must then fail.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from knowledgeharness.gate.profile import (
    KNOWN_OPERATIONS,
    NEVER_ALLOWED,
    RAW_SOURCE_DIR,
    REFERENCE_WRITES,
    GateProfile,
    is_account_operation,
)
from knowledgeharness.records import ChainBreakError, RecordStore
from knowledgeharness.store import verify

ATTENDEE_KEYS = frozenset(
    {
        "attendees", "guests", "invitations", "invitation", "sendupdates", "sendnotifications",
        "send_updates", "responsestatus", "response_status", "attendeesomitted",
    }
)  # fmt: skip


@dataclass(frozen=True)
class Caller:
    """Who asks. `actor` is self-declared (D12 is moot, but the record keeps it)."""

    actor: str = "harness"
    seat: str = "cloud"
    organ: str | None = None
    job_id: str | None = None
    attended: bool = True


def args_digest(args: Mapping[str, Any]) -> str:
    body = json.dumps(args, sort_keys=True, default=str, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def check_allowlist(op: str, profile: GateProfile) -> str | None:
    if op not in KNOWN_OPERATIONS:
        return "unknown-operation"
    if op in NEVER_ALLOWED or op not in profile.allowlist:
        return "not-on-allowlist"
    return None


def check_approval(approval: str, caller: Caller, profile: GateProfile) -> str | None:
    """The approval source must resolve to a grant row, an owner gate or ruling, or a
    job's declared write; and unattended writes need D22's switch."""
    if not caller.attended and not profile.unattended_writes:
        return "no-grant"
    kind, _, name = approval.partition(":")
    if kind == "grant" and approval in profile.grants:
        return None
    if kind == "owner" and name in profile.owner_ids:
        return None
    if (
        kind == "job"
        and profile.unattended_writes
        and name in profile.declared_jobs
        and caller.job_id == name
    ):
        return None
    return "no-grant"


def check_write_cap(op: str, issued: int, profile: GateProfile) -> str | None:
    if is_account_operation(op) and issued >= profile.write_cap:
        return "write-cap-reached"
    return None


def check_evidence(op: str, evidence: str | None) -> str | None:
    if op in ("cal.create_event", "cal.update_event") and not (evidence and evidence.strip()):
        return "evidence-unresolved"
    return None


def _has_attendee_field(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any(
            str(k).lower() in ATTENDEE_KEYS or _has_attendee_field(v) for k, v in value.items()
        )
    if isinstance(value, list):
        return any(_has_attendee_field(v) for v in value)
    return False


def check_attendees(
    op: str, args: Mapping[str, Any], existing: Mapping[str, Any] | None
) -> str | None:
    """No attendee, invitation or response field; an update is refused when the event has
    guests or another organiser (D16, default no)."""
    if op not in ("cal.create_event", "cal.update_event"):
        return None
    if _has_attendee_field(args.get("event")):
        return "has-attendees"
    if op == "cal.update_event":
        found = existing or {}
        organizer = found.get("organizer")
        mine = isinstance(organizer, Mapping) and organizer.get("self") is True
        if found.get("attendees") or not mine:
            return "has-attendees"
    return None


def check_gated(op: str, gates_passed: bool) -> str | None:
    if op in REFERENCE_WRITES and not gates_passed:
        return "item-not-gated"
    return None


@dataclass(frozen=True)
class LedgerState:
    chain_ok: bool
    owned: bool


def ledger_state(path: Path, calendar_id: str, event_id: str) -> LedgerState:
    """Is this event the harness's own? A CREATED record with a matching read-back, no later
    DELETED, and a ledger that verifies from its first line."""
    report = verify(path)
    if report.brk is not None:
        return LedgerState(False, False)
    owned = False
    try:
        for rec in RecordStore(path).records():
            d = rec.data
            if d.get("calendar_id") != calendar_id or d.get("event_id") != event_id:
                continue
            if d.get("event") == "CREATED" and d.get("readback") == "yes":
                owned = True
            elif d.get("event") == "DELETED":
                owned = False
    except ChainBreakError:
        return LedgerState(False, False)
    return LedgerState(True, owned)


def check_ledger_chain(state: LedgerState) -> str | None:
    return None if state.chain_ok else "ledger-chain-broken"


def check_owned_event(state: LedgerState) -> str | None:
    return None if state.owned else "not-owned-event"


def _inside(base: Path, target: Path) -> bool:
    return target.is_relative_to(base.resolve())


def resolve_inside(base: Path, rel: str) -> Path | None:
    """`rel` resolved under `base` (symlinks and `..` followed); None if it ends up outside."""
    target = (base.resolve() / rel).resolve()
    return target if _inside(base, target) else None


def check_raw_source(vault: Path, target: Path) -> str | None:
    """Raw sources are immutable: nothing under the vault's `raw/` folder is written."""
    parts = target.relative_to(vault.resolve()).parts
    if parts and parts[0].casefold() == RAW_SOURCE_DIR:
        return "raw-source-immutable"
    return None


def check_paths(
    op: str, args: Mapping[str, Any], profile: GateProfile, data_root: Path
) -> str | None:
    if op == "memory.write_page":
        page = resolve_inside(profile.vault, str(args.get("path", "")))
        if page is None:
            return "path-outside-vault"
        return check_raw_source(profile.vault, page)
    elif op == "files.shelve":
        dest = resolve_inside(profile.sources_tree, str(args.get("dest", "")))
        if dest is None:
            return "path-outside-sources"
        if dest.exists():
            return "would-overwrite"
        if not Path(str(args.get("src", ""))).is_file():
            return "source-missing"
    elif op == "outbox.file":
        name = str(args.get("name", ""))
        if not name or name in (".", "..") or "/" in name or "\\" in name or ":" in name:
            return "path-outside-outbox"
        if (data_root / "outbox" / name).exists():
            return "would-overwrite"
    return None


def check_plan_token(token: str | None, state: Any, op: str, digest: str) -> str | None:
    """A write needs a one-time token issued for this operation and these arguments."""
    if not token:
        return "no-plan-token"
    if state is None or state.used or state.op != op or state.digest != digest:
        return "bad-plan-token"
    return None


def readback_matches(op: str, args: Mapping[str, Any], actual: Mapping[str, Any] | None) -> bool:
    """Did the account show what was written? Subset match on the fields we wrote."""
    if op == "cal.delete_own_event":
        return actual is None or actual.get("status") == "cancelled"
    if actual is None:
        return False
    if op in ("cal.create_event", "cal.update_event"):
        event = args.get("event") or {}
        return all(
            actual.get(k) == v for k, v in event.items() if isinstance(v, str | int | bool | dict)
        )
    if op == "ref.create_item":
        item = args.get("item") or {}
        return all(actual.get(k) == v for k, v in item.items() if isinstance(v, str | int | bool))
    if op == "ref.attach_linked_file":
        return args.get("path") in (actual.get("linked_files") or [])
    if op == "ref.add_to_collection":
        return args.get("collection") in (actual.get("collections") or [])
    if op == "ref.trash_item":
        return actual.get("deleted") is True
    return False
