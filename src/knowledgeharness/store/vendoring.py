"""The vendored record store: copy, provenance header, manifest and drift check.

`knowledgeharness.records` is a copy of lab-harness `src/labharness/records` at one
commit (decision D9, docs/23-shared-core.md option B). Each copied file starts with a
provenance header; the rest of the file is the source file with every occurrence of the
module name `labharness` replaced by `knowledgeharness`, and nothing else changed.

`VENDORED.json` beside the copy lists, for each file, the SHA-256 of the source file
and of the file as copied. `drift` undoes the header and the rename and compares with
the source hashes, and also compares each file as it stands with the hash it was copied
with, so an edit inside a vendored file is reported either way.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

SOURCE_REPOSITORY = "curiousspecs/lab-harness"
SOURCE_PATH = "src/labharness/records"
SOURCE_NAME = "labharness"
TARGET_NAME = "knowledgeharness"
MANIFEST = "VENDORED.json"
_IGNORED = {MANIFEST, "__pycache__"}


def vendored_dir() -> Path:
    """The folder that holds the vendored copy."""
    return Path(__file__).resolve().parents[1] / "records"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def header(name: str, commit: str) -> bytes:
    """The provenance header put at the top of the vendored file `name`."""
    lines = [
        f"# Vendored from {SOURCE_REPOSITORY}, file {SOURCE_PATH}/{name},",
        f"# at commit {commit}.",
        f"# Byte for byte except that the module name {SOURCE_NAME} reads {TARGET_NAME}.",
        f"# Do not edit here: change lab-harness and copy again. Hashes: {MANIFEST}.",
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def rewrite(source: bytes) -> bytes:
    """Source bytes as vendored: the module name replaced, nothing else changed."""
    if TARGET_NAME.encode() in source:
        raise ValueError(f"source already names {TARGET_NAME}; the rename would not undo")
    return source.replace(SOURCE_NAME.encode(), TARGET_NAME.encode())


def unvendor(name: str, vendored: bytes, commit: str) -> bytes:
    """Undo the header and the rename; raise ValueError if the header is not there."""
    head = header(name, commit)
    if not vendored.startswith(head):
        raise ValueError(f"{name}: provenance header missing or changed")
    return vendored[len(head) :].replace(TARGET_NAME.encode(), SOURCE_NAME.encode())


def copy_from(source_dir: Path, commit: str, target_dir: Path | None = None) -> dict[str, object]:
    """Copy every .py file of `source_dir` into the vendored folder and write the manifest.

    Files in the target that are not in the source are left alone; `drift` reports them.
    """
    target = target_dir or vendored_dir()
    target.mkdir(parents=True, exist_ok=True)
    files: dict[str, dict[str, str]] = {}
    for src in sorted(source_dir.glob("*.py")):
        raw = src.read_bytes()
        out = header(src.name, commit) + rewrite(raw)
        (target / src.name).write_bytes(out)
        files[src.name] = {"source_sha256": _sha256(raw), "vendored_sha256": _sha256(out)}
    manifest: dict[str, object] = {
        "source_repository": SOURCE_REPOSITORY,
        "source_path": SOURCE_PATH,
        "source_commit": commit,
        "rewrite": {"from": SOURCE_NAME, "to": TARGET_NAME},
        "files": files,
    }
    (target / MANIFEST).write_bytes(
        json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
    )
    return manifest


@dataclass(frozen=True)
class Manifest:
    commit: str
    source_sha256: dict[str, str]
    vendored_sha256: dict[str, str]


def load_manifest(target_dir: Path | None = None) -> Manifest:
    raw = json.loads(((target_dir or vendored_dir()) / MANIFEST).read_bytes())
    files = raw["files"]
    return Manifest(
        commit=raw["source_commit"],
        source_sha256={n: f["source_sha256"] for n, f in files.items()},
        vendored_sha256={n: f["vendored_sha256"] for n, f in files.items()},
    )


def drift(target_dir: Path | None = None, source_dir: Path | None = None) -> list[str]:
    """Every difference between the vendored copy and its manifest; empty when none.

    With `source_dir` (a lab-harness checkout's `src/labharness/records`), the source
    files are hashed too, so a lab-harness that has moved on is named.
    """
    target = target_dir or vendored_dir()
    manifest = load_manifest(target)
    problems: list[str] = []
    present = {p.name for p in target.iterdir() if p.name not in _IGNORED}
    for name in sorted(present - set(manifest.source_sha256)):
        problems.append(f"{name}: in the vendored folder but not in {MANIFEST}")
    for name, source_hash in sorted(manifest.source_sha256.items()):
        path = target / name
        if not path.is_file():
            problems.append(f"{name}: listed in {MANIFEST} but missing")
            continue
        data = path.read_bytes()
        if _sha256(data) != manifest.vendored_sha256[name]:
            problems.append(f"{name}: differs from the bytes it was copied as")
        try:
            restored = unvendor(name, data, manifest.commit)
        except ValueError as exc:
            problems.append(str(exc))
            continue
        if _sha256(restored) != source_hash:
            problems.append(f"{name}: with the rename undone, differs from the source")
        if source_dir is not None:
            src = source_dir / name
            if not src.is_file():
                problems.append(f"{name}: not in {source_dir}")
            elif _sha256(src.read_bytes()) != source_hash:
                problems.append(f"{name}: {source_dir} has changed since commit {manifest.commit}")
    if source_dir is not None:
        for src in sorted(source_dir.glob("*.py")):
            if src.name not in manifest.source_sha256:
                problems.append(f"{src.name}: in {source_dir} but not vendored")
    return problems
