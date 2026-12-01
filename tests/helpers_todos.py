"""Shared setup for the to-do and calendar tests (increment T): the `todo-01` inputs laid out
as a list folder, a store on the injected clock, and the fixture's reference date."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from knowledgeharness.clock import FixedClock
from knowledgeharness.fixtures import prepare_run
from knowledgeharness.reader import UnifiedReader
from knowledgeharness.reader.items import Window
from knowledgeharness.todos import TodoStore

FIXTURES_ROOT = Path(__file__).resolve().parents[1] / "fixtures"
TODAY = date(2026, 11, 16)  # the fixture's reference date, set by the injected clock
NOON = datetime(2026, 11, 16, 12, 0, 0, tzinfo=UTC)
WINDOW = Window(datetime(2026, 11, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC))
FX_LIST = "FX.md"


def fixture_inputs(tmp_path: Path) -> Path:
    """`<tmp>/run/input`: the fixture's inputs, copied by the runner (truth never comes along)."""
    run = tmp_path / "run"
    if not run.exists():
        prepare_run(FIXTURES_ROOT, "todo-01", run)
    return run / "input"


def original_bytes(tmp_path: Path) -> bytes:
    return (fixture_inputs(tmp_path) / FX_LIST).read_bytes()


def todo_folder(tmp_path: Path) -> Path:
    """A scratch folder holding a copy of the fixture's list, never a live list."""
    folder = tmp_path / "todos"
    if not folder.exists():
        folder.mkdir()
        shutil.copy(fixture_inputs(tmp_path) / FX_LIST, folder / FX_LIST)
    return folder


def make_store(
    tmp_path: Path, *, clock: FixedClock | None = None, actor: str = "owner", **kw: Any
) -> TodoStore:
    return TodoStore(todo_folder(tmp_path), clock=clock or FixedClock(NOON), actor=actor, **kw)


def list_text(folder: Path, name: str = FX_LIST) -> str:
    return (folder / name).read_text(encoding="utf-8")


def line_of(text: str, task_id: str) -> str:
    (found,) = [ln for ln in text.splitlines() if f"🆔 {task_id} " in ln + " "]
    return found


def write_calendar(path: Path, events: list[dict[str, Any]]) -> Path:
    path.write_text(json.dumps(events), encoding="utf-8")
    return path


def calendar_events(tmp_path: Path) -> list[dict[str, Any]]:
    loaded: list[dict[str, Any]] = json.loads(
        (fixture_inputs(tmp_path) / "calendar.json").read_text(encoding="utf-8")
    )
    return loaded


def open_reader(tmp_path: Path, clock: FixedClock | None = None) -> UnifiedReader:
    return UnifiedReader.open(tmp_path / "data", clock=clock or FixedClock(NOON), run_id="run-TEST")
