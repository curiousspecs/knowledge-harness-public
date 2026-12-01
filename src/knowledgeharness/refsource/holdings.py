"""The owner's own holdings: the identifier table, searched before any "not found" (KH-47).

Read-only. The table is the owner's identifier index: `#` header lines, a column row,
then tab-separated rows.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from knowledgeharness.refsource.port import Reference
from knowledgeharness.textnorm import (
    THRESHOLDS,
    normalise_doi,
    same_surname,
    title_similarity,
)

_REQUIRED = ("key", "itemType", "title", "creators", "date", "DOI")


class HoldingsError(ValueError):
    """The holdings table cannot be read."""


@dataclass(frozen=True)
class HoldingsHit:
    key: str
    title: str
    year: str | None
    extra: str
    via: str  # doi or title
    file: str | None = None


@dataclass(frozen=True)
class HoldingsResult:
    searched: bool
    index_date: str | None
    hit: HoldingsHit | None


NOT_SEARCHED = HoldingsResult(searched=False, index_date=None, hit=None)


@dataclass(frozen=True)
class _Row:
    key: str
    title: str
    authors: tuple[str, ...]  # surnames of the non-editors
    year: str | None
    doi: str | None
    extra: str
    file: str | None


def _creators(raw: str) -> tuple[str, ...]:
    out = []
    for part in raw.split(";"):
        part = part.strip()
        if not part or re.search(r"\((?:editor|ed\.?|eds\.?)\)\s*$", part, flags=re.IGNORECASE):
            continue
        out.append(part.split(",")[0].strip())
    return tuple(out)


class HoldingsIndex:
    def __init__(self, rows: list[_Row], index_date: str | None) -> None:
        self._rows = rows
        self._date = index_date

    @classmethod
    def load(cls, path: Path | str) -> HoldingsIndex:
        text = Path(path).read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
        built: str | None = None
        header: list[str] | None = None
        rows: list[_Row] = []
        for line in text.split("\n"):
            if not line.strip():
                continue
            if line.startswith("#"):
                m = re.match(r"#\s*built:\s*(.+)$", line)
                if m:
                    built = m.group(1).strip()
                continue
            cells = line.split("\t")
            if header is None:
                header = [c.strip() for c in cells]
                missing = [c for c in _REQUIRED if c not in header]
                if missing:
                    raise HoldingsError(f"missing column(s): {', '.join(missing)}")
                continue
            cells += [""] * (len(header) - len(cells))
            d = dict(zip(header, cells, strict=False))
            year = re.match(r"\d{4}", d["date"])
            rows.append(
                _Row(
                    key=d["key"],
                    title=d["title"],
                    authors=_creators(d["creators"]),
                    year=year.group(0) if year else None,
                    doi=normalise_doi(d["DOI"]),
                    extra=d.get("extra", ""),
                    file=d.get("attachments") or None,
                )
            )
        if header is None:
            raise HoldingsError("no column row")
        return cls(rows, built)

    def lookup(self, ref: Reference) -> HoldingsResult:
        hit = self._by_doi(ref) or self._by_title(ref)
        return HoldingsResult(searched=True, index_date=self._date, hit=hit)

    def _hit(self, row: _Row, via: str) -> HoldingsHit:
        return HoldingsHit(row.key, row.title, row.year, row.extra, via, row.file)

    def _by_doi(self, ref: Reference) -> HoldingsHit | None:
        doi = normalise_doi(ref.doi)
        if doi is None:
            return None
        for row in self._rows:
            if row.doi == doi:
                return self._hit(row, "doi")
        return None

    def _by_title(self, ref: Reference) -> HoldingsHit | None:
        if not ref.title:
            return None
        best: tuple[float, _Row] | None = None
        for row in self._rows:
            score = title_similarity(ref.title, row.title)
            if score < THRESHOLDS.accept:
                continue
            if ref.authors:
                if not any(same_surname(a.family, s) for a in ref.authors for s in row.authors):
                    continue
            elif ref.year is None or row.year != ref.year:
                continue
            if best is None or score > best[0]:
                best = (score, row)
        return self._hit(best[1], "title") if best else None
