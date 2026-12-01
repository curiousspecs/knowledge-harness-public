"""`kh claims check` and `kh claims gate`: replay by default; exit 1 when the gate refuses."""

from __future__ import annotations

from pathlib import Path

import pytest
from cc_rig import RECORDINGS, no_network  # noqa: F401
from cl_world import build_world

from knowledgeharness.cli import main

pytestmark = pytest.mark.usefixtures("no_network")

DRAFT = "[1] Members paid four shillings a year (Harrow 2001, 1). [2] The hall was lit by gas.\n"


@pytest.fixture
def profile(tmp_path: Path) -> Path:
    path = tmp_path / "profile.toml"
    path.write_text(
        f'data_root = "{(tmp_path / "data").as_posix()}"\ntimezone = "UTC"\n', encoding="utf-8"
    )
    return path


def kh(profile: Path, *argv: str) -> int:
    return main(["--profile", str(profile), *argv])


def test_check_prints_the_header_and_each_claim_with_its_status(
    profile: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    world = build_world(tmp_path)
    draft = tmp_path / "draft.md"
    draft.write_text(DRAFT, encoding="utf-8")
    code = kh(
        profile, "claims", "check", str(draft), "--bib", str(world["bib"]), "--piece", "p1",
        "--recordings", str(RECORDINGS), "--holdings", str(world["holdings"]),
        "--sidecars", str(world["sidecars"]),
    )  # fmt: skip
    out = capsys.readouterr().out
    assert code == 1  # an UNSUPPORTED claim remains
    assert "support judgement: not run" in out
    assert "UNSUPPORTED" in out and "The hall was lit by gas." in out
    assert "UNCHECKED" in out and "Members paid four shillings" in out
    assert (tmp_path / "data" / "pieces" / "p1" / "ledger.jsonl").is_file()


def test_gate_is_refused_with_the_claims_named_and_passes_when_nothing_is_unsupported(
    profile: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    world = build_world(tmp_path)
    draft = tmp_path / "draft.md"
    args = (
        "--bib", str(world["bib"]), "--piece", "p1", "--recordings", str(RECORDINGS),
        "--holdings", str(world["holdings"]), "--sidecars", str(world["sidecars"]),
    )  # fmt: skip
    draft.write_text(DRAFT, encoding="utf-8")
    kh(profile, "claims", "check", str(draft), *args)
    capsys.readouterr()
    assert kh(profile, "claims", "gate", "--piece", "p1") == 1
    assert "The hall was lit by gas." in capsys.readouterr().out
    draft.write_text(
        "[1] Members paid four shillings a year (Harrow 2001, 1). "
        "[2] Lamps often failed (Harrow 2001, 3).\n",
        encoding="utf-8",
    )
    kh(profile, "claims", "check", str(draft), *args)
    capsys.readouterr()
    assert kh(profile, "claims", "gate", "--piece", "p1") == 0
    assert "PASSED" in capsys.readouterr().out


def test_without_recordings_or_live_the_check_refuses(
    profile: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    world = build_world(tmp_path)
    draft = tmp_path / "draft.md"
    draft.write_text(DRAFT, encoding="utf-8")
    assert (
        kh(profile, "claims", "check", str(draft), "--bib", str(world["bib"]), "--piece", "p") == 2
    )
    assert "refused" in capsys.readouterr().err
