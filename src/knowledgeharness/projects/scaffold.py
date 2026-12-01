"""The project scaffold (PF): a new project gets, from one template, its record, decisions file,
sources list, bibliography, task list and draft file, and a row in the register.

One template replaces the three file conventions the owner's existing practice grew (docs/21
section 3.10): the files below are the whole set. The folder is built beside the final
name and renamed into place, so a refused or interrupted scaffold leaves no half project.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from knowledgeharness.projects.context import PfContext
from knowledgeharness.projects.items import parse_item
from knowledgeharness.projects.project import ITEM_DIRS, RECORD
from knowledgeharness.projects.register import RegisterResult, regenerate_register

DRAFTS = {
    "paper": "PAPER.md",
    "application": "APPLICATION.md",
    "presentation": "PRESENTATION_DRAFT.md",
    "course": "COURSE_DRAFT.md",
    "other": "DRAFT.md",
}
COMMON = ("RECORD.md", "DECISIONS.md", "SOURCES.md", "BIBLIOGRAPHY.md", "TASKS.md")
ACQUISITION = (
    "HELD, HELD-PHYSICALLY-ELSEWHERE, NEEDS-LOGIN, NEEDS-LIBRARY-CHECKOUT, NEEDS-DOWNLOAD, "
    "QUEUED-OCR, QUEUED-INGEST, ACQUISITION-ROUTED, NOT-YET-COMMISSIONED, NEEDS-OWNER, UNFINDABLE"
)
EXTRA_DIRS = ("artifacts", "sources", "status")


class ScaffoldRefused(ValueError):
    """The scaffold was refused; nothing was written."""


def template_files(deliverable: str) -> list[str]:
    """The files the template names for a project with this deliverable."""
    if deliverable not in DRAFTS:
        raise ScaffoldRefused(f"deliverable {deliverable!r} is not one of {sorted(DRAFTS)}")
    return [*COMMON, DRAFTS[deliverable]]


def _record(
    pid: str, title: str, priority: int, stage: str, verified: str, deliverable: str
) -> str:
    return (
        "---\nkind: project\n"
        f"id: {pid}\n"
        f"title: {_scalar(title)}\n"
        f"priority: {priority}\n"
        f"stage: {_scalar(stage)}\n"
        f"verified: {verified}\n"
        f"deliverable: {deliverable}\n"
        "---\n"
        f"# {title}\n\n"
        "## Where the material is\n"
        f"- Items: `{'/`, `'.join(ITEM_DIRS)}/`\n"
        "- Artifacts: `artifacts/`\n\n"
        "## Goal\n\n## Deadlines\n\n## Open questions\n"
    )


def _scalar(text: str) -> str:
    return (
        text
        if re.fullmatch(r"[A-Za-z0-9_./@+()-][A-Za-z0-9_./@+() -]*", text)
        else json.dumps(text, ensure_ascii=False)
    )


def _documents(title: str, deliverable: str) -> dict[str, str]:
    draft = DRAFTS[deliverable]
    docs = {
        "DECISIONS.md": (
            f"# Decisions: {title}\n\n"
            'One entry per decision: what was decided, the reasoning, and "Revisit if".\n'
            "A decision to raise on a date is also an item under `decisions/` with `revisit_on`.\n"
        ),
        "SOURCES.md": (
            f"# Sources: {title}\n\nSources held, and sources needed, with the reason for each.\n"
        ),
        "BIBLIOGRAPHY.md": (
            f"# Bibliography: {title}\n\nAcquisition status, one of: {ACQUISITION}.\n"
        ),
        "TASKS.md": (
            f'# Tasks: {title}\n\nOpen work for this project. Each task has a date or "undated".\n'
        ),
        draft: (
            f"# {title}\n\n"
            "| Date | Change | By |\n| :-- | :-- | :-- |\n\n"
            "Flags in the text: [Q] question, [CITE?] citation needed, [GAP] missing material,\n"
            "[EDITOR] for the editor.\n"
        ),
    }
    return docs


def _missing(project_dir: Path, names: list[str]) -> list[str]:
    return [n for n in names if not (project_dir / n).is_file()]


def missing_files(project_dir: Path) -> list[str]:
    """Template files that are not in the project folder (the draft file as RECORD.md names it)."""
    project_dir = Path(project_dir)
    deliverable = "paper"
    try:
        record = parse_item((project_dir / RECORD).read_bytes(), RECORD)
        deliverable = str(record.fields.get("deliverable") or "paper")
    except (OSError, ValueError):
        pass
    names = list(COMMON) if deliverable not in DRAFTS else template_files(deliverable)
    return _missing(project_dir, names)


@dataclass(frozen=True)
class Scaffolded:
    project_id: str
    path: Path
    files: list[str]
    register: RegisterResult


def _next_id(root: Path) -> str:
    taken = [
        int(m.group(1)) for p in root.glob("PRJ-*") if (m := re.fullmatch(r"PRJ-(\d+)", p.name))
    ]
    return f"PRJ-{max(taken, default=0) + 1:03d}"


def scaffold_project(
    ctx: PfContext,
    projects_root: Path,
    *,
    title: str,
    priority: int,
    deliverable: str,
    stage: str = "IDEA",
) -> Scaffolded:
    root = Path(projects_root)
    title = " ".join(title.split())
    if not title:
        raise ScaffoldRefused("a project needs a title")
    if priority not in (1, 2, 3):
        raise ScaffoldRefused(f"priority {priority!r} must be 1, 2 or 3")
    names = template_files(deliverable)
    root.mkdir(parents=True, exist_ok=True)
    pid = _next_id(root)
    final = root / pid
    building = root / f".{pid}.building"
    shutil.rmtree(building, ignore_errors=True)
    verified = ctx.today().isoformat()
    try:
        building.mkdir()
        for folder in (*ITEM_DIRS, *EXTRA_DIRS):
            (building / folder).mkdir()
        files = {"RECORD.md": _record(pid, title, priority, stage, verified, deliverable)}
        files.update(_documents(title, deliverable))
        for name in names:
            (building / name).write_text(files[name], encoding="utf-8", newline="\n")
        os.rename(building, final)
    except BaseException:
        shutil.rmtree(building, ignore_errors=True)
        raise
    return Scaffolded(pid, final, names, regenerate_register(ctx, root))
