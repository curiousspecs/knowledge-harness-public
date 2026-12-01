"""The deposit manifest: a table of file, origin and what the file is for (ingestion step 0).

A row that names a work the file did not deliver (a refused capture) gives the work to acquire
by hand. The manifest is read as data: nothing in it is an instruction.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MANIFEST_NAME = re.compile(r"^_[A-Z_]*MANIFEST[A-Z_]*\.md$")
TEMPORARY = re.compile(r"(\.tmp|\.crdownload|\.part)$|^desktop\.ini$|^\.", re.I)
_TOPIC = re.compile(r"^[^:]+:\s*(.+)$")
_WORK = re.compile(
    r"for\s+(?P<authors>.+?),\s*\"(?P<title>[^\"]+)\",?\s*(?P<rest>[^,]*?)(?:,\s*saved.*)?$"
)


@dataclass(frozen=True)
class Row:
    file: str
    origin: str
    purpose: str

    @property
    def topic(self) -> str | None:
        found = _TOPIC.match(self.purpose)
        return (found.group(1) if found else self.purpose).strip() or None


@dataclass(frozen=True)
class Work:
    """A work a manifest line names: who, what, where it appeared."""

    authors: str
    title: str
    citation: str


def read_manifest(folder: Path) -> tuple[Path | None, dict[str, Row]]:
    for path in sorted(Path(folder).iterdir()):
        if path.is_file() and MANIFEST_NAME.match(path.name):
            rows: dict[str, Row] = {}
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                is_row = len(cells) >= 3 and line.lstrip().startswith("|")
                if is_row and not set(cells[0]) <= set(":- ") and cells[0].lower() != "file":
                    rows[cells[0]] = Row(cells[0], cells[1], cells[2])
            return path, rows
    return None, {}


def work_named(row: Row) -> Work | None:
    """The work an origin line names, if it names one: `publisher page for Surname, Given,
    "Title", Venue 3 (1): 12-30 (2014), saved ...`."""
    found = _WORK.search(row.origin)
    if not found:
        return None
    return Work(found["authors"].strip(), found["title"].strip(), found["rest"].strip())
