"""One list file: front matter, a title, a rules line, then `## Open`, `## Gates`, `## Closed`.

Parsing keeps everything that is not a task (the header lines verbatim, prose, sections it does
not know) so that nothing is lost on a write; rendering is canonical: Open and Gates sorted by due
(or follow-up) date, then priority, then id; Closed newest first; LF or CRLF as found.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from knowledgeharness.todos.grammar import (
    DEFAULT_RANK,
    PRIORITY_RANK,
    Task,
    parse_task_line,
    render_task,
)

SECTION_NAMES = {"Open": "open", "Gates": "gates", "Closed": "closed"}
HEADERS = {v: k for k, v in SECTION_NAMES.items()}
RULES_LINE = "Rules: [[SPEC]]. Written only by the to-do tool; the owner ticks."
_HEADER = re.compile(r"^## (.+?)\s*$")
_PREFIX = re.compile(r"^prefix:\s*(\S+)\s*$")


class ListFormatError(ValueError):
    """The text is not a to-do list."""


class LegacyList(ListFormatError):
    """A list file with no `prefix:` in its front matter: never parsed, never written."""


@dataclass(frozen=True)
class Prose:
    section: str  # the section it was found under, lower case
    text: str
    line_no: int


@dataclass
class ListFile:
    name: str
    prefix: str
    head: list[str]
    tasks: list[Task] = field(default_factory=list)
    prose: list[Prose] = field(default_factory=list)
    other_sections: list[str] = field(default_factory=list)  # headers not Open, Gates, Closed
    eol: str = "\n"
    final_newline: bool = True

    # -- reading -------------------------------------------------------------------------

    @classmethod
    def parse(cls, text: str, name: str = "") -> ListFile:
        eol = "\r\n" if "\r\n" in text else "\n"
        final_newline = text.endswith("\n")
        lines = text.split(eol)
        if final_newline:
            lines.pop()
        if not lines or lines[0].strip() != "---":
            raise ListFormatError(f"{name or 'text'}: not a to-do list (no front matter)")
        try:
            end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
        except StopIteration:
            raise ListFormatError(f"{name or 'text'}: front matter is not closed") from None
        prefix = next((m.group(1) for ln in lines[1:end] if (m := _PREFIX.match(ln))), None)
        if prefix is None:
            raise LegacyList(f"{name or 'text'}: legacy list, no prefix in front matter")
        first = next((i for i, ln in enumerate(lines) if _HEADER.match(ln)), None)
        if first is None:
            raise ListFormatError(f"{name or 'text'}: no sections (## Open, ## Gates, ## Closed)")
        parsed = cls(name, prefix, lines[:first], eol=eol, final_newline=final_newline)
        section = ""
        for no, line in enumerate(lines[first:], start=first + 1):
            h = _HEADER.match(line)
            if h:
                section = SECTION_NAMES.get(h.group(1), h.group(1))
                if h.group(1) not in SECTION_NAMES:
                    parsed.other_sections.append(h.group(1))
                continue
            if not line.strip():
                continue
            task = parse_task_line(line, no)
            if task is None:
                parsed.prose.append(Prose(section, line, no))
            else:
                task.where = section
                parsed.tasks.append(task)
        return parsed

    # -- shape -------------------------------------------------------------------------

    def sections(self) -> dict[str, list[Task]]:
        """Tasks by the section they belong in, each in canonical order."""
        out: dict[str, list[Task]] = {"open": [], "gates": [], "closed": []}
        for t in self.tasks:
            if t.where in self.other_sections:
                continue
            out[t.section].append(t)
        for key in ("open", "gates"):
            out[key].sort(key=_open_key)
        out["closed"].sort(key=_closed_key)
        return out

    def by_id(self) -> dict[str, Task]:
        return {t.id: t for t in self.tasks if t.id}

    # -- writing -----------------------------------------------------------------------

    def render(self) -> str:
        lines = list(self.head)
        sections = self.sections()
        blocks: list[list[str]] = []
        for key in ("open", "gates", "closed"):
            body = [render_task(t) for t in sections[key]]
            body += [p.text for p in self.prose if p.section == key]
            blocks.append([f"## {HEADERS[key]}", *(["", *body] if body else [])])
        for header in self.other_sections:
            body = [render_task(t) for t in self.tasks if t.where == header]
            body += [p.text for p in self.prose if p.section == header]
            blocks.append([f"## {header}", *(["", *body] if body else [])])
        for i, block in enumerate(blocks):
            lines += block
            if i < len(blocks) - 1:
                lines.append("")
        text = self.eol.join(lines)
        return text + self.eol if self.final_newline else text

    def is_canonical(self, original: str) -> bool:
        return self.render() == original


def _open_key(t: Task) -> tuple[str, int, str]:
    return (
        t.due or t.followup or "9999-99-99",
        PRIORITY_RANK.get(t.priority or "", DEFAULT_RANK),
        t.id,
    )


def _closed_key(t: Task) -> tuple[str, str]:
    # newest first: sort the date descending by inverting its characters
    when = t.done or t.cancelled or ""
    return ("".join(chr(0x10FFFF - ord(c)) for c in when), t.id)


def new_list_text(prefix: str, organ: str = "") -> str:
    """The text of an empty list for `prefix`."""
    return (
        f"---\ntags: [todo]\norgan: {organ or prefix.lower()}\nprefix: {prefix}\n---\n"
        f"# To Do — {organ or prefix}\n\n{RULES_LINE}\n\n## Open\n\n## Gates\n\n## Closed\n"
    )
