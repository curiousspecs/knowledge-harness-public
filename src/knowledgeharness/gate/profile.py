"""The installation profile as the Write Gate needs it: what may be written, and on whose word.

Operation names are exact strings (docs/21 section 3.5). A name the gate has never heard of
is refused as `unknown-operation`; a name it knows and no profile may allow (send, draft,
hard delete, publish, submit, spend, account change, git write) is refused as
`not-on-allowlist` and also produces a request file for the owner.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

# Raw sources in the harness's vault are never written by the harness (KH-57).
RAW_SOURCE_DIR = "raw"

CALENDAR_WRITES = frozenset({"cal.create_event", "cal.update_event", "cal.delete_own_event"})
REFERENCE_WRITES = frozenset(
    {"ref.create_item", "ref.attach_linked_file", "ref.add_to_collection", "ref.trash_item"}
)
LOCAL_WRITES = frozenset({"memory.write_page", "files.shelve", "outbox.file"})
MAIL_WRITES = frozenset(
    {
        "mail.label_add",
        "mail.label_remove",
        "mail.mark_read",
        "mail.mark_unread",
        "mail.archive",
        "mail.send_report_to_self",
    }
)

OWNER_ALLOWLIST = CALENDAR_WRITES | REFERENCE_WRITES | LOCAL_WRITES

NEVER_ALLOWED = frozenset(
    {
        "mail.send", "mail.draft", "mail.reply", "mail.forward", "mail.delete", "mail.trash",
        "mail.spam", "mail.filter",
        "cal.respond", "cal.set_attendees", "cal.delete_event",
        "ref.delete_item", "ref.hard_delete",
        "files.delete",
        "publish.post", "submit.application",
        "spend.api_call",
        "account.change_settings",
        "git.push", "git.commit", "git.force_push",
    }
)  # fmt: skip

KNOWN_OPERATIONS = OWNER_ALLOWLIST | MAIL_WRITES | NEVER_ALLOWED

ACCOUNT_PREFIXES = ("cal.", "ref.", "mail.")

# Each account operation: (connector name, the connector's own method).
CONNECTOR_METHOD: dict[str, tuple[str, str]] = {
    "cal.create_event": ("cal", "create_event"),
    "cal.update_event": ("cal", "update_event"),
    "cal.delete_own_event": ("cal", "delete_event"),
    "ref.create_item": ("ref", "create_item"),
    "ref.attach_linked_file": ("ref", "attach_linked_file"),
    "ref.add_to_collection": ("ref", "add_to_collection"),
    "ref.trash_item": ("ref", "trash_item"),
}
# Methods a guarded connector passes through with no plan token. Nothing else does.
READ_METHODS: dict[str, frozenset[str]] = {
    "cal": frozenset(
        {"get_event", "list_events", "list_calendars", "search_events", "list_changes"}
    ),
    "ref": frozenset({"get_item", "list_items", "list_collections", "search_items"}),
}


def is_account_operation(op: str) -> bool:
    return op.startswith(ACCOUNT_PREFIXES)


@dataclass(frozen=True)
class GateProfile:
    """What one installation allows.

    `grants`, `owner_ids` and `declared_jobs` are the approval sources that resolve:
    `grant:<id>`, `owner:<gate or ruling id>`, `job:<id>`. `unattended_writes` is D22's
    switch (default: attended only). `write_cap` is D15's per-run limit on account writes.
    `max_scopes` is, per connector, the token scopes the profile allows; `manifest_pins`
    the digest of each connector's operation list (`manifest_digest`).
    """

    vault: Path
    sources_tree: Path
    allowlist: frozenset[str] = OWNER_ALLOWLIST
    write_cap: int = 20
    grants: frozenset[str] = frozenset()
    owner_ids: frozenset[str] = frozenset()
    declared_jobs: frozenset[str] = frozenset()
    unattended_writes: bool = False
    modules: frozenset[str] = frozenset()
    max_scopes: Mapping[str, frozenset[str]] = field(default_factory=dict)
    manifest_pins: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for op in sorted(self.allowlist):
            if op in NEVER_ALLOWED:
                raise ValueError(f"{op} is never on an allowlist")
            if op not in KNOWN_OPERATIONS:
                raise ValueError(f"unknown operation on the allowlist: {op}")
            if op in MAIL_WRITES and "mail" not in self.modules:
                raise ValueError(f"{op} needs the mail module, which is off")
