"""The to-do line grammar (docs/21 section 3.17).

    - [S] <action> @key:value... #tag... 🆔 <ID> ⛔ <deps> <priority> 🔁 <rule> ➕ <created>
          🛫 <start> ⏳ <followup> 📅 <due> ✅ <done> ❌ <cancelled>

Status: `[ ]` open, `[/]` in progress, `[x]` done, `[-]` cancelled. A line is parsed without
raising: whatever is wrong with it is recorded on the task as `problems` ("<code>: <text>") and the
lint turns each into a finding. Render writes the canonical form, so a canonical line round-trips
byte for byte.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

OPEN, PROGRESS, DONE, CANCELLED = " ", "/", "x", "-"
STATUSES = (OPEN, PROGRESS, DONE, CANCELLED)
OPEN_STATUSES = (OPEN, PROGRESS)
CLOSED_STATUSES = (DONE, CANCELLED)

KNOWN_FIELDS = (
    "src", "holder", "guess", "undated", "contact", "loc", "cost", "deliverable", "cal", "ref",
    "checked", "evidence", "by",
)  # fmt: skip
DEFAULT_TAGS = (
    "expires", "people", "decision", "trip", "visa", "fdf", "course", "writing", "reading", "pd",
    "admin", "health", "research",
)  # fmt: skip
DEFAULT_SRC_KINDS = ("cal", "mail", "file", "talk", "gate", "moved", "owner", "legacy", "recur")
# Kinds that stand for the owner's own say-so: several tasks may carry one.
SHARED_SRC_KINDS = ("talk", "owner", "legacy")

PRIORITY_EMOJI = {
    "highest": "🔺",
    "high": "⏫",
    "medium": "🔼",
    "low": "🔽",
    "lowest": "⏬",
}
_PRIORITY_OF = {v: k for k, v in PRIORITY_EMOJI.items()}
PRIORITY_RANK = {"highest": 0, "high": 1, "medium": 2, "low": 3, "lowest": 4}
DEFAULT_RANK = PRIORITY_RANK["medium"]  # a task with no priority sorts as medium

DATE_MARKERS = {"➕": "created", "🛫": "start", "⏳": "followup", "📅": "due", "✅": "done",
                "❌": "cancelled"}  # fmt: skip
_MARKERS = {"🆔", "⛔", "🔁", *DATE_MARKERS, *PRIORITY_EMOJI.values()}

# First words of an action: an imperative verb. Not in the list is a warning, never an error.
VERBS = frozenset(
    """
    add align analyse analyze announce answer apply approve arrange ask assemble assess
    attend audit back backup book brief build buy calculate call cancel catalogue chase
    check choose clean clear close collect combine compare compile complete compose confirm
    contact convert copy count create cut decide defer delete deliver describe design detail
    determine develop discuss document download draft edit email enter establish estimate
    evaluate examine export extract fetch file fill find finish fix follow forward gather
    generate get give hand identify import index inspect install interview invite itemise
    itemize join keep label list load locate log look mail make map mark match measure meet
    merge move name note notify obtain open order organise organize outline pack pay
    photograph pick plan post prepare print process produce propose publish pull push put
    query read reconcile record redo reference register reject remove rename renew reorder
    reply report request research reserve reset resolve respond restore review revise
    rewrite ring save scan schedule score search select send set shelve sign sort split
    start submit summarise summarize survey sync tag take talk test thank track transcribe
    translate transfer tidy trim type update upload use verify view visit watch write
    """.split()  # noqa: SIM905 - one word list, kept readable
)

_ID = re.compile(r"^([A-Z][A-Z0-9]{1,4})-(G?)(\d{3,})$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_QUOTED_KIND = re.compile(r'^[A-Za-z][\w-]*:"[^"]*"$')
_FIELD = re.compile(r"^@([A-Za-z_][A-Za-z0-9_-]*)(?::(.*))?$", re.S)
_WORD = re.compile(r"\w+")


def split_id(task_id: str) -> tuple[str, bool, int] | None:
    """(prefix, is gate, number) of a well-formed id, else None."""
    m = _ID.match(task_id)
    return (m.group(1), m.group(2) == "G", int(m.group(3))) if m else None


def valid_date(text: str | None) -> bool:
    if text is None or not _DATE.match(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


@dataclass
class Task:
    status: str
    action: str
    fields: list[tuple[str, str]] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    id: str = ""
    deps: list[str] = field(default_factory=list)
    priority: str | None = None
    created: str | None = None
    start: str | None = None
    followup: str | None = None
    due: str | None = None
    done: str | None = None
    cancelled: str | None = None
    recur: str | None = None
    problems: list[str] = field(default_factory=list)
    line_no: int = 0
    where: str = ""  # the section the line was found under, lower case

    def field_value(self, key: str) -> str | None:
        for k, v in self.fields:
            if k == key:
                return v
        return None

    def field(self, key: str) -> str | None:
        return self.field_value(key)

    def set_field(self, key: str, value: str) -> None:
        for i, (k, _v) in enumerate(self.fields):
            if k == key:
                self.fields[i] = (key, value)
                return
        self.fields.append((key, value))

    def drop_field(self, key: str) -> None:
        self.fields = [(k, v) for k, v in self.fields if k != key]

    @property
    def is_gate(self) -> bool:
        parts = split_id(self.id)
        return bool(parts and parts[1])

    @property
    def is_open(self) -> bool:
        return self.status in OPEN_STATUSES

    @property
    def is_closed(self) -> bool:
        return self.status in CLOSED_STATUSES

    @property
    def section(self) -> str:
        """The section this task belongs in: open, gates or closed."""
        if self.is_closed:
            return "closed"
        return "gates" if self.is_gate else "open"

    def copy(self) -> Task:
        return Task(
            self.status, self.action, list(self.fields), list(self.tags), self.id, list(self.deps),
            self.priority, self.created, self.start, self.followup, self.due, self.done,
            self.cancelled, self.recur, list(self.problems), self.line_no, self.where,
        )  # fmt: skip


def _tokens(body: str) -> tuple[list[str], bool]:
    """Split on spaces outside double quotes. The flag says a quote was left open."""
    out: list[str] = []
    cur: list[str] = []
    quoted = False
    for ch in body:
        if ch == '"':
            quoted = not quoted
            cur.append(ch)
        elif ch.isspace() and not quoted:
            if cur:
                out.append("".join(cur))
                cur = []
        else:
            cur.append(ch)
    if cur:
        out.append("".join(cur))
    return out, quoted


def _is_marker(tok: str) -> bool:
    return tok in _MARKERS or (tok.startswith("@") and len(tok) > 1)


def _is_tag(tok: str) -> bool:
    return tok.startswith("#") and len(tok) > 1


def _check_value(key: str, value: str, problems: list[str]) -> None:
    if '"' in value and not _QUOTED_KIND.match(value):
        problems.append(f"bad-quote: @{key} value has an inner double quote: {value}")


_LINE = re.compile(r"^- \[(.)\][ ]?(.*)$", re.S)


def parse_task_line(line: str, line_no: int = 0) -> Task | None:
    """The task a checkbox line holds, or None if it is not a checkbox line."""
    m = _LINE.match(line)
    if not m:
        return None
    status, body = m.group(1), m.group(2)
    tokens, unbalanced = _tokens(body)
    problems: list[str] = []
    if status not in STATUSES:
        problems.append(f"bad-status: status [{status}] is not one of [ ] [/] [x] [-]")
    if unbalanced:
        problems.append("unbalanced-quote: a double quote is never closed")
    first = next((i for i, t in enumerate(tokens) if _is_marker(t)), len(tokens))
    tail_start = first
    while tail_start > 0 and _is_tag(tokens[tail_start - 1]):
        tail_start -= 1
    task = Task(status, " ".join(tokens[:tail_start]), problems=problems, line_no=line_no)
    _parse_tail(task, tokens[tail_start:])
    return task


def _take(tokens: list[str], i: int) -> tuple[str | None, int]:
    if i + 1 < len(tokens) and not _is_marker(tokens[i + 1]) and not _is_tag(tokens[i + 1]):
        return tokens[i + 1], i + 2
    return None, i + 1


def _parse_tail(task: Task, tokens: list[str]) -> None:
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        fm = _FIELD.match(tok) if tok.startswith("@") else None
        if fm:
            value = fm.group(2) or ""
            _check_value(fm.group(1), value, task.problems)
            task.fields.append((fm.group(1), value))
            i += 1
        elif _is_tag(tok):
            task.tags.append(tok[1:])
            i += 1
        elif tok == "🆔":
            value, i = _take(tokens, i)
            task.id = value or ""
            if value is None:
                task.problems.append("no-id: 🆔 has no id after it")
        elif tok == "⛔":
            value, i = _take(tokens, i)
            task.deps = [d for d in (value or "").split(",") if d]
        elif tok in _PRIORITY_OF:
            task.priority = _PRIORITY_OF[tok]
            i += 1
        elif tok == "🔁":
            j = i + 1
            words: list[str] = []
            while j < len(tokens) and not _is_marker(tokens[j]) and not _is_tag(tokens[j]):
                words.append(tokens[j])
                j += 1
            task.recur = " ".join(words)
            i = j
        elif tok in DATE_MARKERS:
            value, i = _take(tokens, i)
            setattr(task, DATE_MARKERS[tok], value or "")
        else:
            task.problems.append(f"stray-text: {tok!r} is not part of the line grammar")
            i += 1


def render_task(task: Task) -> str:
    """The canonical line for a task."""
    parts = [f"- [{task.status}]"]
    if task.action:
        parts.append(task.action)
    for k, v in task.fields:
        parts.append(f"@{k}:{v}" if v != "" else f"@{k}")
    parts += [f"#{t}" for t in task.tags]
    if task.id:
        parts.append(f"🆔 {task.id}")
    if task.deps:
        parts.append(f"⛔ {','.join(task.deps)}")
    if task.priority:
        parts.append(PRIORITY_EMOJI[task.priority])
    if task.recur is not None:
        parts.append(f"🔁 {task.recur}".rstrip())
    for emoji, attr in DATE_MARKERS.items():
        value = getattr(task, attr)
        if value is not None:
            parts.append(f"{emoji} {value}".rstrip())
    return " ".join(parts)


def words_of(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def word_jaccard(a: str, b: str) -> float:
    """Word-set Jaccard similarity of two action texts: lower-case words, stop words kept."""
    wa, wb = words_of(a), words_of(b)
    union = wa | wb
    return len(wa & wb) / len(union) if union else 0.0
