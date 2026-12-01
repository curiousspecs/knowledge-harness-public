"""The installation profile: which modules are on, which models, where the data root is."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from knowledgeharness.runtime.profile import (
    InstallationProfile,
    Numbers,
    ProfileError,
    load_profile,
    parse_timezone,
)


def test_d15_numbers_are_the_defaults() -> None:
    n = Numbers()
    assert n.heartbeat_s == 60
    assert n.stale_s == 300
    assert n.cutoff_daily_s == 24 * 3600
    assert n.cutoff_clock_s == 2 * 3600
    assert n.max_writes_per_run == 20


def test_load_a_full_profile(tmp_path: Path) -> None:
    f = tmp_path / "profile.toml"
    f.write_text(
        f"""
data_root = "{(tmp_path / "d").as_posix()}"
vault = "{(tmp_path / "v").as_posix()}"
timezone = "UTC+10:00"
modules = ["mail"]
notice_channel = "chat-notifications.channel"

[adapters]
reference_source = "file"
memory_store = "obsidian"

[numbers]
heartbeat_s = 30
stale_s = 120

[gateway]
cli_text_may_leave = true

[[gateway.models]]
name = "small"
route = "local"
size = 3.0

[[gateway.models]]
name = "large"
route = "local"
size = 14.0

[[gateway.models]]
name = "cli"
route = "cli"
""",
        encoding="utf-8",
    )
    p = load_profile(f)
    assert p.data_root == tmp_path / "d"
    assert p.vault == tmp_path / "v"
    assert p.modules == frozenset({"mail"})
    assert p.adapters == {"reference_source": "file", "memory_store": "obsidian"}
    assert p.numbers.heartbeat_s == 30 and p.numbers.stale_s == 120
    assert p.numbers.cutoff_daily_s == 24 * 3600  # untouched numbers keep the D15 default
    assert [m.name for m in p.gateway.models] == ["small", "large", "cli"]
    assert p.gateway.cli_text_may_leave is True
    assert p.notice_channel == "chat-notifications.channel"


def test_nothing_is_on_by_default(tmp_path: Path) -> None:
    p = InstallationProfile(data_root=tmp_path)
    assert p.modules == frozenset()
    assert p.gateway.cli_text_may_leave is False  # D7: text stays on the machine
    assert p.gateway.stub is False


@pytest.mark.parametrize(
    "text, fragment",
    [
        ('data_root = "x"\nbogus = 1\n', "bogus"),
        ('data_root = "x"\n[numbers]\nheartbeat = 5\n', "heartbeat"),
        ('data_root = "x"\n[[gateway.models]]\nname = "m"\nroute = "api"\nsize = 1\n', "D7"),
        ('data_root = "x"\n[[gateway.models]]\nname = "m"\nroute = "local"\nsize = 0\n', "size"),
        ("[numbers]\nheartbeat_s = 5\n", "data_root"),
        ('data_root = "x"\n[numbers]\nheartbeat_s = 5\nstale_s = 4\n', "stale_s"),
        (
            'data_root = "x"\n[[gateway.models]]\nname = "a"\nroute = "cli"\n'
            '[[gateway.models]]\nname = "b"\nroute = "cli"\n',
            "one",
        ),
        (
            'data_root = "x"\n[[gateway.models]]\nname = "a"\nroute = "local"\nsize = 1\n'
            '[[gateway.models]]\nname = "a"\nroute = "local"\nsize = 2\n',
            "twice",
        ),
    ],
)
def test_a_bad_profile_is_refused_with_the_reason(tmp_path: Path, text: str, fragment: str) -> None:
    f = tmp_path / "p.toml"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(ProfileError, match=fragment):
        load_profile(f)


def test_no_api_route_can_be_built_in_code_either(tmp_path: Path) -> None:
    from knowledgeharness.runtime.profile import GatewaySettings, ModelSpec

    with pytest.raises(ProfileError, match="D7"):
        GatewaySettings(models=(ModelSpec(name="x", route="api", size=1.0),))


def test_timezones() -> None:
    assert parse_timezone("UTC").utcoffset(None) == timedelta(0)
    assert parse_timezone("UTC+10:00") == timezone(timedelta(hours=10))
    assert parse_timezone("UTC-05:30") == timezone(-timedelta(hours=5, minutes=30))
    assert parse_timezone("local") is not None
    with pytest.raises(ProfileError):
        parse_timezone("Not/AZone")


def test_local_date_follows_the_profile_zone(tmp_path: Path) -> None:
    p = InstallationProfile(data_root=tmp_path, timezone="UTC+10:00")
    # 15:30Z is 01:30 the next day at +10:00
    assert str(p.local_date(datetime(2026, 11, 15, 15, 30, tzinfo=UTC))) == "2026-11-16"
