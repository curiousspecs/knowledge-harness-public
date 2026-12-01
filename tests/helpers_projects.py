"""Shared setup for the project tests (increment 6): the project-files fixture laid out as a
projects root, a context on the injected clock, and the fixture's reference date."""

from __future__ import annotations

import shutil
from datetime import UTC, date, datetime
from pathlib import Path

from helpers import make_profile

from knowledgeharness.clock import FixedClock
from knowledgeharness.fixtures import prepare_run
from knowledgeharness.projects.context import PfContext
from knowledgeharness.runtime.profile import InstallationProfile

FIXTURES_ROOT = Path(__file__).resolve().parents[1] / "fixtures"
TODAY = date(2026, 11, 16)  # the fixture's reference date, set by the injected clock
NOON = datetime(2026, 11, 16, 12, 0, 0, tzinfo=UTC)


def fixture_projects_root(tmp_path: Path) -> Path:
    """`<tmp>/projects/PRJ-001/...` with `PROJECT_REGISTER.md` at the projects root.

    The fixture keeps the register beside the project's record; the harness keeps one register
    over every project, so the test moves it up one level (see the pull request, Assumed)."""
    root = tmp_path / "projects"
    if root.exists():  # one copy per test: later calls see the edits earlier ones made
        return root
    run = prepare_run(FIXTURES_ROOT, "project-01", tmp_path / "run")
    root.mkdir()
    shutil.copytree(run / "input", root / "PRJ-001")
    shutil.move(str(root / "PRJ-001" / "PROJECT_REGISTER.md"), str(root / "PROJECT_REGISTER.md"))
    return root


def project_dir(tmp_path: Path) -> Path:
    return fixture_projects_root(tmp_path) / "PRJ-001"


def make_ctx(
    tmp_path: Path, clock: FixedClock | None = None, profile: InstallationProfile | None = None
) -> PfContext:
    clock = clock or FixedClock(NOON)
    profile = profile or make_profile(tmp_path)
    return PfContext.start(profile, clock, "test")
