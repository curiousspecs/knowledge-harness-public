"""Regenerate fixtures/HASHES.sha256: every file under fixtures/ except the manifest itself.

Entries are "<sha256>  ./<path>", sorted by path with forward slashes. Standard library only.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "HASHES.sha256"


def main() -> None:
    lines = []
    for path in sorted(
        p for p in ROOT.rglob("*") if p.is_file() and p != MANIFEST and "__pycache__" not in p.parts
    ):
        rel = path.relative_to(ROOT).as_posix()
        lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  ./{rel}")
    MANIFEST.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
