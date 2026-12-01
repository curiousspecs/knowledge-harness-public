"""KH-61: a module that is off exposes no command, job, adapter or credential scope;
switching it on needs no code change."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest
from helpers import make_profile

from knowledgeharness.cli import main
from knowledgeharness.clock import FixedClock
from knowledgeharness.runtime.modules import (
    BUILTIN_CATALOGUE,
    ModuleNotBuilt,
    ModuleSpec,
    UnknownModule,
    load_modules,
)
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.schedule import JobDef, Scheduler

LOADED: list[str] = []


def _hello(args: Sequence[str]) -> int:
    print("hello from demo", *args)
    return 0


def _adapter() -> object:
    LOADED.append("demo-adapter")
    return object()


DEMO = ModuleSpec(
    name="demo",
    summary="a module for the tests",
    commands={"hello": _hello},
    jobs=(JobDef(id="demo.tick", command=("echo", "tick"), at="09:00"),),
    scopes=("demo.read",),
    adapters={"thing": _adapter},
)
CATALOGUE = {"demo": DEMO}


@pytest.fixture(autouse=True)
def _reset() -> None:
    LOADED.clear()


def test_off_exposes_nothing(tmp_path: Path) -> None:
    loaded = load_modules(make_profile(tmp_path), CATALOGUE)
    assert loaded.enabled == ()
    assert loaded.commands == {}
    assert loaded.jobs == ()
    assert loaded.scopes == ()
    assert loaded.adapters == {}
    assert LOADED == []  # the adapter was never constructed


def test_on_exposes_it_with_the_same_catalogue(tmp_path: Path) -> None:
    loaded = load_modules(make_profile(tmp_path, modules=frozenset({"demo"})), CATALOGUE)
    assert loaded.enabled == ("demo",)
    assert set(loaded.commands) == {"demo hello"}
    assert [j.id for j in loaded.jobs] == ["demo.tick"]
    assert loaded.scopes == ("demo.read",)
    assert set(loaded.adapters) == {"demo.thing"}
    assert LOADED == ["demo-adapter"]


def test_off_means_no_scheduled_job(tmp_path: Path) -> None:
    clock = FixedClock(datetime(2026, 11, 15, 8, 0, tzinfo=UTC))
    for modules, expected in ((frozenset(), []), (frozenset({"demo"}), ["demo.tick"])):
        profile = make_profile(tmp_path, modules=modules)
        loaded = load_modules(profile, CATALOGUE)
        sched = Scheduler(profile, loaded.jobs, clock=clock, start=lambda *_: None)
        assert [row.job_id for row in sched.table()] == expected


def test_off_means_no_command_on_the_command_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    off = tmp_path / "off.toml"
    off.write_text(f'data_root = "{(tmp_path / "d").as_posix()}"\n', encoding="utf-8")
    on = tmp_path / "on.toml"
    on.write_text(
        f'data_root = "{(tmp_path / "d").as_posix()}"\nmodules = ["demo"]\n', encoding="utf-8"
    )
    with pytest.raises(SystemExit) as exc:
        main(["--profile", str(off), "demo", "hello"], catalogue=CATALOGUE)
    assert exc.value.code == 2
    capsys.readouterr()
    assert main(["--profile", str(on), "demo", "hello", "world"], catalogue=CATALOGUE) == 0
    assert "hello from demo world" in capsys.readouterr().out


def test_modules_list_names_what_is_on_and_what_is_off(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    on = tmp_path / "on.toml"
    on.write_text(
        f'data_root = "{(tmp_path / "d").as_posix()}"\nmodules = ["demo"]\n', encoding="utf-8"
    )
    assert main(["--profile", str(on), "modules", "list"], catalogue=CATALOGUE) == 0
    out = capsys.readouterr().out
    assert "demo: on" in out and "demo hello" in out and "demo.tick" in out and "demo.read" in out


def test_unknown_module_is_refused(tmp_path: Path) -> None:
    with pytest.raises(UnknownModule, match="nonesuch"):
        load_modules(make_profile(tmp_path, modules=frozenset({"nonesuch"})), CATALOGUE)


def test_mail_is_a_known_module_that_is_not_built_yet(tmp_path: Path) -> None:
    assert "mail" in BUILTIN_CATALOGUE and "chat-notifications" in BUILTIN_CATALOGUE
    # the owner's build: mail off. No mail adapter, command, job or scope.
    loaded = load_modules(make_profile(tmp_path), BUILTIN_CATALOGUE)
    assert loaded.commands == {} and loaded.jobs == () and loaded.scopes == ()
    with pytest.raises(ModuleNotBuilt, match="mail"):
        load_modules(make_profile(tmp_path, modules=frozenset({"mail"})), BUILTIN_CATALOGUE)


def test_a_module_job_id_must_carry_the_module_name() -> None:
    bad = ModuleSpec(
        name="demo2",
        summary="x",
        jobs=(JobDef(id="tick", command=("echo",), at="09:00"),),
    )
    with pytest.raises(ValueError, match="demo2"):
        load_modules(
            InstallationProfile(data_root=Path("x"), modules=frozenset({"demo2"})), {"demo2": bad}
        )
