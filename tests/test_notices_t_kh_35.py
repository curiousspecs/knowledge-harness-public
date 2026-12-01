"""T-KH-35 (KH-35 as amended) and fault F6: an expired credential (a stub) gives a stand-down
notice as a file the same calendar day; a valid one gives none; the test sends nothing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from helpers import make_profile, report

from knowledgeharness.clock import FixedClock
from knowledgeharness.runtime.modules import ModuleSpec, load_modules
from knowledgeharness.runtime.notices import ChannelNotLoaded, FileSink, Notice, Notifier
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.standdown import CredentialStatus, StandDownMonitor
from knowledgeharness.runtime.stores import read_data
from knowledgeharness.scoring import Rate
from knowledgeharness.stubs import RecordingStub

TZ = timezone(timedelta(hours=10))


def local(day: int, hh: int, mm: int = 0) -> datetime:
    return datetime(2026, 11, day, hh, mm, tzinfo=TZ)


def expired(detail: str = "token expired") -> RecordingStub:
    return RecordingStub("credential", {"check": lambda: CredentialStatus(False, detail)})


def valid() -> RecordingStub:
    return RecordingStub("credential", {"check": lambda: CredentialStatus(True, "ok")})


def monitor(
    tmp_path: Path, clock: FixedClock, **kw: object
) -> tuple[InstallationProfile, StandDownMonitor]:
    profile = make_profile(tmp_path, timezone="UTC+10:00", **kw)  # type: ignore[arg-type]
    return profile, StandDownMonitor(profile, Notifier(profile, {}), clock)


def notices(profile: InstallationProfile) -> list[Path]:
    d = profile.path("outbox", "notices")
    return sorted(d.glob("*.txt")) if d.exists() else []


def test_an_expired_credential_gives_a_notice_file_the_same_day(tmp_path: Path) -> None:
    clock = FixedClock(local(15, 9, 5))
    profile, mon = monitor(tmp_path, clock)
    stub = expired()
    result = mon.check("calendar", stub.check)
    assert result is not None and result.streak == 1
    (path,) = notices(profile)
    assert path.name.startswith("2026-11-15-") and "calendar" in path.name
    text = path.read_text(encoding="utf-8")
    assert "calendar" in text and "token expired" in text and "2026-11-15" in text
    (rec,) = read_data(profile.path("runs.jsonl"), "stand_down")
    assert rec["source"] == "calendar" and rec["streak"] == 1
    assert rec["notice"] == {"file": f"outbox/notices/{path.name}", "channel": None}
    assert rec["since"] == local(15, 9, 5).astimezone(UTC).isoformat()
    assert rec["run_id"] and rec["component"] == "RUN"
    report("T-KH-35 expired credential gives a same-day notice file", Rate(1, 1))


def test_a_valid_credential_gives_none(tmp_path: Path) -> None:
    clock = FixedClock(local(15, 9, 5))
    profile, mon = monitor(tmp_path, clock)
    assert mon.check("calendar", valid().check) is None
    assert notices(profile) == []
    assert read_data(profile.path("runs.jsonl"), "stand_down") == []
    report("T-KH-35 valid credential gives no notice", Rate(0, 1))


def test_the_same_day_is_noticed_once_and_the_next_day_again_with_a_streak(
    tmp_path: Path,
) -> None:
    clock = FixedClock(local(15, 9, 0))
    profile, mon = monitor(tmp_path, clock)
    stub = expired()
    mon.check("calendar", stub.check)
    clock.set(local(15, 15, 0))
    assert mon.check("calendar", stub.check) is None  # same day: already told
    assert len(notices(profile)) == 1
    clock.set(local(16, 9, 0))
    again = mon.check("calendar", stub.check)
    assert again is not None and again.streak == 2
    assert len(notices(profile)) == 2
    recs = read_data(profile.path("runs.jsonl"), "stand_down")
    assert [r["streak"] for r in recs] == [1, 2]
    assert recs[1]["since"] == recs[0]["since"]  # since the first failure


def test_recovery_is_recorded_and_resets_the_streak(tmp_path: Path) -> None:
    clock = FixedClock(local(15, 9, 0))
    profile, mon = monitor(tmp_path, clock)
    mon.check("calendar", expired().check)
    clock.set(local(16, 9, 0))
    assert mon.check("calendar", valid().check) is None
    assert len(read_data(profile.path("runs.jsonl"), "stand_down_cleared")) == 1
    clock.set(local(17, 9, 0))
    third = mon.check("calendar", expired().check)
    assert third is not None and third.streak == 1


def test_two_sources_are_told_separately(tmp_path: Path) -> None:
    clock = FixedClock(local(15, 9, 0))
    profile, mon = monitor(tmp_path, clock)
    mon.check("calendar", expired().check)
    mon.check("zotero", expired().check)
    assert len(notices(profile)) == 2


def test_f6_the_date_is_the_local_day_of_the_check_across_midnight(tmp_path: Path) -> None:
    clock = FixedClock(local(15, 23, 50))
    profile, mon = monitor(tmp_path, clock)
    mon.check("calendar", expired().check)
    clock.set(local(16, 0, 5))  # the clock jumped over midnight
    mon.check("zotero", expired().check)
    names = [p.name for p in notices(profile)]
    assert any(n.startswith("2026-11-15-") and "calendar" in n for n in names)
    assert any(n.startswith("2026-11-16-") and "zotero" in n for n in names)


def test_the_day_is_the_profile_zone_not_utc(tmp_path: Path) -> None:
    clock = FixedClock(datetime(2026, 11, 15, 15, 30, tzinfo=UTC))  # 01:30 on the 16th at +10:00
    profile, mon = monitor(tmp_path, clock)
    mon.check("calendar", expired().check)
    assert notices(profile)[0].name.startswith("2026-11-16-")


def test_a_probe_that_raises_is_a_stand_down_not_a_pass(tmp_path: Path) -> None:
    clock = FixedClock(local(15, 9, 0))
    profile, mon = monitor(tmp_path, clock)
    stub = RecordingStub("credential", errors={"check": ConnectionError("unreachable")})
    result = mon.check("calendar", stub.check)
    assert result is not None
    assert "unreachable" in notices(profile)[0].read_text(encoding="utf-8")


def test_a_notice_file_is_written_once(tmp_path: Path) -> None:
    profile = make_profile(tmp_path)
    sink = FileSink(profile.path("outbox", "notices"))
    n = Notice(source="x", kind="stand-down", day=datetime(2026, 11, 15).date(), body="first")
    first = sink.write(n)
    second = sink.write(Notice(source="x", kind="stand-down", day=n.day, body="second"))
    assert first.path == second.path and second.already_written
    assert first.path.read_text(encoding="utf-8").startswith("first")


def _channel_modules(
    tmp_path: Path, channel: RecordingStub | None, on: bool
) -> InstallationProfile:
    return make_profile(
        tmp_path,
        timezone="UTC+10:00",
        modules=frozenset({"chatty"}) if on else frozenset(),
        notice_channel="chatty.channel",
    )


def test_a_configured_channel_gets_the_notice_and_the_file_is_still_written(tmp_path: Path) -> None:
    channel = RecordingStub("chat")
    spec = ModuleSpec(name="chatty", summary="x", adapters={"channel": lambda: channel.send})
    profile = _channel_modules(tmp_path, channel, on=True)
    loaded = load_modules(profile, {"chatty": spec})
    clock = FixedClock(local(15, 9, 0))
    mon = StandDownMonitor(profile, Notifier(profile, loaded.adapters), clock)
    mon.check("calendar", expired().check)
    assert channel.count("send") == 1 and "calendar" in channel.calls[0].args[0]
    assert len(notices(profile)) == 1
    (rec,) = read_data(profile.path("runs.jsonl"), "stand_down")
    assert rec["notice"]["channel"] == "chatty.channel"  # type: ignore[index]


def test_a_channel_that_fails_does_not_cost_the_file(tmp_path: Path) -> None:
    channel = RecordingStub("chat", errors={"send": OSError("down")})
    spec = ModuleSpec(name="chatty", summary="x", adapters={"channel": lambda: channel.send})
    profile = _channel_modules(tmp_path, channel, on=True)
    loaded = load_modules(profile, {"chatty": spec})
    mon = StandDownMonitor(profile, Notifier(profile, loaded.adapters), FixedClock(local(15, 9, 0)))
    result = mon.check("calendar", expired().check)
    assert result is not None and result.channel_error == "down"
    assert len(notices(profile)) == 1


def test_a_channel_naming_a_module_that_is_off_is_refused(tmp_path: Path) -> None:
    profile = _channel_modules(tmp_path, None, on=False)
    with pytest.raises(ChannelNotLoaded, match=r"chatty\.channel"):
        Notifier(profile, {})


def test_with_no_channel_nothing_is_sent_anywhere(tmp_path: Path) -> None:
    channel = RecordingStub("chat")
    clock = FixedClock(local(15, 9, 0))
    profile, mon = monitor(tmp_path, clock)  # no channel configured
    mon.check("calendar", expired().check)
    channel.assert_no_calls("send")
    assert len(notices(profile)) == 1
