"""Content-addressed text blobs under `<data root>/blobs/<sha256>` (data model section 2)."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path


def put_blob(data_root: Path, text: str) -> str:
    data = text.encode("utf-8")
    digest = hashlib.sha256(data).hexdigest()
    path = Path(data_root) / "blobs" / digest
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
    return digest


def get_blob(data_root: Path, digest: str) -> str:
    return (Path(data_root) / "blobs" / digest).read_bytes().decode("utf-8")


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
