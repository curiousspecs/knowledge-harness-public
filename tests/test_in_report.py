"""The ingestion report, its cadence, its surfacing in the briefing, the holdings index and the
`kh ingest` commands (KH-65, D34, KH-62; increment I1).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cc_rig import no_network  # noqa: F401
from helpers import make_profile as runtime_profile
from in_rig import (
    EXACT_COPY,
    INGESTED,
    KEEPER_PAIR_EXACT,
    MISNAMED,
    NEAR_COPY,
    REFUSAL,
    TEXT_LAYER,
    World,
    make_world,
)

from knowledgeharness.clock import FixedClock
from knowledgeharness.ingest import ingest_deposit
from knowledgeharness.ingest.holdings import rebuild_holdings_index
from knowledgeharness.ingest.jobs import report_job, run_report_job
from knowledgeharness.ingest.report import build_report, write_report
from knowledgeharness.reader.briefing import make_briefing
from knowledgeharness.reader.items import ReadResult
from knowledgeharness.refsource import HoldingsIndex, Reference
from knowledgeharness.runtime.profile import IngestSettings, ProfileError, load_profile
from knowledgeharness.runtime.schedule import Scheduler
from knowledgeharness.scoring import Rate

pytestmark = pytest.mark.usefixtures("no_network")

MONDAY = datetime(2026, 11, 16, 9, 0, tzinfo=UTC)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return make_world(tmp_path, FixedClock(MONDAY))


@pytest.fixture
def done(world: World):  # type: ignore[no-untyped-def]
    return world, ingest_deposit(world.deposit, world.env)


def section(text: str, title: str) -> str:
    body = text.split(f"## {title}\n", 1)[1]
    return body.split("\n## ", 1)[0]


# -- the report (KH-65) --------------------------------------------------------------------------


def test_report_lists_every_shelved_item_and_the_hand_acquisition_item(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    rep = build_report(
        world.data, since=MONDAY - timedelta(days=1), until=MONDAY + timedelta(days=7)
    )
    ingested = section(rep.text, "Ingested")
    found = 0
    for name in INGESTED:
        item = result.items[name]
        line = next(ln for ln in ingested.splitlines() if item.shelved_path.name in ln)  # type: ignore[union-attr]
        assert item.record_key in line and "indexed/" in line.replace("\\", "/")
        found += 1
    by_hand = section(rep.text, "Acquire by hand")
    assert "Night Trains to the Picture Palace" in by_hand and "Tallis" in by_hand
    assert "2014" in by_hand and "publisher.example.org" in by_hand
    print(f"T-KH-65 shelved items in the report: {Rate(found, len(INGESTED))}")
    print(f"T-KH-65 hand-acquisition items in the report: {Rate(1, 1)}")
    assert (rep.ingested, rep.acquire) == (len(INGESTED), 1)


def test_each_item_line_carries_its_notes_and_gate_results(done) -> None:  # type: ignore[no-untyped-def]
    world, _ = done
    rep = build_report(
        world.data, since=MONDAY - timedelta(days=1), until=MONDAY + timedelta(days=1)
    )
    line = next(ln for ln in section(rep.text, "Ingested").splitlines() if "Lamp Oil" in ln)
    for part in (
        "identity VERIFIED",
        "dedup clean",
        "refusal clean",
        "extracted 5 pages",
        "collection",
    ):
        assert part in line, (part, line)


def test_what_was_not_ingested_is_listed_with_its_reason(done) -> None:  # type: ignore[no-untyped-def]
    world, _ = done
    rep = build_report(
        world.data, since=MONDAY - timedelta(days=1), until=MONDAY + timedelta(days=1)
    )
    held = section(rep.text, "Needs a look")
    assert MISNAMED in held and "Fennimore" in held  # identity mismatch
    dup = section(rep.text, "Duplicates and refusals")
    assert EXACT_COPY in dup and NEAR_COPY in dup and REFUSAL in dup
    queued = section(rep.text, "Queued")
    assert "scan_0042.pdf" in queued and "OCR" in queued and "clip-0007.wav" in queued


def test_the_report_covers_its_period_only(done) -> None:  # type: ignore[no-untyped-def]
    world, _ = done
    later = build_report(
        world.data, since=MONDAY + timedelta(days=1), until=MONDAY + timedelta(days=8)
    )
    assert (later.ingested, later.acquire) == (0, 0)
    assert "Night Trains" not in later.text


def test_the_report_is_written_once_to_the_outbox_and_recorded(done) -> None:  # type: ignore[no-untyped-def]
    world, _ = done
    out = write_report(
        world.data, since=MONDAY - timedelta(days=1), until=MONDAY + timedelta(days=1),
        clock=world.clock, run_id="run-R",
    )  # fmt: skip
    assert out.path.parent == world.data / "outbox" / "ingestion" and out.path.is_file()
    assert out.path.read_text(encoding="utf-8").startswith("Ingestion report")
    with pytest.raises(FileExistsError):
        write_report(
            world.data, since=MONDAY - timedelta(days=1), until=MONDAY + timedelta(days=1),
            clock=world.clock, run_id="run-R",
        )  # fmt: skip


# -- the cadence (KH-65: on the profile's cadence, under the injected clock) ---------------------


def test_the_report_runs_on_the_profiles_cadence(tmp_path: Path) -> None:
    clock = FixedClock(MONDAY)
    world = make_world(tmp_path, clock)
    ingest_deposit(world.deposit, world.env)
    profile = runtime_profile(
        tmp_path, ingest=IngestSettings(report_every_days=7, report_at="08:00")
    )
    job = report_job(profile)
    assert (job.at, job.every_days) == ("08:00", 7)

    def start(job_def, run_id, trigger):  # type: ignore[no-untyped-def]
        run_report_job(profile, clock=clock, run_id=run_id)

    sched = Scheduler(profile, [job], clock=clock, start=start)
    assert sched.run_due() == []  # the first look registers the job
    clock.set(MONDAY + timedelta(days=3))
    assert sched.run_due() == []
    assert not list((world.data / "outbox" / "ingestion").glob("*"))
    clock.set(datetime(2026, 11, 23, 8, 0, 30, tzinfo=UTC))
    [outcome] = sched.run_due()
    assert outcome.outcome == "ran"
    written = list((world.data / "outbox" / "ingestion").glob("*.txt"))
    assert len(written) == 1
    text = written[0].read_text(encoding="utf-8")
    assert all(n.split(" - ")[0] in text for n in INGESTED)
    assert "Night Trains to the Picture Palace" in text
    print(f"T-KH-65 report ran on its cadence: {Rate(1, 1)}")


def test_a_missed_cadence_runs_once_when_back_inside_the_cutoff(tmp_path: Path) -> None:
    clock = FixedClock(MONDAY)
    world = make_world(tmp_path, clock)
    ingest_deposit(world.deposit, world.env)
    profile = runtime_profile(tmp_path)
    ran: list[str] = []
    sched = Scheduler(
        profile, [report_job(profile)], clock=clock,
        start=lambda j, rid, trig: ran.append(trig),
    )  # fmt: skip
    sched.run_due()
    clock.set(datetime(2026, 11, 23, 13, 0, tzinfo=UTC))  # five hours late
    [outcome] = sched.run_due()
    assert outcome.outcome == "caught-up" and ran == ["catchup"]


def test_profile_settings_for_the_cadence(tmp_path: Path) -> None:
    path = tmp_path / "profile.toml"
    path.write_text(
        'data_root = "d"\n[ingest]\nreport_every_days = 14\nreport_at = "07:30"\n', encoding="utf-8"
    )
    profile = load_profile(path)
    assert profile.ingest == IngestSettings(report_every_days=14, report_at="07:30")
    assert load_profile_default(tmp_path).ingest == IngestSettings(
        7, "08:00"
    )  # the owner's: weekly
    path.write_text('data_root = "d"\n[ingest]\nreport_eveyr_days = 14\n', encoding="utf-8")
    with pytest.raises(ProfileError, match="report_eveyr_days"):
        load_profile(path)
    with pytest.raises(ProfileError):
        IngestSettings(report_every_days=0)


def load_profile_default(tmp_path: Path):  # type: ignore[no-untyped-def]
    path = tmp_path / "plain.toml"
    path.write_text('data_root = "d"\n', encoding="utf-8")
    return load_profile(path)


# -- surfaced through the briefing (BR) ----------------------------------------------------------


def test_the_briefing_surfaces_the_report_before_not_checked(done) -> None:  # type: ignore[no-untyped-def]
    world, _ = done
    rep = build_report(
        world.data, since=MONDAY - timedelta(days=1), until=MONDAY + timedelta(days=1)
    )
    empty = ReadResult(items=[], receipts=[])
    text = make_briefing(
        empty, now=MONDAY, proposals=[], gates=[], stand_downs=[], instruction_like=[],
        ingestion=rep.briefing_lines(),
    ).text  # fmt: skip
    block = section(text, "Ingestion report")
    assert "Night Trains to the Picture Palace" in block
    assert str(rep.ingested) in block and "Lamp Oil" in block
    assert text.index("## Ingestion report") < text.index("## Not checked")


def test_a_briefing_without_the_report_is_unchanged(done) -> None:  # type: ignore[no-untyped-def]
    text = make_briefing(
        ReadResult(items=[], receipts=[]), now=MONDAY, proposals=[], gates=[], stand_downs=[],
        instruction_like=[],
    ).text  # fmt: skip
    assert "Ingestion report" not in text


# -- the holdings index (step 15) ----------------------------------------------------------------


def test_the_holdings_index_is_rebuilt_from_the_reference_manager(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    path = world.data / "DERIVED" / "HOLDINGS_IDENTIFIERS.tsv"
    rebuild_holdings_index(world.env, path)
    first = path.read_bytes()
    index = HoldingsIndex.load(path)
    found = 0
    for name in INGESTED:
        item = result.items[name]
        data = world.fake.items[item.record_key]["data"]  # type: ignore[index]
        ref = Reference(
            key="x", item_type="article", title=data["title"], year=data["date"],
            doi=data.get("DOI"),
        )  # fmt: skip
        hit = index.lookup(ref).hit
        if (
            hit is not None
            and hit.key == item.record_key
            and str(item.shelved_path) in (hit.file or "")
        ):
            found += 1
    assert found == len(INGESTED)
    text = first.decode("utf-8")
    assert (
        text.startswith("# built: 2026-11-16") and "Last-Modified-Version" in text.splitlines()[1]
    )
    rebuild_holdings_index(world.env, path)  # rebuilt, never patched: the same bytes
    assert path.read_bytes() == first


# -- the commands --------------------------------------------------------------------------------


def test_kh_ingest_scan_classifies_without_writing(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    from in_rig import FIXTURES_ROOT

    from knowledgeharness.cli import main
    from knowledgeharness.fixtures import prepare_run

    run = prepare_run(FIXTURES_ROOT, "deposit-01", tmp_path / "run")
    profile = tmp_path / "profile.toml"
    profile.write_text(f'data_root = "{(tmp_path / "data").as_posix()}"\n', encoding="utf-8")
    assert main(["--profile", str(profile), "ingest", "scan", str(run / "input")]) == 0
    out = capsys.readouterr().out
    assert f"{EXACT_COPY}: DUPLICATE-EXACT" in out
    assert f"{REFUSAL}: REFUSED" in out and f"{MISNAMED}: HELD-IDENTITY" in out
    assert f"{KEEPER_PAIR_EXACT}: INGEST" in out and f"{TEXT_LAYER}: INGEST" in out
    assert "scan_0042.pdf: QUEUED-OCR" in out
    assert not (tmp_path / "data" / "writes.jsonl").exists()  # a scan writes nothing


def test_kh_ingest_report_writes_the_report(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    from knowledgeharness.cli import main

    profile = tmp_path / "profile.toml"
    profile.write_text(f'data_root = "{(tmp_path / "data").as_posix()}"\n', encoding="utf-8")
    assert main(["--profile", str(profile), "ingest", "report"]) == 0
    assert "Ingestion report" in capsys.readouterr().out
