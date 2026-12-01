"""The project register (PF): one row per project, generated from every project's RECORD.md header.

The file is the harness's output. The sha256 of what it last wrote is recorded in
`projects.jsonl`; a register whose bytes differ from both the records and that record has been
edited by hand, so it is reported row by row and never overwritten (the owner can ask for
`replace_edited`). A register that equals what the harness last wrote but no longer matches the
records is simply outdated and is regenerated.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from knowledgeharness.projects.context import PfContext
from knowledgeharness.projects.items import write_atomic
from knowledgeharness.projects.project import Project, load_projects

REGISTER_NAME = "PROJECT_REGISTER.md"
STORE = "projects.jsonl"
HEADER = (
    "# Project register\n\n"
    "Generated from every RECORD.md header. Never edit a row here by hand.\n\n"
    "| ID | Project | Priority | Stage | Verified |\n"
    "| :-- | :-- | --: | :-- | :-- |\n"
)
COLUMNS = ("Project", "Priority", "Stage", "Verified")


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def _row(project: Project) -> list[str]:
    priority = str(project.priority) if project.priority else "unset"
    return [
        project.id,
        _cell(project.title),
        priority,
        _cell(project.stage),
        _cell(project.verified),
    ]


def render_register(projects: list[Project]) -> str:
    rows = sorted((_row(p) for p in projects), key=lambda r: r[0])
    return HEADER + "".join("| " + " | ".join(r) + " |\n" for r in rows)


def _parse_rows(text: str) -> dict[str, list[str]]:
    rows: dict[str, list[str]] = {}
    for line in text.splitlines():
        if not line.startswith("| ") or line.startswith(("| ID ", "| :--")):
            continue
        cells = [c.strip() for c in line.strip().strip("|").replace("\\|", "\x00").split("|")]
        cells = [c.replace("\x00", "|") for c in cells]
        if cells and cells[0]:
            rows[cells[0]] = cells
    return rows


def _differences(expected: str, current: str) -> list[str]:
    want, have = _parse_rows(expected), _parse_rows(current)
    out: list[str] = []
    for pid in sorted(set(want) | set(have)):
        if pid not in have:
            out.append(f"{pid}: not in the register")
        elif pid not in want:
            out.append(f"{pid}: in the register, no project record")
        else:
            for name, w, h in zip(COLUMNS, want[pid][1:], have[pid][1:], strict=False):
                if w != h:
                    out.append(f"{pid} {name}: register says {h}, RECORD.md says {w}")
    if not out and expected != current:
        out.append("register text outside the rows differs from the generated form")
    return out


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _edited(current_sha: str, last_sha: str | None) -> bool:
    """True unless the file is byte-for-byte what the harness itself last wrote."""
    return current_sha != last_sha


@dataclass(frozen=True)
class RegisterCheck:
    state: str  # absent, current, outdated, edited
    differences: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RegisterResult:
    state: str
    written: bool
    differences: list[str]
    path: Path


def _last_written(ctx: PfContext, root: Path) -> str | None:
    rows = [r for r in ctx.rows(STORE, "register_generated") if r["root"] == root.as_posix()]
    return str(rows[-1]["sha256"]) if rows else None


def check_register(ctx: PfContext, root: Path, projects: list[Project]) -> RegisterCheck:
    root = Path(root)
    path = root / REGISTER_NAME
    if not path.is_file():
        return RegisterCheck("absent")
    data = path.read_bytes()
    expected = render_register(projects)
    current = data.decode("utf-8", errors="replace")
    if current == expected:
        return RegisterCheck("current")
    differences = _differences(expected, current)
    if _edited(_sha(data), _last_written(ctx, root)):
        return RegisterCheck("edited", differences)
    return RegisterCheck("outdated", differences)


def regenerate_register(
    ctx: PfContext, root: Path, *, replace_edited: bool = False
) -> RegisterResult:
    root = Path(root)
    projects, _problems = load_projects(root)
    check = check_register(ctx, root, projects)
    path = root / REGISTER_NAME
    if check.state == "current" or (check.state == "edited" and not replace_edited):
        return RegisterResult(check.state, False, check.differences, path)
    text = render_register(projects)
    root.mkdir(parents=True, exist_ok=True)
    write_atomic(path, text.encode("utf-8"))
    ctx.append(
        STORE,
        "PF",
        {
            "kind": "register_generated",
            "root": root.as_posix(),
            "sha256": _sha(text.encode("utf-8")),
            "projects": [p.id for p in projects],
        },
    )
    return RegisterResult(check.state, True, check.differences, path)
