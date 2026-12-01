"""The `folder` adapter: a plain Markdown folder with standard relative links."""

from __future__ import annotations

import posixpath
import re

from knowledgeharness.memory.store import Link, MarkdownStore, PageNotFound

_LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


class FolderStore(MarkdownStore):
    def render_link(
        self,
        path: str,
        label: str | None = None,
        from_path: str | None = None,
        title: str | None = None,
    ) -> str:
        here = posixpath.dirname(from_path) if from_path is not None else "wiki"
        rel = posixpath.relpath(path, start=here or ".")
        return f"[{label or posixpath.basename(path).removesuffix('.md')}]({rel})"

    def resolve_link(self, target: str, from_path: str) -> str | None:
        target = target.split("#", 1)[0]
        if not target:
            return None
        joined = posixpath.normpath(posixpath.join(posixpath.dirname(from_path), target))
        try:
            return joined if self._file(joined).is_file() else None
        except PageNotFound:
            return None

    def links_in(self, from_path: str, text: str) -> list[Link]:
        out: list[Link] = []
        for m in _LINK.finditer(text):
            bang, _label, target = m.groups()
            if _SCHEME.match(target) or target.startswith("#"):
                continue
            out.append(
                Link(target.split("#", 1)[0], self.resolve_link(target, from_path), bool(bang))
            )
        return out
