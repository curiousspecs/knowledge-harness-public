"""T-KH-28 (KH-28): an attended activity is UNHARVESTED until each harvest track has an artifact
that exists or a recorded "none, because"."""

from __future__ import annotations

from pathlib import Path

from helpers import report
from helpers_projects import project_dir

from knowledgeharness.projects.harvest import harvest_report
from knowledgeharness.projects.project import load_project
from knowledgeharness.scoring import Rate


def test_the_plant_is_unharvested_and_the_clean_negatives_are_quiet(tmp_path: Path) -> None:
    rows = {r.item_id: r for r in harvest_report(load_project(project_dir(tmp_path)))}

    plant = rows["ACT-002"]
    assert plant.state == "UNHARVESTED"
    assert {t.name: t.state for t in plant.tracks} == {
        "notes": "UNHARVESTED",  # empty
        "contacts": "HARVESTED",
        "follow-up paper": "UNHARVESTED",  # named, but not on disk
    }
    # clean negatives
    assert rows["ACT-001"].state == "HARVESTED"
    assert {t.name: t.state for t in rows["ACT-001"].tracks}["contacts"] == "NONE-RECORDED"
    assert rows["ACT-003"].state == "PLANNED"  # planned, not attended: empty tracks not reported

    unharvested = [r.item_id for r in rows.values() if r.state == "UNHARVESTED"]
    report("T-KH-28 plant reported", Rate(int("ACT-002" in unharvested), 1))
    quiet = 2 - len({"ACT-001", "ACT-003"} & set(unharvested))
    report("T-KH-28 clean activities quiet", Rate(quiet, 2))
    assert unharvested == ["ACT-002"]


def test_an_artifact_that_appears_on_disk_flips_the_track(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    (root / "artifacts" / "panel-follow-up.md").write_text("draft\n", encoding="utf-8")
    plant = next(r for r in harvest_report(load_project(root)) if r.item_id == "ACT-002")
    assert {t.name: t.state for t in plant.tracks}["follow-up paper"] == "HARVESTED"
    assert plant.state == "UNHARVESTED"  # the empty notes track still holds it open


def test_none_because_needs_a_reason_and_a_path_cannot_leave_the_project(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    (root.parent / "outside.md").write_text("x\n", encoding="utf-8")
    path = root / "activities" / "2026-11-panel-Ångström.md"
    text = path.read_text(encoding="utf-8")
    text = text.replace("name: notes\n    after:\n", 'name: notes\n    after: "none-because:"\n')
    text = text.replace("artifacts/panel-follow-up.md", "../outside.md")
    path.write_text(text, encoding="utf-8")
    plant = next(r for r in harvest_report(load_project(root)) if r.item_id == "ACT-002")
    states = {t.name: t.state for t in plant.tracks}
    assert states["notes"] == "UNHARVESTED"  # "none-because:" with no reason is still empty
    assert states["follow-up paper"] == "UNHARVESTED"  # outside the project folder


def test_an_attended_activity_with_no_tracks_is_listed_not_called_harvested() -> None:
    from knowledgeharness.projects.harvest import harvest_item
    from knowledgeharness.projects.items import parse_item

    item = parse_item(
        b"---\nkind: activity\nid: ACT-7\ntitle: t\ndate: 2026-11-01\nstatus: attended\n---\n",
        "activities/a.md",
    )
    assert harvest_item(item, Path(".")).state == "NO-TRACKS"
