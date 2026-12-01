"""The wiki page format (docs/spec/memory-wiki.md section 2): parse and render.

A page is front matter, a heading, statements (list items ending in an anchor), an optional
embed line and a `See also:` line. The parser never fails: a line it cannot place is reported
as unstructured, and a statement with no anchor is a statement with `anchor=None`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

TAGS = ("quote", "paraphrase", "inferred")
_ANCHOR = re.compile(
    r"\s*\^\[(?P<src>[^\]|\s]+)(?:\s+p\.(?P<page>\d+))?\s*\|\s*(?P<tag>[A-Za-z]+)\s*\]\s*$"
)
_KEY = re.compile(r"^([A-Za-z_][\w-]*):[ \t]*(.*)$")


@dataclass(frozen=True)
class Anchor:
    source: str
    page: int | None
    tag: str

    def render(self) -> str:
        where = f" p.{self.page}" if self.page is not None else ""
        return f"^[{self.source}{where} | {self.tag}]"


@dataclass(frozen=True)
class Statement:
    line: int
    text: str
    anchor: Anchor | None


@dataclass(frozen=True)
class ParsedPage:
    path: str
    front: dict[str, str | list[str]]
    title: str
    statements: tuple[Statement, ...]
    unstructured: tuple[tuple[int, str], ...]
    body: str = field(default="", repr=False)

    def sources_recorded(self) -> dict[str, str]:
        """`id -> hash` from the front matter's `sources` entries (`id@hash`)."""
        raw = self.front.get("sources", [])
        out: dict[str, str] = {}
        for item in raw if isinstance(raw, list) else []:
            sid, _, digest = item.partition("@")
            if sid:
                out[sid] = digest
        return out


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def _split_front(text: str) -> tuple[dict[str, str | list[str]], str, int]:
    """`(front matter, body, lines before the body)`."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, text, 0
    for end in range(1, len(lines)):
        if lines[end].strip() == "---":
            return _front(lines[1:end]), "\n".join(lines[end + 1 :]), end + 1
    return {}, text, 0


def _front(lines: Sequence[str]) -> dict[str, str | list[str]]:
    out: dict[str, str | list[str]] = {}
    key: str | None = None
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("- ") and key is not None:
            current = out.get(key)
            if not isinstance(current, list):
                current = []
                out[key] = current
            current.append(stripped[2:].strip())
            continue
        m = _KEY.match(raw)
        if m:
            key = m.group(1)
            out[key] = m.group(2).strip()
            if out[key] == "":
                out[key] = []
    return out


def parse_page(path: str, text: str) -> ParsedPage:
    front, body, offset = _split_front(text.replace("\r\n", "\n"))
    title = front.get("title")
    statements: list[Statement] = []
    unstructured: list[tuple[int, str]] = []
    heading = ""
    for i, line in enumerate(body.split("\n"), offset + 1):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            if not heading and re.match(r"#\s+\S", stripped):
                heading = stripped.lstrip("# ").strip()
            continue
        if stripped.lower().startswith("see also:") or stripped.startswith("!"):
            continue
        if stripped.startswith("- "):
            item = stripped[2:].strip()
            m = _ANCHOR.search(item)
            if m is None:
                statements.append(Statement(i, item, None))
            else:
                anchor = Anchor(
                    m.group("src"),
                    int(m.group("page")) if m.group("page") else None,
                    m.group("tag").lower(),
                )
                statements.append(Statement(i, item[: m.start()].strip(), anchor))
            continue
        unstructured.append((i, stripped))
    name = title if isinstance(title, str) and title else heading or path.rsplit("/", 1)[-1][:-3]
    return ParsedPage(path, front, name, tuple(statements), tuple(unstructured), body)


def render_page(
    *,
    title: str,
    sources: Sequence[tuple[str, str]],
    updated: str,
    statements: Sequence[tuple[str, Anchor]],
    embeds: Sequence[str] = (),
    see_also: Sequence[str] = (),
    kind: str = "topic",
) -> str:
    """The page as the harness writes it. `embeds` and `see_also` are rendered links."""
    lines = ["---", f"title: {title}", f"type: {kind}", "sources:"]
    lines += [f"  - {sid}@{digest}" for sid, digest in sources]
    lines += [f"updated: {updated}", "---", f"# {title}", ""]
    lines += [f"- {text} {anchor.render()}" for text, anchor in statements]
    lines.append("")
    for embed in embeds:
        lines += [embed, ""]
    if see_also:
        lines.append("See also: " + ", ".join(see_also))
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines) + "\n"
