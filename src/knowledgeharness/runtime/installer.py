"""`kh schedule install`: what to register with the operating system's scheduler (Task Scheduler on
Windows, cron elsewhere) so that `kh schedule run-due` runs every minute. The harness's own job
table decides what actually runs; the OS entry only wakes it. `install_plan` builds the entry;
applying it changes the machine and is separate (`kh schedule install --apply`)."""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class InstallPlan:
    platform: str  # "windows" or "posix"
    argv: tuple[str, ...]  # the command that registers it
    entry: str  # the line it registers
    stdin: str | None = None  # text the command reads, if any


def install_plan(platform: str, profile_path: Path, *, python: str) -> InstallPlan:
    if platform == "win32":
        run = f'"{python}" -m knowledgeharness --profile "{profile_path}" schedule run-due'
        argv = (
            "schtasks", "/Create", "/F", "/SC", "MINUTE", "/MO", "1",
            "/TN", "KnowledgeHarness", "/TR", run,
        )  # fmt: skip
        return InstallPlan("windows", argv, run)
    entry = (
        f"* * * * * {shlex.quote(python)} -m knowledgeharness "
        f"--profile {shlex.quote(profile_path.as_posix())} schedule run-due"
    )
    return InstallPlan("posix", ("crontab", "-"), entry, entry + "\n")


def apply_plan(plan: InstallPlan) -> str:
    """Register the entry. Changes the machine; not exercised by the test suite."""
    import subprocess

    if plan.platform == "windows":
        subprocess.run(plan.argv, check=True)
        return "registered with Task Scheduler"
    listed = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    existing = listed.stdout if listed.returncode == 0 else ""
    if plan.entry in existing:
        return "already registered"
    body = existing + ("" if not existing or existing.endswith("\n") else "\n") + plan.entry + "\n"
    subprocess.run(["crontab", "-"], input=body, text=True, check=True)
    return "added to the user's crontab"
