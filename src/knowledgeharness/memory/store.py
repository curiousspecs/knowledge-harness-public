"""The Memory Store port (KH-58) and what the two adapters share.

One port: read, write, list and search pages, and render and read links. A write goes only
through the `writer` handed in (the Write Gate's `memory.write_page`); a store with no writer
cannot write. Reads never write. Paths are vault-relative and use `/`.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from knowledgeharness.memory.pagefmt import parse_page

PAGES_DIR = "wiki"
Writer = Callable[[str, str], Any]
_WORD = re.compile(r"[a-z0-9]+")
BM25_K1 = 1.2
BM25_B = 0.75


class PageNotFound(FileNotFoundError):
    """No such page in the vault."""


@dataclass(frozen=True)
class Link:
    target: str  # as written, without alias or heading
    resolved: str | None  # vault path it points to, or None
    embed: bool


@dataclass(frozen=True)
class SearchHit:
    path: str
    score: float
    snippet: str


class MemoryStore(Protocol):
    def read_page(self, path: str) -> str: ...
    def write_page(self, path: str, text: str) -> Any: ...
    def list_pages(self) -> list[str]: ...
    def search(self, query: str, limit: int = 10) -> list[SearchHit]: ...
    def render_link(
        self,
        path: str,
        label: str | None = None,
        from_path: str | None = None,
        title: str | None = None,
    ) -> str: ...
    def links_in(self, from_path: str, text: str) -> list[Link]: ...
    def resolve_link(self, target: str, from_path: str) -> str | None: ...


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


class MarkdownStore:
    """A vault of Markdown files. Adapters add how links are written and read."""

    def __init__(self, root: Path, writer: Writer | None = None) -> None:
        self.root = Path(root)
        self._writer = writer

    # -- reading ---------------------------------------------------------------------------

    def _file(self, path: str) -> Path:
        target = (self.root.resolve() / path).resolve()
        if not target.is_relative_to(self.root.resolve()):
            raise PageNotFound(f"{path}: outside the vault")
        return target

    def read_page(self, path: str) -> str:
        target = self._file(path)
        if not target.is_file():
            raise PageNotFound(path)
        return target.read_bytes().decode("utf-8")

    def exists(self, path: str) -> bool:
        try:
            return self._file(path).is_file()
        except PageNotFound:
            return False

    def list_pages(self) -> list[str]:
        base = self.root / PAGES_DIR
        if not base.is_dir():
            return []
        return sorted(
            p.relative_to(self.root).as_posix()
            for p in base.rglob("*.md")
            if p.is_file() and not any(part.startswith(".") for part in p.relative_to(base).parts)
        )

    # -- writing ---------------------------------------------------------------------------

    def write_page(self, path: str, text: str) -> Any:
        if self._writer is None:
            raise PermissionError("this store has no writer: it can read and search only")
        return self._writer(path, text)

    @property
    def writable(self) -> bool:
        return self._writer is not None

    # -- search ----------------------------------------------------------------------------

    def search(self, query: str, limit: int = 10) -> list[SearchHit]:
        terms = list(dict.fromkeys(words(query)))
        paths = self.list_pages()
        if not terms or not paths:
            return []
        docs = {p: self.read_page(p) for p in paths}
        toks = {p: words(t) for p, t in docs.items()}
        avg = sum(len(t) for t in toks.values()) / len(toks) or 1.0
        n = len(toks)
        scored: list[tuple[float, str]] = []
        for p, ws in toks.items():
            score = 0.0
            for term in terms:
                tf = ws.count(term)
                if not tf:
                    continue
                df = sum(1 for other in toks.values() if term in other)
                idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
                score += (
                    idf
                    * tf
                    * (BM25_K1 + 1)
                    / (tf + BM25_K1 * (1 - BM25_B + BM25_B * len(ws) / avg))
                )
            if score > 0:
                scored.append((score, p))
        scored.sort(key=lambda s: (-s[0], s[1]))
        return [SearchHit(p, s, _snippet(docs[p], terms)) for s, p in scored[:limit]]

    # -- links: each adapter says how they are written and read ---------------------------

    def render_link(
        self,
        path: str,
        label: str | None = None,
        from_path: str | None = None,
        title: str | None = None,
    ) -> str:
        raise NotImplementedError

    def links_in(self, from_path: str, text: str) -> list[Link]:
        raise NotImplementedError

    def resolve_link(self, target: str, from_path: str) -> str | None:
        raise NotImplementedError

    # -- shared helpers for the adapters ---------------------------------------------------

    def _title(self, path: str) -> str:
        try:
            return parse_page(path, self.read_page(path)).title
        except PageNotFound:
            return path.rsplit("/", 1)[-1].removesuffix(".md")


def _snippet(text: str, terms: list[str]) -> str:
    best, best_n = "", -1
    for line in text.split("\n"):
        n = sum(1 for t in terms if t in words(line))
        if n > best_n and line.strip() and not line.startswith("---"):
            best, best_n = line.strip(), n
    return best[:160]
