"""The ingestion report as a scheduled job, on the cadence the profile sets (KH-65)."""

from __future__ import annotations

from datetime import timedelta

from knowledgeharness.clock import Clock
from knowledgeharness.ingest import records
from knowledgeharness.ingest.report import ReportFile, write_report
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.schedule import JobDef


def report_job(profile: InstallationProfile) -> JobDef:
    return JobDef(
        id="ingest.report",
        command=("kh", "ingest", "report", "--write"),
        at=profile.ingest.report_at,
        every_days=profile.ingest.report_every_days,
        declared_writes=("outbox/ingestion", records.STORE),
    )


def run_report_job(profile: InstallationProfile, *, clock: Clock, run_id: str) -> ReportFile:
    """Report on the period since the last report (or one cadence back, the first time)."""
    now = clock.now()
    earlier = records.timed_rows(profile.data_root, "ingest_report")
    since = (
        now - timedelta(days=profile.ingest.report_every_days)
        if not earlier
        else max(ts for ts, _ in earlier)
    )
    return write_report(profile.data_root, since=since, until=now, clock=clock, run_id=run_id)
