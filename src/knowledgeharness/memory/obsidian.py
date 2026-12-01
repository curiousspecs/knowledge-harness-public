"""The `obsidian` adapter: wikilinks, front-matter titles, an attachments folder.

A wikilink resolves by file name, front-matter title or vault path, ignoring case and treating
spaces, hyphens and underscores alike. An embed of a file that is not a note resolves in the
attachments folder (`.obsidian/app.json` `attachmentFolderPath`, default `attachments`).
`.obsidian/` is configuration and is not a page.
"""

from __future__ import annotations

import json
import posixpath
import re

from knowledgeharness.memory.store import PAGES_DIR, Link, MarkdownStore, PageNotFound

_WIKILINK = re.compile(r"(!?)\[\[([^\]]+)\]\]")
_SEP = re.compile(r"[\s_-]+")
_TOP_NOTES = ("index.md", "log.md", "SCHEMA.md")


def _norm(name: str) -> str:
    return _SEP.sub(" ", name.strip().lower().removesuffix(".md"))


class ObsidianStore(MarkdownStore):
    def attachments_dir(self) -> str:
        try:
            data = json.loads((self.root / ".obsidian" / "app.json").read_text(encoding="utf-8"))
            folder = data.get("attachmentFolderPath")
            if isinstance(folder, str) and folder.strip("/"):
                return folder.strip("/")
        except (OSError, ValueError):
            pass
        return "attachments"

    def render_link(
        self,
        path: str,
        label: str | None = None,
        from_path: str | None = None,
        title: str | None = None,
    ) -> str:
        title = title or self._title(path)
        return f"[[{title}]]" if label is None or label == title else f"[[{title}|{label}]]"

    def _index(self) -> dict[str, str]:
        index: dict[str, str] = {}
        paths = [p for p in self.list_pages()] + [n for n in _TOP_NOTES if self.exists(n)]
        for path in paths:
            keys = {_norm(path), _norm(posixpath.basename(path)), _norm(self._title(path))}
            for key in keys:
                index.setdefault(key, path)
        return index

    def resolve_link(self, target: str, from_path: str) -> str | None:
        return self._resolve(target, self._index(), embed=False)

    def _resolve(self, target: str, index: dict[str, str], *, embed: bool) -> str | None:
        name = target.split("#", 1)[0].strip()
        if not name:
            return None
        ext = posixpath.splitext(name)[1].lower()
        if ext and ext != ".md":
            if not embed:
                return None
            for candidate in (f"{self.attachments_dir()}/{name}", name):
                if self.exists(candidate):
                    return candidate
            return None
        return index.get(_norm(name))

    def links_in(self, from_path: str, text: str) -> list[Link]:
        index = self._index()
        out: list[Link] = []
        for m in _WIKILINK.finditer(text):
            bang, inner = m.groups()
            name = inner.split("|", 1)[0].split("#", 1)[0].strip()
            if not name:
                continue
            out.append(Link(name, self._resolve(name, index, embed=bool(bang)), bool(bang)))
        return out


__all__ = ["PAGES_DIR", "ObsidianStore", "PageNotFound"]
