"""Where things live. The data root default is decision D14's: one folder beside the code."""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    """The source checkout this package runs from (src layout, editable install)."""
    return Path(__file__).resolve().parents[2]


def default_data_root() -> Path:
    """KH_DATA_ROOT if set, else `knowledge-harness-data` beside the repository folder."""
    env = os.environ.get("KH_DATA_ROOT")
    if env:
        return Path(env)
    return repo_root().parent / "knowledge-harness-data"


def fixtures_root() -> Path:
    return repo_root() / "fixtures"
