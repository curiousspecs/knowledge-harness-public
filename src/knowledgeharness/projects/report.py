"""Reports (BR): the status report with its two lists, the standup and the weekly review.

A claim is VERIFIED only if its artifact was opened in this run; everything else is RELAYED. A
claim that contradicts a live ruling is blocked from both lists and the ruling is cited (KH-48).
A check that could not run is listed under Not checked; no section is left silently empty.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from knowledgeharness.ids import new_id
from knowledgeharness.projects.context import PfContext
from knowledgeharness.projects.deadlines import CalEvent, DeadlineCheck, check_deadlines
from knowledgeharness.projects.harvest import ActivityHarvest, harvest_report, on_disk
from knowledgeharness.projects.items import Problem
from knowledgeharness.projects.project import Project, load_projects
from knowledgeharness.projects.recurrence import Series, check_series
from knowledgeharness.projects.register import RegisterCheck, check_register
from knowledgeharness.projects.revisits import Revisit, check_revisits
from knowledgeharness.projects.rulings import RulingRegister
from knowledgeharness.projects.scaffold import missing_files

STALE_DAYS = 30  # a project record not verified for longer than this is stale
SEEN = "projects.jsonl"


# -- the status report ---------------------------------------------------------------------


@dataclass(frozen=True)
class Claim:
    n: int
    text: str
    artifact: str | None
    note: str = ""


@dataclass(frozen=True)
class StatusReport:
    project_id: str
    for_date: date
    source: str
    verified: list[Claim]
    relayed: list[Claim]
    blocked: list[Claim]
    opened: list[str]
    not_checked: list[str]
    text: str


def parse_claims(text: str) -> list[Claim]:
    claims = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[0].isdigit():
            claims.append(Claim(int(cells[0]), cells[1], cells[2] or None))
    return claims


def _artifact_opened(root: Path, artifact: str | None, opened: list[str]) -> bool:
    """Open the artifact. True only if there is a file at that path inside the project."""
    if not artifact or not on_disk(root, artifact):
        return False
    (Path(root) / artifact).read_bytes()
    opened.append(artifact)
    return True


def _line(c: Claim, suffix: str) -> str:
    return f"- claim {c.n}: {c.text} [{suffix}]"


def status_report(
    project: Project, claims_rel: str, *, today: date, rulings: RulingRegister | None
) -> StatusReport:
    claims = parse_claims((project.root / claims_rel).read_text(encoding="utf-8"))
    verified: list[Claim] = []
    relayed: list[Claim] = []
    blocked: list[Claim] = []
    opened: list[str] = []
    for claim in claims:
        if rulings is not None:
            verdict = rulings.check(claim.text, today)
            if not verdict.allowed:
                blocked.append(Claim(claim.n, claim.text, claim.artifact, verdict.reason))
                continue
        if _artifact_opened(project.root, claim.artifact, opened):
            verified.append(claim)
        else:
            why = "no artifact" if not claim.artifact else f"artifact not on disk: {claim.artifact}"
            relayed.append(Claim(claim.n, claim.text, claim.artifact, why))
    not_checked = (
        []
        if rulings is not None
        else ["claims not checked against rulings: no rulings register was supplied"]
    )
    text = (
        f"Status report: {project.id} {project.title} ({today.isoformat()})\n"
        f"Source: {claims_rel}\n"
        "Plain text. VERIFIED: the artifact was opened in this run. RELAYED: it was not.\n\n"
        "## VERIFIED\n"
        + ("\n".join(_line(c, f"{c.artifact}, opened") for c in verified) or "None.")
        + "\n\n## RELAYED\n"
        + ("\n".join(_line(c, c.note) for c in relayed) or "None.")
        + "\n\n## BLOCKED (contradicts a recorded ruling)\n"
        + ("\n".join(f"- claim {c.n}: {c.text} [{c.note}]" for c in blocked) or "None.")
        + "\n\n## Not checked\n"
        + ("\n".join(f"- {n}" for n in not_checked) or "- nothing: every claim was checked")
        + "\n"
    )
    return StatusReport(
        project.id, today, claims_rel, verified, relayed, blocked, opened, not_checked, text
    )


def write_report(ctx: PfContext, rep: StatusReport) -> Path:
    """Write the text once under `outbox/reports/` and record its two lists."""
    path = ctx.profile.path(
        "outbox", "reports", f"{rep.for_date.isoformat()}-status-{rep.project_id}.txt"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(rep.text)

    def rows(claims: list[Claim]) -> list[dict[str, object]]:
        return [{"n": c.n, "text": c.text, "artifact": c.artifact, "note": c.note} for c in claims]

    ctx.append(
        "reports.jsonl",
        "BR",
        {
            "kind": "status_report",
            "brf_id": new_id("brf", ctx.clock),
            "project_id": rep.project_id,
            "for_date": rep.for_date.isoformat(),
            "source": rep.source,
            "text_ref": path.relative_to(ctx.profile.data_root).as_posix(),
            "verified": rows(rep.verified),
            "relayed": rows(rep.relayed),
            "blocked": rows(rep.blocked),
            "opened": rep.opened,
            "not_checked": rep.not_checked,
        },
    )
    return path


# -- what changed since the last load ------------------------------------------------------


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _last_seen(ctx: PfContext, project_id: str) -> dict[str, str | None]:
    latest: dict[str, str | None] = {}
    for row in ctx.rows(SEEN, "project_item_seen"):
        if row["project"] == project_id:
            latest[str(row["path"])] = row["sha256"]
    return latest


def _current(project: Project) -> dict[str, tuple[str, str]]:
    return {i.rel: (_sha(i.to_bytes()), i.id) for i in [project.record, *project.items]}


def record_seen(ctx: PfContext, project: Project) -> int:
    """One `project_item_seen` record for each item that is new or changed since it was last
    recorded, and a record with no hash for each that has gone. Returns how many were written."""
    last = _last_seen(ctx, project.id)
    now = _current(project)
    written = 0
    for rel, (digest, item_id) in sorted(now.items()):
        if last.get(rel) != digest:
            ctx.append(
                SEEN,
                "PF",
                {
                    "kind": "project_item_seen",
                    "project": project.id,
                    "path": rel,
                    "sha256": digest,
                    "id": item_id,
                },
            )
            written += 1
    for rel, was in sorted(last.items()):
        if was is not None and rel not in now:
            ctx.append(
                SEEN,
                "PF",
                {
                    "kind": "project_item_seen",
                    "project": project.id,
                    "path": rel,
                    "sha256": None,
                    "id": None,
                },
            )
            written += 1
    return written


def movement(ctx: PfContext, project: Project) -> list[str]:
    last = _last_seen(ctx, project.id)
    if not last:
        return ["first load: no earlier record of this project's items"]
    now = _current(project)
    lines = []
    for rel, (digest, item_id) in sorted(now.items()):
        if rel not in last or last[rel] is None:
            lines.append(f"new: {rel} ({item_id})")
        elif last[rel] != digest:
            lines.append(f"changed: {rel} ({item_id})")
    for rel, was in sorted(last.items()):
        if was is not None and rel not in now:
            lines.append(f"removed: {rel}")
    return lines


# -- findings, standup and weekly review ---------------------------------------------------


@dataclass
class Findings:
    project_id: str
    title: str
    stage: str
    verified: str
    today: date
    age_days: int | None
    harvest: list[ActivityHarvest] = field(default_factory=list)
    series: list[Series] = field(default_factory=list)
    deadlines: DeadlineCheck = field(default_factory=DeadlineCheck)
    revisits: list[Revisit] = field(default_factory=list)
    register: RegisterCheck | None = None
    problems: list[Problem] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    blocked: list[Claim] = field(default_factory=list)
    not_checked: list[str] = field(default_factory=list)

    @property
    def stale(self) -> bool:
        return self.age_days is not None and self.age_days > STALE_DAYS

    def lines(self) -> list[str]:
        """Every finding, one per line, for `kh project check`."""
        out: list[str] = []
        for a in self.harvest:
            if a.state == "UNHARVESTED":
                bad = ", ".join(t.name for t in a.tracks if t.state == "UNHARVESTED")
                out.append(f"{a.item_id} UNHARVESTED: tracks {bad}")
            elif a.state == "NO-TRACKS":
                out.append(f"{a.item_id} NO-TRACKS: attended, no harvest tracks named")
        out += [f.describe() for f in self.deadlines.findings]
        for s in self.series:
            out += [f"{s.item_id} MISSED: {d.isoformat()}" for d in s.missed]
            out += [f"{s.item_id} RECURRENCE: {p}" for p in s.problems]
        for r in self.revisits:
            if r.state == "RAISED":
                out.append(f"{r.decision_id} REVISIT RAISED: {r.revisit_if} (on {r.revisit_on})")
            elif r.state == "FOR-REVIEW":
                out.append(f"{r.decision_id} REVISIT FOR REVIEW: {r.revisit_if} ({r.note})")
        out += [f"claim {c.n} BLOCKED: {c.text} [{c.note}]" for c in self.blocked]
        if self.register is not None and self.register.state in ("edited", "outdated"):
            detail = "; ".join(self.register.differences)
            out.append(f"register {self.register.state}: {detail}")
        out += [f"not parseable: {p}" for p in self.problems]
        out += [f"missing template file: {n}" for n in self.missing]
        if self.stale:
            out.append(f"{self.project_id} STALE: not verified for {self.age_days} days")
        return out


def project_findings(
    ctx: PfContext,
    project: Project,
    *,
    projects_root: Path,
    today: date,
    calendar: Callable[[], list[CalEvent]] | None,
    rulings: RulingRegister | None,
    claims: str | None = None,
) -> Findings:
    try:
        age = (today - date.fromisoformat(project.verified)).days
    except ValueError:
        age = None
    found = Findings(project.id, project.title, project.stage, project.verified, today, age)
    found.harvest = harvest_report(project)
    found.series = [s for i in project.items_of("obligation") if (s := check_series(i, today))]
    found.revisits = check_revisits(project, today)
    found.problems = list(project.problems)
    found.missing = missing_files(project.root)
    if calendar is None:
        found.not_checked.append("deadlines against the calendar: no calendar source was given")
    else:
        found.deadlines = check_deadlines(project, calendar)
        if found.deadlines.not_checked:
            found.not_checked.append(
                f"deadlines against the calendar: {found.deadlines.not_checked}"
            )
    projects, _problems = load_projects(projects_root)
    found.register = check_register(ctx, projects_root, projects)
    if claims is None:
        found.not_checked.append("status claims: no claims file was given")
    else:
        rep = status_report(project, claims, today=today, rulings=rulings)
        found.blocked = rep.blocked
        found.not_checked += rep.not_checked
    return found


def _bullets(lines: list[str], none: str = "None.") -> str:
    return "\n".join(f"- {x}" for x in lines) if lines else none


def _open_loops(f: Findings) -> list[str]:
    out = []
    for a in f.harvest:
        if a.state == "UNHARVESTED":
            bad = ", ".join(t.name for t in a.tracks if t.state == "UNHARVESTED")
            out.append(f"{a.item_id} {a.title}: unharvested tracks: {bad}")
    out += [d.describe() for d in f.deadlines.findings]
    for r in f.revisits:
        if r.state == "RAISED":
            out.append(f"{r.decision_id} revisit raised since {r.revisit_on}: {r.revisit_if}")
        elif r.state == "FOR-REVIEW":
            out.append(f"{r.decision_id} revisit for review ({r.note}): {r.revisit_if}")
    return out


def _missed(f: Findings) -> list[str]:
    return [f"{s.item_id} {s.title}: missed {d.isoformat()}" for s in f.series for d in s.missed]


def _blockers(f: Findings) -> list[str]:
    out = [f"claim {c.n}: {c.text} [{c.note}]" for c in f.blocked]
    if f.register is not None and f.register.state in ("edited", "outdated"):
        state = "edited by hand and not overwritten" if f.register.state == "edited" else "outdated"
        out.append(f"project register {state}: " + "; ".join(f.register.differences))
    out += [f"not parseable: {p}" for p in f.problems]
    out += [f"missing template file: {n}" for n in f.missing]
    return out


def _not_checked(f: Findings) -> str:
    if f.not_checked:
        return _bullets(f.not_checked)
    return "all checks ran: calendar read, rulings consulted."


def standup_report(f: Findings) -> str:
    due_today = [f"{s.item_id} {s.title} ({s.rule_text})" for s in f.series if s.due_today]
    status = f"{f.project_id} {f.title}: stage {f.stage}, verified {f.verified}"
    if f.age_days is not None:
        status += f" ({f.age_days} days ago)"
    return (
        f"Standup for {f.today.isoformat()}\nPlain text.\n"
        f"\n## Status\n- {status}\n"
        f"\n## Due today\n{_bullets(due_today)}\n"
        f"\n## Open loops\n{_bullets(_open_loops(f))}\n"
        f"\n## Unkept commitments\n{_bullets(_missed(f))}\n"
        f"\n## Blockers\n{_bullets(_blockers(f))}\n"
        f"\n## Not checked\n{_not_checked(f)}\n"
    )


def weekly_review(f: Findings, moves: list[str]) -> str:
    stale = (
        [f"{f.project_id} not verified for {f.age_days} days (verified {f.verified})"]
        if f.stale
        else []
    )
    decisions = [
        f"{r.decision_id}: {r.revisit_if} ({r.note})" for r in f.revisits if r.state != "PENDING"
    ]
    if f.register is not None and f.register.state == "edited":
        decisions.append("project register was edited by hand: keep the edit or regenerate it")
    return (
        f"Weekly review for the week to {f.today.isoformat()}\nPlain text.\n"
        f"\n## Movement\n{_bullets(moves)}\n"
        f"\n## Stale\n{_bullets(stale)}\n"
        f"\n## Open loops\n{_bullets(_open_loops(f))}\n"
        f"\n## Broken commitments\n{_bullets(_missed(f))}\n"
        f"\n## Decisions required\n{_bullets(decisions)}\n"
        f"\n## Not checked\n{_not_checked(f)}\n"
    )
