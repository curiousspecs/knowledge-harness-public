"""T-KH-40 with faults F4 and F5: byte-exact writes, read-back, torn files, changed bytes."""

from __future__ import annotations

from pathlib import Path

import pytest
from helpers import report, write_store

from knowledgeharness.clock import FixedClock
from knowledgeharness.records import (
    ChainBreakError,
    ReadBackError,
    RecordStore,
    TornTailError,
)
from knowledgeharness.records.store import encode_line
from knowledgeharness.scoring import Rate
from knowledgeharness.store import StoreWriteFailed, open_run, verify


def test_record_reads_back_identical(store_path: Path, clock: FixedClock) -> None:
    writer = open_run(store_path, clock=clock)
    record = writer.append({"text": "café — résumé", "n": 3})
    writer.close()
    raw = store_path.read_bytes()
    assert raw.endswith(b"\n")
    assert b"\r" not in raw
    expected = encode_line(record.seq, record.ts, record.kind, record.prev, record.data)
    assert raw == expected + b"\n"
    records = list(RecordStore(store_path).records())
    assert records == [record]
    assert records[0].data["text"] == "café — résumé"
    assert verify(store_path).ok


def test_read_back_mismatch_stops_the_writer(
    store_path: Path, clock: FixedClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The disk (or a sync layer) keeps different bytes from the ones written."""
    writer = open_run(store_path, clock=clock)
    writer.append({"text": "good"})
    real_write = RecordStore._write_bytes

    def mangle(self: RecordStore, line: bytes) -> None:
        real_write(self, line.replace(b"bad", b"bed"))

    monkeypatch.setattr(RecordStore, "_write_bytes", mangle)
    with pytest.raises(ReadBackError):
        writer.append({"text": "bad"})
    monkeypatch.undo()
    with pytest.raises(StoreWriteFailed):
        writer.append({"text": "after"})
    writer.release_without_anchor()
    assert not verify(store_path).ok


def _f5_plants(lines: list[bytes]) -> dict[str, tuple[list[bytes], int, str]]:
    crlf = list(lines)
    crlf[1] = lines[1].replace(b"\n", b"\r\n")
    crlf_all = [ln.replace(b"\n", b"\r\n") for ln in lines]
    bom = list(lines)
    bom[0] = b"\xef\xbb\xbf" + lines[0]
    nbsp = list(lines)
    nbsp[2] = lines[2].replace(b"record 2", "record\u00a02".encode())
    blank = [*lines[:2], b"\n", *lines[2:]]
    latin1 = list(lines)
    latin1[1] = lines[1].replace(b"record 1", b"r\xe9cord 1")
    return {
        "CRLF on one line": (crlf, 2, "carriage-return"),
        "CRLF on all lines": (crlf_all, 1, "carriage-return"),
        "BOM": (bom, 1, "malformed"),
        "NBSP": (nbsp, 3, "seal"),
        "blank line": (blank, 3, "blank-line"),
        "Latin-1 byte": (latin1, 2, "encoding"),
    }


def test_f5_changed_bytes_detected(store_path: Path, clock: FixedClock) -> None:
    lines = write_store(store_path, clock, 4, anchor=False)
    plants = _f5_plants(lines)
    caught = 0
    for name, (tampered, line, kind) in plants.items():
        store_path.write_bytes(b"".join(tampered))
        result = verify(store_path)
        found = result.brk
        if found is not None and (found.line, found.kind) == (line, kind):
            caught += 1
            assert str(store_path) in result.describe()
        else:
            print(f"missed: {name}: got {found}")
    report("T-KH-40 / F5 byte changes caught", Rate(caught, len(plants)))
    assert caught == len(plants)


def test_f4_torn_files_detected_and_last_good_records_kept(
    store_path: Path, clock: FixedClock
) -> None:
    lines = write_store(store_path, clock, 4)
    whole = b"".join(lines)
    plants = {
        "truncated mid-line": (whole[: len(whole) - 7], "torn-tail", 3),
        "half a JSON object appended": (whole + b'{"seq":4,"ts":', "torn-tail", 4),
        "zero-length file": (b"", "anchor", 0),
    }
    caught = 0
    for name, (tampered, kind, good) in plants.items():
        store_path.write_bytes(tampered)
        result = verify(store_path)
        found = result.brk
        if found is not None and found.kind == kind:
            caught += 1
        else:
            print(f"missed: {name}: got {found}")
        assert result.records == good, name
    report("T-KH-40 / F4 torn files caught", Rate(caught, len(plants)))
    assert caught == len(plants)


def test_damaged_store_is_kept_and_not_appended_to(store_path: Path, clock: FixedClock) -> None:
    lines = write_store(store_path, clock, 3)
    torn = b"".join(lines)[:-5]
    store_path.write_bytes(torn)
    with pytest.raises(ChainBreakError):
        open_run(store_path, clock=clock)
    with pytest.raises(TornTailError):
        RecordStore(store_path).append({"i": 9})
    assert store_path.read_bytes() == torn


def test_torn_tail_recovery_keeps_the_fragment(store_path: Path, clock: FixedClock) -> None:
    lines = write_store(store_path, clock, 3, anchor=False)
    store_path.write_bytes(b"".join(lines) + b'{"seq":3,"ts"')
    result = RecordStore(store_path, clock=clock.now).recover()
    assert result is not None
    assert result.quarantine_path.read_bytes() == b'{"seq":3,"ts"'
    assert result.record.kind == "recovery"
    assert verify(store_path).ok
    assert store_path.read_bytes().startswith(b"".join(lines))


def test_clean_store_not_flagged(store_path: Path, clock: FixedClock) -> None:
    write_store(store_path, clock, 5)
    result = verify(store_path)
    assert result.ok
    assert result.brk is None
    report("T-KH-40 clean store flagged", Rate(0, 1))
