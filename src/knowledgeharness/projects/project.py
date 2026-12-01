"""A project folder: `RECORD.md` (its header) and the items in typed sub-folders.

Items are read from `activities/`, `obligations/`, `decisions/`, `rulings/`, `milestones/`,
`budget/` and `risks/`. Other files (sources, status files, artifacts, the prose documents of the
scaffold) are the project's material, not items; they are never parsed or rewritten.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from knowledgeharness.projects.items import Item, ItemError, Problem, parse_item, write_atomic

RECORD = "RECORD.md"

ITEM_DIRS: dict[str, str] = {
    "activities": "activity",
    "obligations": "obligation",
    "decisions": "decision",
    "rulings": "ruling",
    "milestones": "milestone",
    "budget": "budget_line",
    "risks": "risk",
}

REQUIRED: dict[str, tuple[str, ...]] = {
    "project": ("id", "title", "stage", "verified"),
    "activity": ("id", "title", "date", "status"),
    "obligation": ("id", "title"),
    "decision": ("id", "decided"),
    "ruling": ("id", "date", "source"),
    "milestone": ("id", "title"),
    "budget_line": ("id", "title"),
    "risk": ("id", "title"),
}


class ProjectNotLoadable(ValueError):
    """The folder has no usable RECORD.md."""


def _missing(item: Item, kind: str) -> list[str]:
    return [k for k in REQUIRED[kind] if not item.fields.get(k)]


@dataclass(eq=False)
class Project:
    root: Path
    record: Item
    items: list[Item] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)

    @property
    def id(self) -> str:
        return self.record.id

    @property
    def title(self) -> str:
        return str(self.record.fields.get("title") or "")

    @property
    def stage(self) -> str:
        return str(self.record.fields.get("stage") or "")

    @property
    def verified(self) -> str:
        return str(self.record.fields.get("verified") or "")

    @property
    def priority(self) -> int | None:
        text = str(self.record.fields.get("priority") or "")
        return int(text) if text in ("1", "2", "3") else None

    def items_of(self, kind: str) -> list[Item]:
        return [i for i in self.items if i.kind == kind]

    def save(self, write: Callable[[Path, bytes], None] = write_atomic) -> list[str]:
        """Write the items that were edited, and only those. Returns their paths."""
        written: list[str] = []
        for item in [self.record, *self.items]:
            if item.changed:
                data = item.to_bytes()
                write(self.root / item.rel, data)
                item.original = data
                written.append(item.rel)
        return written


def load_project(root: Path) -> Project:
    root = Path(root)
    path = root / RECORD
    try:
        record = parse_item(path.read_bytes(), RECORD)
    except OSError as exc:
        raise ProjectNotLoadable(f"{root.name}: no {RECORD}") from exc
    except ItemError as exc:
        raise ProjectNotLoadable(f"{root.name}/{RECORD}:{exc.line} {exc.reason}") from exc
    if record.kind != "project" or not record.id:
        raise ProjectNotLoadable(f"{root.name}/{RECORD}: not a project record (kind and id)")
    project = Project(root, record)
    for key in _missing(record, "project"):
        project.problems.append(Problem(RECORD, 0, f"field {key!r} is empty"))
    priority = str(record.fields.get("priority") or "")
    if priority not in ("1", "2", "3", "unset", ""):
        project.problems.append(Problem(RECORD, 0, f"priority {priority!r} is not 1, 2 or 3"))
    for folder, kind in ITEM_DIRS.items():
        directory = root / folder
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.md")):
            rel = path.relative_to(root).as_posix()
            try:
                item = parse_item(path.read_bytes(), rel)
            except ItemError as exc:
                project.problems.append(Problem(rel, exc.line, exc.reason))
                continue
            if item.kind != kind:
                project.problems.append(
                    Problem(rel, 0, f"kind {item.kind!r} does not belong in {folder}/ ({kind})")
                )
                continue
            for key in _missing(item, kind):
                project.problems.append(Problem(rel, 0, f"field {key!r} is empty"))
            project.items.append(item)
    return project


def load_projects(projects_root: Path) -> tuple[list[Project], list[Problem]]:
    """Every project folder under `projects_root`, and the folders that could not be loaded."""
    root = Path(projects_root)
    projects: list[Project] = []
    problems: list[Problem] = []
    if not root.is_dir():
        return projects, problems
    for child in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        if not (child / RECORD).is_file():
            problems.append(Problem(child.name, 0, "NO RECORD.md"))
            continue
        try:
            projects.append(load_project(child))
        except ProjectNotLoadable as exc:
            problems.append(Problem(f"{child.name}/{RECORD}", 0, str(exc)))
    return projects, problems
