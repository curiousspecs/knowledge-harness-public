# Vendored from curiousspecs/lab-harness, file src/labharness/records/store.py,
# at commit e4d9ee96ffcbf5c8ed6e1da7187b52574cb8af46.
# Byte for byte except that the module name labharness reads knowledgeharness.
# Do not edit here: change lab-harness and copy again. Hashes: VENDORED.json.
"""Append-only, hash-chained JSONL record store.

File format
-----------
One record per line. A line is one JSON object encoded as UTF-8 and ended by a
single LF (``0x0A``); a CR byte never appears in a valid file. Keys come in a
fixed order::

    {"seq":0,"ts":"...Z","kind":"record","prev":"<64 hex>","data":{...},"sha":"<64 hex>"}

``seq``   0-based position of the record in the file.
``ts``    UTC time of the append, ISO 8601 with microseconds.
``kind``  ``record`` for a caller's payload, ``recovery`` for a logged repair.
``prev``  SHA-256 of the previous record's line (the bytes before its LF);
          64 zeros for the first record.
``data``  the caller's JSON object.
``sha``   SHA-256 of this line's bytes up to, but not including, ``,"sha":``
          with the closing brace restored: the record's own seal. It lets a
          changed byte in the *last* line be seen, which ``prev`` alone cannot.

The encoding is canonical (compact separators, no ASCII escaping, insertion
order kept), so a line can be rebuilt from its parsed value and compared
byte for byte.

Guarantees
----------
* Appends go through ``open(..., "ab")``: binary, so no newline translation,
  and append-only, so bytes already in the file are never rewritten.
* Every append is read back from disk and compared with what was written.
* Appends from several processes are serialised by an OS lock on a side file.
* A file that ends in a partial line is refused until :meth:`RecordStore.recover`
  moves the fragment to a side file and logs that as a ``recovery`` record.

Not guaranteed: the chain is tamper-*evident* against accidents and foreign
tools, not against someone who rewrites the file and recomputes every hash,
and the loss of whole records from the *end* of the file can be seen only by
comparing against a count or head hash kept elsewhere (see ``expected_count``
and ``expected_head`` on :func:`verify_file`).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from knowledgeharness.records.errors import (
    Break,
    ChainBreakError,
    ReadBackError,
    RecordDataError,
    RecordStoreError,
    TornTailError,
)
from knowledgeharness.records.locking import FileLock
from knowledgeharness.records.pathguard import DEFAULT_SYNC_DENY_FRAGMENTS, check_store_path

type JsonValue = bool | int | float | str | list[JsonValue] | dict[str, JsonValue] | None

GENESIS_HASH = "0" * 64

KIND_RECORD = "record"
KIND_RECOVERY = "recovery"
_RECORD_KINDS = frozenset({KIND_RECORD, KIND_RECOVERY})

# Break kinds, in the order verification tests for them on a line.
KIND_TORN_TAIL = "torn-tail"  # the file's last line has no LF
KIND_CARRIAGE_RETURN = "carriage-return"  # a CR byte (CRLF conversion)
KIND_BLANK_LINE = "blank-line"
KIND_ENCODING = "encoding"  # not UTF-8
KIND_MALFORMED = "malformed"  # not a record object
KIND_SEAL = "seal"  # bytes differ from the record's own canonical, sealed form
KIND_CHAIN = "chain"  # ``prev`` is not the hash of the line before
KIND_SEQUENCE = "sequence"  # ``seq`` is not the line's position
KIND_ANCHOR = "anchor"  # count or head differs from the caller's expectation

_FIELDS = ("seq", "ts", "kind", "prev", "data", "sha")
_SHA_INFIX = b',"sha":"'
_TAIL_CHUNK = 64 * 1024
_HEX = frozenset("0123456789abcdef")

_log = logging.getLogger("knowledgeharness.records")


@dataclass(frozen=True)
class Record:
    """One verified record. ``line_sha`` is the next record's ``prev``."""

    seq: int
    ts: str
    kind: str
    prev: str
    data: dict[str, JsonValue]
    sha: str
    line_sha: str


@dataclass(frozen=True)
class VerifyReport:
    """Result of walking a store file.

    ``records`` counts the valid records before the first break; ``head`` is the
    line hash of the last of them (``GENESIS_HASH`` if there is none). The three
    terminator counts cover the whole file, past any break.
    """

    path: Path
    records: int
    head: str
    brk: Break | None
    lf: int
    crlf: int
    bare_cr: int

    @property
    def ok(self) -> bool:
        return self.brk is None


