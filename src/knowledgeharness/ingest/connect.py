"""The command line's connection to the reference manager and the Write Gate, built from the
installation profile (docs/spec/ingestion.md "From the command line").

One builder serves every command that writes through ingestion: `kh ingest deposit` (increment
I1) and the hand-back that `kh ingest ocr` runs (increment I2).

Writes are sent only when the profile's write key is set in the environment. The profile names the
variables (`[reference] write_key_env`, `read_key_env`); a key is never written in the profile and
never printed or recorded. With no write key the connection is made with the read key (or none, for
a public library), the gate allows the read scope only, every gate still runs, and each write is
planned and recorded as not sent (`IngestEnv.send` is False). Nothing before increment 10 writes to
the owner's accounts, and the harness never asks for the write key itself (docs/24).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from knowledgeharness.clock import Clock
from knowledgeharness.gate import (
    OWNER_ALLOWLIST,
    Caller,
    GateProfile,
    StartRefused,
    WriteGate,
    manifest_digest,
)
from knowledgeharness.ingest.pipeline import IngestEnv
from knowledgeharness.refsource.zotero_http import LiveZoteroTransport
from knowledgeharness.refsource.zotero_write import ZOTERO_OPERATIONS, ZoteroConnector
from knowledgeharness.runtime.profile import InstallationProfile

# D34: catalogue writes do not wait for the owner. The gate resolves this to an owner ruling id.
APPROVAL = "owner:D34"
CALLER = Caller(actor="kh ingest", organ="IN", attended=True)


class ConnectRefused(Exception):
    """The connection or the gate cannot be built; the message says why."""


def _live_connector(library: str, api_key: str | None) -> ZoteroConnector:
    return ZoteroConnector(library, LiveZoteroTransport(), api_key=api_key)


# What builds the connector; tests replace it with one over the recording stand-in.
connector_factory: Callable[[str, str | None], ZoteroConnector] = _live_connector


def writes_are_live(write_key: str | None) -> bool:
    """Writes are sent only when a write key is set. This is the one condition."""
    return bool(write_key)


@dataclass(frozen=True)
class Connection:
    env: IngestEnv
    live: bool  # False: writes are planned and recorded as not sent
    library: str
    write_key_env: str | None = None

    @property
    def mode(self) -> str:
        if self.live:
            return f"writes are sent to {self.library}"
        named = f"set {self.write_key_env}" if self.write_key_env else "the profile names none"
        return (
            f"writes are not sent to {self.library} (no write key: {named}); "
            "the gates run and each write is planned and recorded as not sent"
        )


def _key(name: str | None, environ: Mapping[str, str]) -> str | None:
    return (environ.get(name) or None) if name else None


def gate_profile(profile: InstallationProfile, sources_tree: Path, *, live: bool) -> GateProfile:
    """What this installation lets the gate do: the owner's allowlist, the catalogue approval of
    D34, the per-run write cap of D15, and a reference-manager key no wider than read, or read
    and write on the one library when a write key is set."""
    scopes = {"library.read", "library.write"} if live else {"library.read"}
    return GateProfile(
        vault=profile.vault or profile.data_root / "vault",
        sources_tree=sources_tree,
        allowlist=OWNER_ALLOWLIST,
        write_cap=profile.numbers.max_writes_per_run,
        owner_ids=frozenset({APPROVAL.partition(":")[2]}),
        modules=profile.modules,
        max_scopes={"ref": frozenset(scopes)},
        manifest_pins={"ref": manifest_digest(ZOTERO_OPERATIONS)},
    )


@contextmanager
def open_ingest(
    profile: InstallationProfile,
    *,
    sources_tree: Path,
    clock: Clock,
    run_id: str,
    environ: Mapping[str, str] | None = None,
) -> Iterator[Connection]:
    """Build the connector and the started Write Gate from the profile and yield the ingestion
    environment. Raises `ConnectRefused` when the profile names no library or the gate refuses
    to start (a key wider than the profile allows, a changed connector manifest)."""
    ref = profile.reference
    if ref.library is None:
        raise ConnectRefused(
            "the profile has no [reference] library (groups/<id> or users/<id>), so no gate or "
            "reference-manager connection can be built"
        )
    env_vars = os.environ if environ is None else environ
    write_key = _key(ref.write_key_env, env_vars)
    live = writes_are_live(write_key)
    api_key = write_key if live else _key(ref.read_key_env, env_vars)
    connector = connector_factory(ref.library, api_key)
    try:
        gate = WriteGate.start(
            gate_profile(profile, sources_tree, live=live),
            profile.data_root,
            {"ref": connector},
            clock=clock,
            run_id=run_id,
        )
    except StartRefused as exc:
        raise ConnectRefused(f"the Write Gate refused to start: {exc}") from None
    try:
        env = IngestEnv(
            data_root=profile.data_root,
            sources_tree=sources_tree,
            gate=gate,
            clock=clock,
            run_id=run_id,
            approval=APPROVAL,
            caller=CALLER,
            send=live,
        )
        yield Connection(env, live, ref.library, ref.write_key_env)
    finally:
        gate.close()
