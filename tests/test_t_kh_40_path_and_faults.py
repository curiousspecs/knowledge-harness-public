"""T-KH-40 location half, and fault F7: synced paths refused; an unwritable store stops the step."""

from __future__ import annotations

import errno
from pathlib import Path

import pytest
from helpers import report, write_store

from knowledgeharness.clock import FixedClock
from knowledgeharness.paths import default_data_root
from knowledgeharness.records import (
    DEFAULT_SYNC_DENY_FRAGMENTS,
    RecordStore,
    SyncedPathError,
    find_sync_fragment,
)
from knowledgeharness.scoring import Rate
from knowledgeharness.store import (
    KH_SYNC_DENY_FRAGMENTS,
    StoreWriteFailed,
    check_store_path,
    open_run,
    synced_reason,
    verify,
)

SYNCED = [
    "/Users/x/Library/CloudStorage/GoogleDrive-someone/My Drive/CP/data/runs.jsonl",
    "G:/My Drive/CP/data/runs.jsonl",
    "C:/Users/x/Google Drive/data/runs.jsonl",
    "C:/Users/x/OneDrive/data/runs.jsonl",
    "C:/Users/x/OneDrive - Some Org/data/runs.jsonl",
    "/home/x/Dropbox/data/runs.jsonl",
    "/Users/x/Library/Mobile Documents/com~apple~CloudDocs/data/runs.jsonl",
    "/Users/x/iCloud Drive/data/runs.jsonl",
    "/Users/x/Library/CloudStorage/GoogleDrive-someone/data/runs.jsonl",
    "G:/Shared drives/Team/data/runs.jsonl",
]
NOT_SYNCED = [
    "/home/x/code/knowledge-harness-data/runs.jsonl",
    "C:/Users/x/code/knowledge-harness-data/runs.jsonl",
    "/home/x/drive-notes/runs.jsonl",
]


def test_synced_paths_refused() -> None:
    caught = sum(1 for p in SYNCED if synced_reason(Path(p)) is not None)
    report("T-KH-40 synced paths refused", Rate(caught, len(SYNCED)))
    flagged = [p for p in NOT_SYNCED if synced_reason(Path(p)) is not None]
    report("T-KH-40 unsynced paths flagged", Rate(len(flagged), len(NOT_SYNCED)))
    assert caught == len(SYNCED)
    assert flagged == []


def test_harness_list_extends_the_vendored_list() -> None:
    assert set(DEFAULT_SYNC_DENY_FRAGMENTS) < set(KH_SYNC_DENY_FRAGMENTS)
    # The vendored list alone would let these through; the harness wrapper does not.
    wider = [p for p in SYNCED if find_sync_fragment(Path(p)) is None]
    assert wider, "the extra names should matter for some listed path"
    assert all(synced_reason(Path(p)) is not None for p in wider)


def test_writer_refuses_a_path_only_the_harness_list_names(
    tmp_path: Path, clock: FixedClock
) -> None:
    path = tmp_path / "CloudStorage" / "GoogleDrive-x" / "runs.jsonl"
    with pytest.raises(SyncedPathError):
        open_run(path, clock=clock)
    assert not path.exists()


def test_extra_synced_root_from_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, clock: FixedClock
) -> None:
    root = tmp_path / "synced"
    monkeypatch.setenv("KH_SYNCED_ROOTS", str(root))
    with pytest.raises(SyncedPathError):
        check_store_path(root / "a" / "runs.jsonl")
    with pytest.raises(SyncedPathError):
        open_run(root / "runs.jsonl", clock=clock)
    assert not (root / "runs.jsonl").exists()


def test_default_data_root_is_outside_synced_trees_and_beside_the_code() -> None:
    root = default_data_root()
    repo = Path(__file__).resolve().parents[1]
    assert synced_reason(root) is None
    assert root.parent == repo.parent
    assert repo not in root.parents and root != repo


def test_data_root_from_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KH_DATA_ROOT", str(tmp_path / "d"))
    assert default_data_root() == tmp_path / "d"


def test_f7_unwritable_store_stops_and_says_so(
    store_path: Path, clock: FixedClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_store(store_path, clock, 2)
    before = store_path.read_bytes()
    writer = open_run(store_path, clock=clock)

    def full(self: RecordStore, line: bytes) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(RecordStore, "_write_bytes", full)
    with pytest.raises(StoreWriteFailed) as info:
        writer.append({"i": 9})
    assert str(store_path) in str(info.value)
    monkeypatch.undo()
    with pytest.raises(StoreWriteFailed):
        writer.append({"i": 10})
    writer.release_without_anchor()
    assert store_path.read_bytes() == before
    assert verify(store_path).ok
