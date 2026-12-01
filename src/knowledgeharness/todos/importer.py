"""The importer for an existing setup's to-do files (KH-60, KH-63): once, reporting what it took
and what it could not parse. A file is copied byte for byte, never rewritten, so an import
followed by an export is identical; whether the file is already in canonical order is reported,
and the first write the store makes to it puts it there.

A file with no `prefix:` in its front matter (the existing tool's "legacy" files), a file that is
not a to-do list and a file that is not UTF-8 are listed as not parseable, with the reason. Prose
inside a section is listed with its file and line. The importer reconciles nothing and makes no
follow-up.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from knowledgeharness.todos.lint import ERROR, lint_list
from knowledgeharness.todos.listfile import LegacyList, ListFile, ListFormatError
from knowledgeharness.todos.store import STATE, TodoRefused, TodoStore, atomic_write


@dataclass(frozen=True)
class ImportedFile:
    path: str
    prefix: str
    counts: dict[str, int]
    canonical: bool
    lint_errors: int
    lint_warnings: int


@dataclass(frozen=True)
class NotParsed:
    path: str
    reason: str


@dataclass(frozen=True)
class UnparsedLine:
    path: str
    line_no: int
    text: str
    reason: str


@dataclass(frozen=True)
class AlreadyImported:
    path: str
    prefix: str


@dataclass
class ImportReport:
    files: list[ImportedFile] = field(default_factory=list)
    not_parsed: list[NotParsed] = field(default_factory=list)
    unparsed_lines: list[UnparsedLine] = field(default_factory=list)
    already_imported: list[AlreadyImported] = field(default_factory=list)

    def describe(self) -> str:
        out: list[str] = []
        for f in self.files:
            total = sum(f.counts.values())
            out.append(
                f"{f.prefix}: took {total} tasks ({f.counts['open']} open, {f.counts['gates']} "
                f"gates, {f.counts['closed']} closed) from {f.path}; {f.lint_errors} lint "
                f"errors, {f.lint_warnings} warnings; "
                f"{'canonical order' if f.canonical else 'not in canonical order (kept as it is)'}"
            )
        out += [
            f"{a.prefix}: already imported from {a.path}; nothing done"
            for a in self.already_imported
        ]
        out += [f"not parsed: {n.path}: {n.reason}" for n in self.not_parsed]
        out += [
            f"not parsed: {u.path} line {u.line_no}: {u.reason}: {u.text}"
            for u in self.unparsed_lines
        ]
        return "\n".join(out) + ("\n" if out else "")


def import_lists(store: TodoStore, paths: Sequence[Path | str]) -> ImportReport:
    report = ImportReport()
    store.folder.mkdir(parents=True, exist_ok=True)
    have = {lf.prefix: lf for lf in store.lists()}
    taken: set[str] = set()
    for raw in paths:
        path = Path(raw)
        try:
            data = path.read_bytes()
            text = data.decode("utf-8")
        except OSError as exc:
            report.not_parsed.append(NotParsed(str(path), f"cannot be read ({exc})"))
            continue
        except UnicodeDecodeError as exc:
            report.not_parsed.append(NotParsed(str(path), f"not valid UTF-8 ({exc.reason})"))
            continue
        try:
            parsed = ListFile.parse(text, path.name)
        except LegacyList:
            report.not_parsed.append(
                NotParsed(str(path), "legacy list: no prefix in its front matter")
            )
            continue
        except ListFormatError as exc:
            report.not_parsed.append(NotParsed(str(path), str(exc)))
            continue
        existing = have.get(parsed.prefix)
        if existing is not None:
            if (
                existing.render().encode("utf-8") == data
                or _stored_bytes(store, parsed.prefix) == data
            ):
                report.already_imported.append(AlreadyImported(str(path), parsed.prefix))
            else:
                report.not_parsed.append(
                    NotParsed(
                        str(path),
                        f"prefix {parsed.prefix} is already in the store from another file",
                    )
                )
            continue
        if parsed.prefix in taken:
            report.not_parsed.append(
                NotParsed(str(path), f"prefix {parsed.prefix} appears twice in this import")
            )
            continue
        taken.add(parsed.prefix)
        dest = store.folder / path.name
        if dest.exists():
            report.not_parsed.append(
                NotParsed(str(path), f"{dest.name} already exists in the store")
            )
            continue
        atomic_write(dest, data)
        found = lint_list(parsed, store.today())
        sections = parsed.sections()
        report.files.append(
            ImportedFile(
                str(path),
                parsed.prefix,
                {k: len(v) for k, v in sections.items()},
                parsed.render() == text,
                sum(1 for f in found if f.level == ERROR),
                sum(1 for f in found if f.level != ERROR),
            )
        )
        for p in parsed.prose:
            report.unparsed_lines.append(
                UnparsedLine(str(path), p.line_no, p.text, "not a task line")
            )
        for t in parsed.tasks:
            for problem in t.problems:
                report.unparsed_lines.append(
                    UnparsedLine(str(path), t.line_no, t.action, problem.partition(": ")[0])
                )
    if report.files:
        _baseline(store)
    return report


def _stored_bytes(store: TodoStore, prefix: str) -> bytes | None:
    for path in sorted(store.folder.glob("*.md")):
        try:
            if ListFile.parse(path.read_bytes().decode("utf-8"), path.name).prefix == prefix:
                return path.read_bytes()
        except (ListFormatError, UnicodeDecodeError):
            continue
    return None


def _baseline(store: TodoStore) -> None:
    """Record every list's statuses as they are, so a later hand edit is read against them. Does
    not touch a list and does not reconcile."""
    import json

    state = store._read_state()
    last = dict(state.get("last", {}))
    for lf in store.lists():
        last.update({t.id: t.status for t in lf.tasks if t.id})
    state["last"] = last
    state.setdefault("retired", [])
    atomic_write(
        store.folder / STATE, (json.dumps(state, indent=1, sort_keys=True) + "\n").encode("utf-8")
    )


def export_list(store: TodoStore, prefix: str, dest: Path | str) -> None:
    """Write a list out exactly as it is stored."""
    data = _stored_bytes(store, prefix)
    if data is None:
        raise TodoRefused("no-such-list", f"no list with prefix {prefix}")
    Path(dest).write_bytes(data)
