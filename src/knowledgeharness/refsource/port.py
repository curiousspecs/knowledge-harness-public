"""The Reference Source port (REF, KH-55): read-only access to a reference manager."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ReferenceFormatError(ValueError):
    """An export that cannot be read; the message names the line where it can."""


@dataclass(frozen=True)
class Person:
    family: str
    given: str = ""


@dataclass(frozen=True)
class Reference:
    """One reference as the reference manager holds it (never as a model reads it)."""

    key: str
    item_type: str  # article, book, chapter, report, other
    title: str | None
    authors: tuple[Person, ...] = ()
    year: str | None = None
    container: str | None = None
    doi: str | None = None  # normalised: lowercase, no URL prefix
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    publisher: str | None = None
    isbn: str | None = None
    et_al: bool = False  # the author list was cut ("and others")


@dataclass(frozen=True)
class FileLocation:
    file: str | None = None
    text: str | None = None


class ReferenceSource(Protocol):
    """List items, get one by key or DOI, give an item's file and page-text location.
    No operation writes."""

    name: str

    def list_items(self) -> list[Reference]: ...

    def get(self, key_or_doi: str) -> Reference | None: ...

    def locate(self, key: str) -> FileLocation:
        """Raises KeyError for an unknown key."""
        ...
