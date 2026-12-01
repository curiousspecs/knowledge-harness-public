"""Secret scan over every tracked file (threat model 3.9, I)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# Patterns are assembled from parts so this file does not match itself.
PATTERNS = {
    "private key block": re.compile("-----BEGIN " + r"[A-Z ]*PRIVATE KEY-----"),
    "AWS access key": re.compile(r"\b" + "AK" + r"IA[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(r"\b" + "gh" + r"[pousr]_[A-Za-z0-9]{36,}\b"),
    "Slack token": re.compile(r"\b" + "xo" + r"x[abpors]-[A-Za-z0-9-]{10,}\b"),
    "API secret key": re.compile(r"\b" + "sk" + r"-(?:ant-)?[A-Za-z0-9_-]{24,}\b"),
    "Google API key": re.compile(r"\b" + "AI" + r"za[0-9A-Za-z_-]{35}\b"),
    "bearer header": re.compile("Authorization: " + r"Bearer [A-Za-z0-9._-]{20,}"),
}


def _tracked() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True
    ).stdout
    return [REPO / p for p in out.decode().split("\0") if p]


def scan(paths: list[Path]) -> list[str]:
    hits = []
    for path in paths:
        if not path.is_file():
            continue
        text = path.read_bytes().decode("utf-8", errors="replace")
        for name, pattern in PATTERNS.items():
            if pattern.search(text):
                hits.append(f"{path.relative_to(REPO)}: {name}")
    return hits


def test_scanner_catches_a_planted_secret(tmp_path: Path) -> None:
    plant = REPO / ".secret-scan-plant.tmp"
    try:
        plant.write_text("token = " + "gh" + "p_" + "a" * 36 + "\n")
        assert scan([plant]) != []
    finally:
        plant.unlink()


def test_no_secrets_in_tracked_files() -> None:
    assert scan(_tracked()) == []
