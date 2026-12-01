"""Write Gate start checks and the reconciliation job (docs 21 3.5, docs 24 4.2).

A token whose scopes are wider than the profile allows, or a connector whose operation
manifest changed, makes the run refuse to start. Nothing is written when it does.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from helpers import report
from helpers_gate import (
    ATTENDED,
    CAL_OPS,
    GRANT,
    event,
    make_calendar,
    make_profile,
    make_reference_manager,
    start_gate,
)

from knowledgeharness.clock import FixedClock
from knowledgeharness.gate import (
    ObservedChange,
    StartRefused,
    WriteGate,
    fetch_changes,
    manifest_digest,
    reconcile,
)
from knowledgeharness.scoring import Rate
from knowledgeharness.stubs import RecordingStub


def _start(tmp_path: Path, clock: FixedClock, cal: RecordingStub, ref: RecordingStub) -> WriteGate:
    return WriteGate.start(
        make_profile(tmp_path),
        tmp_path / "data",
        {"cal": cal, "ref": ref},
        clock=clock,
        run_id="run-TEST",
    )


def test_a_token_wider_than_the_profile_allows_refuses_the_start(
    tmp_path: Path, clock: FixedClock
) -> None:
    ref, _ = make_reference_manager()
    wide, _ = make_calendar(scopes=("calendar.events", "mail.modify"))
    with pytest.raises(StartRefused) as err:
        _start(tmp_path, clock, wide, ref)
    assert "mail.modify" in str(err.value) and "cal" in str(err.value)
    assert not (tmp_path / "data").exists()  # nothing was written


def test_scopes_within_the_profile_start(tmp_path: Path, clock: FixedClock) -> None:
    narrow, _ = make_calendar(scopes=())
    ref, _ = make_reference_manager(scopes=("library.read",))
    gate = _start(tmp_path, clock, narrow, ref)
    gate.close()


def test_a_scope_read_that_fails_refuses_the_start(tmp_path: Path, clock: FixedClock) -> None:
    broken = RecordingStub(
        "calendar",
        responses={"list_operations": lambda: list(CAL_OPS)},
        errors={"token_scopes": TimeoutError("no answer")},
    )
    ref, _ = make_reference_manager()
    with pytest.raises(StartRefused, match="scopes"):
        _start(tmp_path, clock, broken, ref)


def test_a_changed_connector_manifest_refuses_the_start(tmp_path: Path, clock: FixedClock) -> None:
    ref, _ = make_reference_manager()
    plants = {
        "operation added": make_calendar(ops=(*CAL_OPS, "send_invitation"))[0],
        "operation removed": make_calendar(ops=CAL_OPS[:-1])[0],
        "operation renamed": make_calendar(ops=(*CAL_OPS[:-1], "update_events"))[0],
    }
    caught = 0
    for name, cal in plants.items():
        try:
            _start(tmp_path / name.replace(" ", "-"), clock, cal, ref)
        except StartRefused as exc:
            caught += "manifest" in str(exc)
    report("changed connector manifest refuses the start", Rate(caught, len(plants)))
    assert caught == len(plants)
    # the unchanged manifest starts
    _start(tmp_path / "clean", clock, make_calendar()[0], ref).close()


def test_the_refusal_names_the_operation_that_changed(tmp_path: Path, clock: FixedClock) -> None:
    ref, _ = make_reference_manager()
    cal, _ = make_calendar(ops=(*CAL_OPS, "send_invitation"))
    with pytest.raises(StartRefused, match="send_invitation"):
        _start(tmp_path, clock, cal, ref)


def test_a_connector_with_no_pinned_manifest_or_missing_refuses(
    tmp_path: Path, clock: FixedClock
) -> None:
    cal, _ = make_calendar()
    ref, _ = make_reference_manager()
    profile = make_profile(tmp_path, manifest_pins={"cal": manifest_digest(CAL_OPS)})
    with pytest.raises(StartRefused, match="no pinned manifest"):
        WriteGate.start(
            profile, tmp_path / "d1", {"cal": cal, "ref": ref}, clock=clock, run_id="run-T"
        )
    with pytest.raises(StartRefused, match="not supplied"):
        WriteGate.start(
            make_profile(tmp_path), tmp_path / "d2", {"cal": cal}, clock=clock, run_id="run-T"
        )


def test_the_manifest_digest_ignores_order_but_not_content() -> None:
    assert manifest_digest(["b", "a"]) == manifest_digest(["a", "b"])
    assert manifest_digest(["a"]) != manifest_digest(["a", "b"])


# --- reconciliation ---------------------------------------------------------------------------


def test_reconciliation_reports_a_change_with_no_write_attempt(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate, _, _ = start_gate(tmp_path, clock)
    out = gate.execute(
        "cal.create_event",
        {"calendar_id": "primary", "event": event()},
        approval=GRANT,
        caller=ATTENDED,
        evidence="e",
    )
    gate.close()
    observed = [
        ObservedChange("cal", "primary", out.provider_ref or "", "created"),
        ObservedChange("cal", "primary", "evt-by-hand", "created"),
        ObservedChange("cal", "primary", "evt-gone", "deleted"),
    ]
    result = reconcile(tmp_path / "data", observed)
    assert [(c.event_id, c.change) for c in result.unmatched] == [
        ("evt-by-hand", "created"),
        ("evt-gone", "deleted"),
    ]
    assert result.chain_ok


def test_reconciliation_reports_an_unconfirmed_plan(tmp_path: Path, clock: FixedClock) -> None:
    gate, _, _ = start_gate(tmp_path, clock)
    plan = gate.plan(
        "cal.create_event",
        {"calendar_id": "primary", "event": event()},
        approval=GRANT,
        caller=ATTENDED,
        evidence="e",
    )
    gate.close()
    result = reconcile(tmp_path / "data", [])
    assert [u.wa_id for u in result.unconfirmed] == [plan.wa_id]


def test_reconciliation_reads_the_account_and_never_writes_it(
    tmp_path: Path, clock: FixedClock
) -> None:
    cal = RecordingStub(
        "calendar",
        responses={
            "list_changes": lambda since: [
                {"calendar_id": "primary", "event_id": "evt-9", "change": "updated"}
            ]
        },
    )
    changes = fetch_changes(cal, "cal", since=clock.now())
    assert changes == [ObservedChange("cal", "primary", "evt-9", "updated")]
    cal.assert_no_calls("create_event", "update_event", "delete_event")
    result = reconcile(tmp_path / "data", changes)
    assert [c.event_id for c in result.unmatched] == ["evt-9"]  # no writes file at all
