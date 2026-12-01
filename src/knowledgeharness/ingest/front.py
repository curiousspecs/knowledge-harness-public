"""Identity from the file's own front matter (docs/21 3.16; ingestion step 4).

For a PDF, the first page's opening lines: title, authors, the citation line (venue, volume,
issue, pages, year) and any DOI the page states. For an EPUB, its package metadata. A file
that opens with running prose has no front matter, and says so: `empty` is a result, never a
guess.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from knowledgeharness.ingest.pdfdoc import Document
from knowledgeharness.textnorm import normalise_doi

_DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>]+")
_CITATION = re.compile(
    r"^(?P<venue>.+?)\s+(?P<volume>\d+)(?:\s*\((?P<issue>[\w.-]+)\))?\s*:\s*"
    r"(?P<pages>\d+(?:\s*[-–]\s*\d+)?)\s*\((?P<year>\d{4})\)\.?$"
)
_YEAR_IN_PARENS = re.compile(r"\((\d{4})\)")
_PARTICLES = frozenset(
    {"van", "von", "de", "der", "den", "di", "da", "du", "la", "le", "ter", "ten"}
)
_NAME_WORD = re.compile(r"^[^\W\d_][\w'’.-]*$")
_TOP_LINES = 12


@dataclass(frozen=True)
class FrontMatter:
    title: str | None
    authors: tuple[str, ...]  # surnames, in order
    year: str | None
    doi: str | None
    venue: str | None
    source: str  # text, package, none
    givens: tuple[str, ...] = ()
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None

    @property
    def empty(self) -> bool:
        return not (self.title or self.authors or self.doi)


NONE = FrontMatter(None, (), None, None, None, "none")


def _is_prose(line: str) -> bool:
    words = line.split()
    return len(words) > 22 or line.endswith((".", ";")) or ". " in line


def _person(piece: str) -> tuple[str, str] | None:
    """(given names, surname) of 'Given Family', or None if it does not look like a name."""
    words = piece.split()
    if not 1 <= len(words) <= 5:
        return None
    for w in words:
        if not (_NAME_WORD.match(w) and (w[0].isupper() or w in _PARTICLES)):
            return None
    i = len(words) - 1
    while i > 0 and words[i - 1] in _PARTICLES:
        i -= 1
    return " ".join(words[:i]), " ".join(words[i:])


def _authors(line: str) -> list[tuple[str, str]] | None:
    if any(ch.isdigit() for ch in line) or _is_prose(line) or len(line) > 140:
        return None
    pieces = [
        p.strip() for p in re.split(r",\s*(?:and\s+|&\s*)?|\s+and\s+|\s*&\s*", line) if p.strip()
    ]
    people = [_person(p) for p in pieces]
    if not people or any(p is None for p in people):
        return None
    return [p for p in people if p is not None]


def _from_text(first: str) -> FrontMatter:
    lines = [ln.strip() for ln in first.splitlines() if ln.strip()][:_TOP_LINES]
    if not lines or _is_prose(lines[0]):
        return NONE
    doi = next((normalise_doi(m.group(0)) for ln in lines for m in [_DOI.search(ln)] if m), None)
    for i in range(1, min(4, len(lines))):
        people = _authors(lines[i])
        if people is None or any(_is_prose(ln) for ln in lines[:i]):
            continue
        title = " ".join(lines[:i])
        venue = volume = issue = pages = year = None
        for ln in lines[i + 1 : i + 4]:
            cite = _CITATION.match(ln)
            if cite:
                venue, volume, issue = cite["venue"], cite["volume"], cite["issue"]
                pages, year = re.sub(r"\s+", "", cite["pages"]), cite["year"]
                break
            if _DOI.search(ln):
                continue
            only = _YEAR_IN_PARENS.search(ln)
            if only and not _is_prose(ln):
                year = only.group(1)
                break
        return FrontMatter(
            title, tuple(p[1] for p in people), year, doi, venue, "text",
            tuple(p[0] for p in people), volume, issue, pages,
        )  # fmt: skip
    return FrontMatter(None, (), None, doi, None, "text") if doi else NONE


def _from_package(doc: Document) -> FrontMatter:
    title = doc.meta.get("title") or None
    people = []
    for name in doc.creators:
        person = _person(name)
        if person:
            people.append(person)
    year = re.match(r"\d{4}", doc.meta.get("date", ""))
    ident = _DOI.search(doc.meta.get("identifier", ""))
    if not (title or people):
        return NONE
    return FrontMatter(
        title, tuple(p[1] for p in people), year.group(0) if year else None,
        normalise_doi(ident.group(0)) if ident else None, None, "package",
        tuple(p[0] for p in people),
    )  # fmt: skip


def read_front_matter(doc: Document) -> FrontMatter:
    if doc.kind == "epub":
        return _from_package(doc)
    if doc.kind == "pdf" and doc.pages:
        return _from_text(doc.pages[0])
    return NONE
