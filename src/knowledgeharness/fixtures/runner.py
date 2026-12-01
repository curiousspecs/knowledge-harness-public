"""Fixture runner (FX): fixture hashes checked; inputs alone copied into a run folder;
the run fails if a truth file, a labelled rewrite file or a fixture README is found there.

The runner never opens a file under `truth/`. It knows truth files only by the paths
and hashes listed in `HASHES.sha256`.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path, PurePosixPath

MANIFEST = "HASHES.sha256"


class FixtureStale(Exception):
    """Fixture inputs do not match the manifest; a run on them is void."""


class IsolationBreach(Exception):
    """Something the system under test must not see is in a run folder."""


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(root: Path) -> dict[str, str]:
    """Relative POSIX path -> sha256, from `HASHES.sha256`."""
    out = {}
    for raw in (root / MANIFEST).read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        digest, rel = raw.split(maxsplit=1)
        rel = rel.strip().lstrip("*")
        out[str(PurePosixPath(rel.removeprefix("./")))] = digest.lower()
    return out


def list_fixtures(root: Path) -> list[str]:
    return sorted(p.name for p in root.iterdir() if (p / "input").is_dir())


def _hash_findings(root: Path, name: str) -> list[str]:
    manifest = load_manifest(root)
    prefix = f"{name}/input/"
    listed = {rel: h for rel, h in manifest.items() if rel.startswith(prefix)}
    findings = []
    if not listed:
        findings.append(f"{name}: no input files listed in {MANIFEST}")
    for rel, digest in sorted(listed.items()):
        path = root / rel
        if not path.is_file():
            findings.append(f"{rel}: listed but missing")
        elif _sha256(path) != digest:
            findings.append(f"{rel}: hash differs from {MANIFEST}")
    for path in sorted((root / name / "input").rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_file() and rel not in listed:
            findings.append(f"{rel}: present but not listed in {MANIFEST}")
    return findings


def check_hashes(root: Path, name: str) -> list[str]:
    """Problems with one fixture's inputs against the manifest; empty when current."""
    return _hash_findings(Path(root), name)


def _manifest_findings(root: Path) -> list[str]:
    """Every file under the fixtures root against the manifest, in both directions.

    Maintainer and CI check, never part of a run: it hashes the bytes of every listed file,
    labels included, and parses none of them.
    """
    manifest = load_manifest(root)
    findings = []
    for rel, digest in sorted(manifest.items()):
        path = root / rel
        if not path.is_file():
            findings.append(f"{rel}: listed but missing")
        elif _sha256(path) != digest:
            findings.append(f"{rel}: hash differs from {MANIFEST}")
    for path in sorted(root.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(root).as_posix()
        if rel != MANIFEST and rel not in manifest:
            findings.append(f"{rel}: present but not listed in {MANIFEST}")
    return findings


def check_manifest(root: Path) -> list[str]:
    """Problems with any file under the fixtures root (inputs, labels, READMEs, builders)."""
    return _manifest_findings(Path(root))


def _forbidden_hashes(root: Path) -> dict[str, str]:
    """sha256 -> manifest path for every truth file and README."""
    out = {}
    for rel, digest in load_manifest(root).items():
        parts = PurePosixPath(rel).parts
        if "truth" in parts or parts[-1].casefold().startswith("readme"):
            out[digest] = rel
    return out


def _isolation_findings(run_dir: Path, root: Path) -> list[str]:
    forbidden = _forbidden_hashes(root)
    findings = []
    for path in sorted(run_dir.rglob("*")):
        rel = path.relative_to(run_dir).as_posix()
        parts = [p.casefold() for p in path.relative_to(run_dir).parts]
        if path.is_dir():
            if parts[-1] == "truth":
                findings.append(f"{rel}: a truth folder")
            continue
        name = parts[-1]
        if "truth" in parts[:-1] or name.startswith("truth"):
            findings.append(f"{rel}: truth file by name")
        elif name.startswith("readme"):
            findings.append(f"{rel}: fixture README by name")
        elif name.startswith("rewrite-pairs") and ".blind." not in name:
            findings.append(f"{rel}: labelled rewrite file by name")
        digest = _sha256(path)
        if digest in forbidden:
            findings.append(f"{rel}: same bytes as {forbidden[digest]}")
    return findings


def check_isolation(run_dir: Path, root: Path, *, raise_on_breach: bool = False) -> list[str]:
    findings = _isolation_findings(Path(run_dir), Path(root))
    if findings and raise_on_breach:
        raise IsolationBreach(f"{run_dir}: " + "; ".join(findings))
    return findings


def prepare_run(root: Path, name: str, run_dir: Path) -> Path:
    """Check hashes, copy `input/` alone into a new run folder, then check isolation."""
    root, run_dir = Path(root), Path(run_dir)
    stale = check_hashes(root, name)
    if stale:
        raise FixtureStale(f"{name}: " + "; ".join(stale))
    if run_dir.exists():
        raise FileExistsError(f"{run_dir}: run folder already exists")
    shutil.copytree(root / name / "input", run_dir / "input")
    check_isolation(run_dir, root, raise_on_breach=True)
    return run_dir
