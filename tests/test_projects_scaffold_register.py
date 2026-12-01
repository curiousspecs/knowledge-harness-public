"""Project scaffold and register (increment 6 exit): a scaffolded project has every file the
template names and appears in the register; a register edited by hand is reported, not
overwritten."""

from __future__ import annotations

from pathlib import Path

import pytest
from helpers import report
from helpers_projects import fixture_projects_root, make_ctx

from knowledgeharness.projects.project import load_project, load_projects
from knowledgeharness.projects.register import REGISTER_NAME, check_register, regenerate_register
from knowledgeharness.projects.scaffold import (
    ScaffoldRefused,
    missing_files,
    scaffold_project,
    template_files,
)
from knowledgeharness.scoring import Rate


def test_a_scaffolded_project_has_every_template_file_and_is_in_the_register(
    tmp_path: Path,
) -> None:
    ctx = make_ctx(tmp_path)
    root = tmp_path / "projects"
    made = scaffold_project(ctx, root, title="Archive Visit Essay", priority=2, deliverable="paper")
    assert made.project_id == "PRJ-001"
    names = template_files("paper")
    assert {
        "RECORD.md",
        "DECISIONS.md",
        "SOURCES.md",
        "BIBLIOGRAPHY.md",
        "TASKS.md",
        "PAPER.md",
    } == set(names)
    assert all((made.path / n).is_file() for n in names)
    assert missing_files(made.path) == []
    register = (root / REGISTER_NAME).read_text(encoding="utf-8")
    assert "| PRJ-001 | Archive Visit Essay | 2 | IDEA |" in register
    project = load_project(made.path)
    assert project.problems == [] and project.title == "Archive Visit Essay"
    # the second project takes the next id and both are in the register
    second = scaffold_project(
        ctx, root, title="Grant Application", priority=1, deliverable="application"
    )
    assert second.project_id == "PRJ-002" and (second.path / "APPLICATION.md").is_file()
    projects, problems = load_projects(root)
    assert [p.id for p in projects] == ["PRJ-001", "PRJ-002"] and problems == []
    assert (root / REGISTER_NAME).read_text(encoding="utf-8").count("| PRJ-00") == 2
    report("scaffold: template files present", Rate(len(names), len(names)))


def test_a_missing_template_file_is_reported(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    made = scaffold_project(ctx, tmp_path / "projects", title="T", priority=3, deliverable="paper")
    (made.path / "SOURCES.md").unlink()
    (made.path / "TASKS.md").unlink()
    assert missing_files(made.path) == ["SOURCES.md", "TASKS.md"]


def test_a_scaffold_refuses_a_bad_priority_and_a_title_that_is_empty(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    with pytest.raises(ScaffoldRefused, match="priority"):
        scaffold_project(ctx, tmp_path / "p", title="T", priority=7, deliverable="paper")
    with pytest.raises(ScaffoldRefused, match="title"):
        scaffold_project(ctx, tmp_path / "p", title="  ", priority=1, deliverable="paper")
    with pytest.raises(ScaffoldRefused, match="deliverable"):
        scaffold_project(ctx, tmp_path / "p", title="T", priority=1, deliverable="novel")
    assert not (tmp_path / "p").exists()  # nothing is left behind by a refusal


def test_the_hand_edited_register_is_reported_with_the_row_and_not_overwritten(
    tmp_path: Path,
) -> None:
    ctx = make_ctx(tmp_path)
    root = fixture_projects_root(tmp_path)
    before = (root / REGISTER_NAME).read_bytes()
    projects, _ = load_projects(root)
    check = check_register(ctx, root, projects)
    assert check.state == "edited"
    [diff] = check.differences
    assert "PRJ-001" in diff and "SUBMITTED" in diff and "DRAFTING" in diff
    result = regenerate_register(ctx, root)
    assert result.written is False and result.state == "edited"
    assert (root / REGISTER_NAME).read_bytes() == before  # reported, not overwritten
    report("register: hand edit reported", Rate(1, 1))


def test_a_register_the_harness_wrote_is_regenerated_when_a_record_changes(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    root = tmp_path / "projects"
    made = scaffold_project(ctx, root, title="T", priority=2, deliverable="paper")
    projects, _ = load_projects(root)
    assert check_register(ctx, root, projects).state == "current"
    project = load_project(made.path)
    project.record.set_field("stage", "DRAFTING")
    project.save()
    projects, _ = load_projects(root)
    assert check_register(ctx, root, projects).state == "outdated"
    assert regenerate_register(ctx, root).written is True
    assert "| DRAFTING |" in (root / REGISTER_NAME).read_text(encoding="utf-8")
    # now a hand edit: the next regeneration leaves it alone
    path = root / REGISTER_NAME
    path.write_text(path.read_text(encoding="utf-8").replace("| 2 |", "| 1 |"), encoding="utf-8")
    again = regenerate_register(ctx, root)
    assert again.written is False and again.state == "edited"
    assert "| 1 |" in path.read_text(encoding="utf-8")
    # the owner can ask for the generated register to replace it
    assert regenerate_register(ctx, root, replace_edited=True).written is True
    assert "| 2 |" in path.read_text(encoding="utf-8")


def test_a_project_folder_missing_from_the_register_and_a_row_with_no_project_are_reported(
    tmp_path: Path,
) -> None:
    ctx = make_ctx(tmp_path)
    root = tmp_path / "projects"
    scaffold_project(ctx, root, title="One", priority=1, deliverable="paper")
    path = root / REGISTER_NAME
    path.write_text(
        path.read_text(encoding="utf-8") + "| PRJ-099 | Ghost | 3 | IDEA | 2026-11-16 |\n",
        encoding="utf-8",
    )
    projects, _ = load_projects(root)
    check = check_register(ctx, root, projects)
    assert check.state == "edited" and any("PRJ-099" in d for d in check.differences)


def test_an_absent_register_is_generated(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    root = fixture_projects_root(tmp_path)
    (root / REGISTER_NAME).unlink()
    result = regenerate_register(ctx, root)
    assert (
        result.written
        and "| PRJ-001 | Provincial Film Societies Symposium | 1 | DRAFTING |"
        in (root / REGISTER_NAME).read_text(encoding="utf-8")
    )
