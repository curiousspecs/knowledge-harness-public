"""Harvest tracks (KH-28): what an activity must produce afterwards.

An attended activity is UNHARVESTED until each of its tracks has an artifact that exists on disk
inside the project, or a recorded "none-because: <reason>". An activity that is only planned is
not reported, and one that has no tracks is listed as such rather than called harvested.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from knowledgeharness.projects.items import Item
from knowledgeharness.projects.project import Project

NONE_PREFIX = "none-because:"


@dataclass(frozen=True)
class TrackState:
    name: str
    after: str | None
    state: str  # HARVESTED, NONE-RECORDED, UNHARVESTED


@dataclass(frozen=True)
class ActivityHarvest:
    item_id: str
    title: str
    status: str
    state: str  # UNHARVESTED, HARVESTED, NO-TRACKS, PLANNED, or the activity's other status
    tracks: list[TrackState]


def on_disk(root: Path, rel: str) -> bool:
    """A file under `root`, named relative to it. A path that leaves the project does not count."""
    if not rel or Path(rel).is_absolute():
        return False
    base = Path(root).resolve()
    target = (base / rel).resolve()
    return target.is_relative_to(base) and target.is_file()


def _track_state(after: str | None, root: Path) -> str:
    text = (after or "").strip()
    if text.casefold().startswith(NONE_PREFIX):
        return "NONE-RECORDED" if text[len(NONE_PREFIX) :].strip() else "UNHARVESTED"
    return "HARVESTED" if on_disk(root, text) else "UNHARVESTED"


def harvest_item(item: Item, root: Path) -> ActivityHarvest:
    status = str(item.fields.get("status") or "")
    raw = item.fields.get("tracks")
    entries = [e for e in raw if isinstance(e, dict)] if isinstance(raw, list) else []
    tracks = [
        TrackState(
            str(e.get("name") or "?"),
            e.get("after"),
            _track_state(e.get("after"), root),
        )
        for e in entries
    ]
    if status != "attended":
        state = "PLANNED" if status == "planned" else status.upper() or "UNKNOWN"
    elif not tracks:
        state = "NO-TRACKS"
    elif any(t.state == "UNHARVESTED" for t in tracks):
        state = "UNHARVESTED"
    else:
        state = "HARVESTED"
    return ActivityHarvest(item.id, str(item.fields.get("title") or ""), status, state, tracks)


def harvest_report(project: Project) -> list[ActivityHarvest]:
    return [harvest_item(i, project.root) for i in project.items_of("activity")]
