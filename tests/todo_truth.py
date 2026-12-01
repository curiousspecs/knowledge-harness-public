"""Scorer-side loader for the `todo-01` ground truth.

This is the only module that opens ``fixtures/todo-01/truth/``. It reads at test time, never
at import, and nothing under `src/` imports it.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from knowledgeharness.paths import fixtures_root


def _truth() -> dict[str, Any]:
    path = fixtures_root() / "todo-01" / "truth" / "TRUTH.json"
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def reference_date() -> date:
    return date.fromisoformat(str(_truth()["reference_date"]))


def counts() -> dict[str, int]:
    return dict(_truth()["counts"])


def plant(plant_id: str) -> dict[str, Any]:
    (found,) = [p for p in _truth()["plants"] if p["id"] == plant_id]
    return dict(found)


def plants_of_type(kind: str) -> list[dict[str, Any]]:
    return [dict(p) for p in _truth()["plants"] if p["type"] == kind]


def plant_count() -> int:
    return len(_truth()["plants"])


def clean(key: str) -> list[Any]:
    return list(_truth()["clean"][key])


def lint_errors_expected() -> list[tuple[str, str]]:
    return [(str(e["task"]), str(e["message"])) for e in _truth()["lint_errors_expected"]]


def fixture_path(*parts: str) -> Path:
    return fixtures_root() / "todo-01" / Path(*parts)
