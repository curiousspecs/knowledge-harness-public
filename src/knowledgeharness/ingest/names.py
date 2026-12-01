"""Name normalisation: `Author - Year - Title [id].ext` (ingestion step 6).

The identifier in brackets is a DOI with its `/` written `_`. A title is its main title, with
characters illegal in a file name removed. A full path of 255 characters or more is held, never
truncated.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from knowledgeharness.textnorm import main_title

MAX_PATH = 255
_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_COPY_SUFFIX = re.compile(r"\s*\(\d+\)$")
_NAME = re.compile(
    r"^(?P<authors>.+?) - (?P<year>\d{4}|n\.d\.) - (?P<title>.+?)(?: \[(?P<ident>[^\]]+)\])?$"
)


@dataclass(frozen=True)
class NameClaim:
    """What a file name says about the work."""

    surnames: tuple[str, ...]
    year: str | None
    title: str
    ident: str | None


def parse_name(filename: str) -> NameClaim | None:
    """The claim a name in the library form makes; None for any other name."""
    stem = _COPY_SUFFIX.sub("", Path(filename).stem)
    m = _NAME.match(stem)
    if not m:
        return None
    authors = re.sub(r"\s+et al\.?$", "", m["authors"].strip())
    surnames = tuple(s.strip() for s in authors.split("-") if s.strip())
    year = None if m["year"] == "n.d." else m["year"]
    return NameClaim(surnames, year, _COPY_SUFFIX.sub("", m["title"]).strip(), m["ident"])


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _ILLEGAL.sub("", text)).strip(" .")


def normalise_name(
    surnames: tuple[str, ...], year: str | None, title: str, doi: str | None, ext: str
) -> str:
    if not surnames:
        author = "Anon"
    elif len(surnames) <= 2:
        author = "-".join(_clean(s) for s in surnames)
    else:
        author = f"{_clean(surnames[0])} et al"
    name = f"{author} - {year or 'n.d.'} - {_clean(main_title(title))}"
    if doi:
        name += f" [{doi.replace('/', '_')}]"
    return f"{name}.{ext.lstrip('.')}"


def path_problem(folder: Path, name: str) -> str | None:
    """A destination path of 255 characters or more is held, not truncated."""
    length = len(str(Path(folder) / name))
    if length >= MAX_PATH:
        return (
            f"the shelved path would be {length} characters; "
            f"{MAX_PATH} or more is held, not truncated"
        )
    return None
