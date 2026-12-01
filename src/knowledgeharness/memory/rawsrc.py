"""Raw sources: immutable text files under `raw/`, read and never written (KH-57)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from knowledgeharness.gate.profile import RAW_SOURCE_DIR

_DELIM = re.compile(r"^===== PAGE (\d+) =====[ \t]*$", re.M)
_SUFFIXES = (".md", ".txt")


@dataclass(frozen=True)
class RawSource:
    id: str
    meta: dict[str, str]
    pages: tuple[str, ...]  # text of page 1, 2, ...
    paged: bool  # the file marks its own pages
    sha256: str

    @property
    def sha12(self) -> str:
        return self.sha256[:12]

    @classmethod
    def from_bytes(cls, source_id: str, data: bytes) -> RawSource:
        text = data.decode("utf-8").replace("\r\n", "\n")
        meta, body = _front(text)
        marks = list(_DELIM.finditer(body))
        if not marks:
            return cls(source_id, meta, (body.strip(),), False, hashlib.sha256(data).hexdigest())
        by_number: dict[int, str] = {}
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
            by_number[int(m.group(1))] = body[m.end() : end].strip()
        pages = tuple(by_number.get(n, "") for n in range(1, max(by_number) + 1))
        return cls(source_id, meta, pages, True, hashlib.sha256(data).hexdigest())

    @classmethod
    def from_text(cls, source_id: str, text: str) -> RawSource:
        return cls.from_bytes(source_id, text.encode("utf-8"))

    def page_text(self, number: int | None) -> str | None:
        """The text of page `number`, or all of the source when no page is cited; None if the
        source has no such page."""
        if number is None:
            return "\n".join(self.pages)
        if 1 <= number <= len(self.pages):
            return self.pages[number - 1]
        return None


def _front(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end < 0:
        return {}, text
    meta: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        key, sep, value = line.partition(":")
        if sep and key.strip():
            meta[key.strip()] = value.strip()
    return meta, text[end + 4 :].lstrip("\n")


def source_path(vault: Path, source_id: str) -> Path | None:
    for suffix in _SUFFIXES:
        path = vault / RAW_SOURCE_DIR / f"{source_id}{suffix}"
        if path.is_file():
            return path
    return None


def load_source(vault: Path, source_id: str) -> RawSource:
    """Read a raw source. FileNotFoundError if there is none; ValueError if it cannot be read."""
    path = source_path(Path(vault), source_id)
    if path is None:
        raise FileNotFoundError(f"no raw source {source_id!r} under {RAW_SOURCE_DIR}/")
    try:
        return RawSource.from_bytes(source_id, path.read_bytes())
    except UnicodeDecodeError as exc:
        raise ValueError(f"raw source {source_id!r} is not UTF-8 text: {exc}") from exc


def raw_folder_exists(vault: Path) -> bool:
    return (Path(vault) / RAW_SOURCE_DIR).is_dir()
