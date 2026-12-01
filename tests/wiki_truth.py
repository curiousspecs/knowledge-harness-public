"""Scorer-side loader for wiki-01's labels. The only module that opens its truth/ files."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from knowledgeharness.memory.checks import Finding
from knowledgeharness.paths import fixtures_root


@dataclass(frozen=True)
class Score:
    caught: list[str]
    missed: list[str]
    extras: list[Finding]


def load_truth() -> dict[str, Any]:
    path = fixtures_root() / "wiki-01" / "truth" / "TRUTH.json"
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _claims(plant: dict[str, Any], f: Finding) -> bool:
    if f.code not in plant["codes_any"]:
        return False
    pages = set(plant["pages"]) if "pages" in plant else {plant["page"]}
    got = {f.page} | ({f.other} if f.other else set())
    if "pages" in plant:
        if got != pages:
            return False
    elif plant["page"] not in got:
        return False
    if "statement" in plant and plant["statement"] != f.statement:
        return False
    return not ("target" in plant and plant["target"] != f.target)


def score(findings: list[Finding]) -> Score:
    truth = load_truth()
    caught, missed = [], []
    claimed: set[int] = set()
    for plant in truth["plants"]:
        hits = [i for i, f in enumerate(findings) if _claims(plant, f)]
        claimed.update(hits)
        (caught if hits else missed).append(plant["id"])
    extras = [f for i, f in enumerate(findings) if i not in claimed]
    return Score(caught, missed, extras)