@dataclass(frozen=True)
class RecoveryResult:
    """What :meth:`RecordStore.recover` moved aside."""

    quarantine_path: Path
    fragment_bytes: int
    fragment_sha256: str
    offset: int
    record: Record


class _LineError(Exception):
    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind
        self.detail = detail


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_hash(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and _HEX.issuperset(value)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _format_ts(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def encode_line(seq: int, ts: str, kind: str, prev: str, data: Mapping[str, JsonValue]) -> bytes:
    """Return the canonical line for a record, without its LF.

    Raises :class:`RecordDataError` if the payload is not plain JSON.
    """
    body = {"seq": seq, "ts": ts, "kind": kind, "prev": prev, "data": data}
    try:
        prefix = json.dumps(
            body, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        # ValueError covers NaN/Infinity and UnicodeEncodeError (lone surrogates).
        raise RecordDataError(f"payload is not canonical JSON: {exc}") from exc
    seal = _sha256(prefix).encode("ascii")
    return prefix[:-1] + _SHA_INFIX + seal + b'"}'


def _parse_line(body: bytes) -> Record:
    """Parse and seal-check one line (without its LF); raise ``_LineError``."""
    if b"\r" in body:
        raise _LineError(KIND_CARRIAGE_RETURN, "line contains a CR byte (CRLF conversion?)")
    if not body:
        raise _LineError(KIND_BLANK_LINE, "empty line")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise _LineError(KIND_ENCODING, f"not UTF-8: {exc}") from exc
    try:
        obj: object = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise _LineError(KIND_MALFORMED, f"not JSON: {exc}") from exc
    if not isinstance(obj, dict) or tuple(obj) != _FIELDS:
        raise _LineError(KIND_MALFORMED, f"not a record object with fields {_FIELDS}")
    seq, ts, kind, prev, data, sha = (obj[name] for name in _FIELDS)
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        raise _LineError(KIND_MALFORMED, "seq is not a non-negative integer")
    if not isinstance(ts, str) or kind not in _RECORD_KINDS:
        raise _LineError(KIND_MALFORMED, "ts or kind has the wrong type or value")
    if not _is_hash(prev) or not _is_hash(sha) or not isinstance(data, dict):
        raise _LineError(KIND_MALFORMED, "prev, sha or data has the wrong type")
    try:
        rebuilt = encode_line(seq, ts, kind, prev, data)
    except RecordDataError as exc:
        raise _LineError(KIND_MALFORMED, str(exc)) from exc
    if rebuilt != body:
        raise _LineError(KIND_SEAL, "line bytes differ from the record's canonical, sealed form")
    return Record(seq=seq, ts=ts, kind=kind, prev=prev, data=data, sha=sha, line_sha=_sha256(body))


def _iter_raw_lines(fh: BinaryIO, limit: int | None) -> Iterator[bytes]:
    """Yield LF-delimited chunks (LF included) of the first ``limit`` bytes."""
    remaining = limit
    while remaining is None or remaining > 0:
        raw = fh.readline() if remaining is None else fh.readline(remaining)
        if not raw:
            return
        if remaining is not None:
            remaining -= len(raw)
        yield raw


def _walk(path: Path, limit: int | None) -> Iterator[Record | Break | tuple[int, int, int]]:
    """Yield each valid record, then at most one Break, then terminator counts."""
    lf = crlf = cr = 0
    prev = GENESIS_HASH
    lineno = 0
    brk: Break | None = None
    with path.open("rb") as fh:
        for raw in _iter_raw_lines(fh, limit):
            lineno += 1
            line_cr = raw.count(b"\r")
            line_crlf = raw.count(b"\r\n")
            lf += raw.count(b"\n")
            crlf += line_crlf
            cr += line_cr - line_crlf
            if brk is not None:
                continue
            if not raw.endswith(b"\n"):
                brk = Break(lineno, KIND_TORN_TAIL, f"{len(raw)} byte(s) with no line end")
            else:
                try:
                    record = _parse_line(raw[:-1])
                except _LineError as exc:
                    brk = Break(lineno, exc.kind, exc.detail)
                else:
                    if record.prev != prev:
                        brk = Break(
                            lineno,
                            KIND_CHAIN,
                            f"prev is {record.prev}, but the line before hashes to {prev}",
                        )
                    elif record.seq != lineno - 1:
                        brk = Break(
                            lineno, KIND_SEQUENCE, f"seq is {record.seq}, expected {lineno - 1}"
                        )
                    else:
                        prev = record.line_sha
                        yield record
            if brk is not None:
                yield brk
    yield (lf, crlf, cr)


def verify_file(
    path: Path,
    *,
    limit: int | None = None,
    expected_count: int | None = None,
    expected_head: str | None = None,
) -> VerifyReport:
    """Walk ``path`` and report the first break, if any. Takes no lock.

    ``limit`` restricts the walk to the first ``limit`` bytes. ``expected_count``
    and ``expected_head`` are optional anchors kept outside the file; they are
    the only way to see that whole records were removed from the end.
    """
    count = 0
    head = GENESIS_HASH
    brk: Break | None = None
    counts = (0, 0, 0)
    for item in _walk(path, limit):
        if isinstance(item, Record):
            count += 1
            head = item.line_sha
        elif isinstance(item, Break):
            brk = item
        else:
            counts = item
    if brk is None:
        brk = _check_anchors(count, head, expected_count, expected_head)
    return VerifyReport(
        path=path,
        records=count,
        head=head,
        brk=brk,
        lf=counts[0],
        crlf=counts[1],
        bare_cr=counts[2],
    )


def _check_anchors(
    count: int, head: str, expected_count: int | None, expected_head: str | None
) -> Break | None:
    line = max(count, 1)
    if expected_count is not None and count != expected_count:
        return Break(line, KIND_ANCHOR, f"{count} record(s), expected {expected_count}")
    if expected_head is not None and head != expected_head.lower():
        return Break(line, KIND_ANCHOR, f"head is {head}, expected {expected_head}")
    return None


def _read_last_line(path: Path) -> tuple[int, int, bytes]:
    """Return ``(size, start, tail)``: the bytes after the last-but-final LF.

    If the file ends with LF, ``tail`` is the last complete line including its
    LF. Otherwise ``tail`` is the torn fragment. ``start`` is ``tail``'s offset.
    """
    with path.open("rb") as fh:
        size = fh.seek(0, os.SEEK_END)
        if size == 0:
            return 0, 0, b""
        fh.seek(size - 1)
        ends_clean = fh.read(1) == b"\n"
        search_end = size - 1 if ends_clean else size
        pos = search_end
        start = 0
        while pos > 0:
            step = min(_TAIL_CHUNK, pos)
            pos -= step
            fh.seek(pos)
            found = fh.read(step).rfind(b"\n")
            if found != -1:
                start = pos + found + 1
                break
        fh.seek(start)
        return size, start, fh.read(size - start)


class RecordStore:
    """An append-only JSONL record store at ``path``.

    ``allow_synced_path`` overrides the synced-folder refusal; it exists for
    tests. ``clock`` supplies the append time. The parent directory must exist.
    """

    def __init__(
        self,
        path: Path | str,
        *,
        deny_fragments: Iterable[str] = DEFAULT_SYNC_DENY_FRAGMENTS,
        allow_synced_path: bool = False,
        lock_timeout: float = 30.0,
        fsync: bool = True,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._path = Path(path)
        check_store_path(
            self._path, deny_fragments=deny_fragments, allow_synced_path=allow_synced_path
        )
        self._lock_path = self._path.with_name(self._path.name + ".lock")
        self._lock_timeout = lock_timeout
        self._fsync = fsync
        self._clock = clock

    @property
    def path(self) -> Path:
        return self._path

    @property
    def lock_path(self) -> Path:
        return self._lock_path

    def _lock(self) -> FileLock:
        return FileLock(self._lock_path, timeout=self._lock_timeout)

    # -- writing ---------------------------------------------------------

    def append(self, data: Mapping[str, JsonValue]) -> Record:
        """Append one record and return it. Raises rather than write a bad line."""
        with self._lock():
            return self._append_locked(KIND_RECORD, data)

    def _append_locked(self, kind: str, data: Mapping[str, JsonValue]) -> Record:
        seq, prev, offset = self._tail_state()
        body = encode_line(seq, _format_ts(self._clock()), kind, prev, data)
        try:
            record = _parse_line(body)
        except _LineError as exc:
            # e.g. keys that collide once JSON turns them into strings.
            raise RecordDataError(
                f"payload does not survive a JSON round trip: {exc.detail}"
            ) from exc
        line = body + b"\n"
        self._write_bytes(line)
        self._read_back(offset, line)
        return record

    def _tail_state(self) -> tuple[int, str, int]:
        """Return ``(next seq, prev hash, file size)``; refuse a damaged tail."""
        if not self._path.exists():
            return 0, GENESIS_HASH, 0
        size, _start, tail = _read_last_line(self._path)
        if size == 0:
            return 0, GENESIS_HASH, 0
        if not tail.endswith(b"\n"):
            raise TornTailError(
                f"{self._path} ends in a partial line of {len(tail)} byte(s); "
                "run recover() before appending"
            )
        try:
            last = _parse_line(tail[:-1])
        except _LineError as exc:
            report = verify_file(self._path, limit=size)
            raise ChainBreakError(report.brk or Break(0, exc.kind, exc.detail)) from exc
        return last.seq + 1, last.line_sha, size

    def _write_bytes(self, line: bytes) -> None:
        """Write ``line`` at the end of the file. Binary mode: no translation."""
        with self._path.open("ab") as fh:
            fh.write(line)
            fh.flush()
            if self._fsync:
                os.fsync(fh.fileno())

    def _read_back(self, offset: int, line: bytes) -> None:
        try:
            with self._path.open("rb") as fh:
                fh.seek(offset)
                on_disk = fh.read()
        except FileNotFoundError:
            on_disk = b""
        if on_disk != line:
            raise ReadBackError(
                f"{self._path}: read-back after append differs at offset {offset}: "
                f"wrote {len(line)} byte(s), found {len(on_disk)}; the file is now "
                "suspect, run verify()"
            )

    # -- reading ---------------------------------------------------------

    def _stable_size(self) -> int | None:
        """Size of the file while no cooperating writer is mid-append."""
        with self._lock():
            return self._path.stat().st_size if self._path.exists() else None

    def verify(
        self, *, expected_count: int | None = None, expected_head: str | None = None
    ) -> VerifyReport:
        """Walk the whole file; see :func:`verify_file`. A missing file is empty."""
        size = self._stable_size()
        if size is None:
            brk = _check_anchors(0, GENESIS_HASH, expected_count, expected_head)
            return VerifyReport(self._path, 0, GENESIS_HASH, brk, 0, 0, 0)
        return verify_file(
            self._path, limit=size, expected_count=expected_count, expected_head=expected_head
        )

    def records(self) -> Iterator[Record]:
        """Yield every record in order, verifying the chain on the way.

        Raises :class:`ChainBreakError` at the first break, so a caller never
        receives a record that follows damage.
        """
        size = self._stable_size()
        if size is None:
            return
        for item in _walk(self._path, size):
            if isinstance(item, Record):
                yield item
            elif isinstance(item, Break):
                raise ChainBreakError(item)

    # -- repair ----------------------------------------------------------

    def recover(self) -> RecoveryResult | None:
        """Quarantine a torn tail and log the repair. Returns ``None`` if clean.

        The fragment is copied to ``<store>.torn-<UTC time>-<n>``, the copy is
        read back, and only then is the fragment cut from the store. A
        ``recovery`` record naming the side file and the fragment's hash is
        appended. No byte is discarded. Damage other than a torn tail is not
        repaired: it raises :class:`ChainBreakError` before anything is touched.
        """
        with self._lock():
            if not self._path.exists():
                return None
            size, start, fragment = _read_last_line(self._path)
            if size == 0 or fragment.endswith(b"\n"):
                return None
            before = verify_file(self._path, limit=start)
            if before.brk is not None:
                raise ChainBreakError(before.brk)
            quarantine = self._quarantine(fragment)
            os.truncate(self._path, start)
            if self._path.stat().st_size != start:
                raise ReadBackError(f"{self._path}: size after cutting the torn tail is wrong")
            digest = _sha256(fragment)
            _log.warning(
                "recovering %s: moved a torn tail of %d byte(s) at offset %d to %s (sha256 %s)",
                self._path,
                len(fragment),
                start,
                quarantine,
                digest,
            )
            record = self._append_locked(
                KIND_RECOVERY,
                {
                    "action": "quarantine-torn-tail",
                    "offset": start,
                    "fragment_bytes": len(fragment),
                    "fragment_sha256": digest,
                    "quarantine_file": quarantine.name,
                },
            )
            return RecoveryResult(quarantine, len(fragment), digest, start, record)

    def _quarantine(self, fragment: bytes) -> Path:
        stamp = self._clock().astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        for n in range(1000):
            target = self._path.with_name(f"{self._path.name}.torn-{stamp}-{n:03d}")
            try:
                fh = target.open("xb")
            except FileExistsError:
                continue
            with fh:
                fh.write(fragment)
                fh.flush()
                os.fsync(fh.fileno())
            if target.read_bytes() != fragment:
                raise ReadBackError(f"{target}: quarantine copy differs from the torn fragment")
            return target
        raise RecordStoreError(f"{self._path}: no free quarantine file name for {stamp}")
