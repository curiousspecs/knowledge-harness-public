"""Shared test setup.

KH_TEST_DISABLE switches detectors off for the T-KH-44 check: a comma-separated
list of names from DETECTORS. With any one switched off, the suite must fail.

The record store is vendored (src/knowledgeharness/records, never edited here), so a
detector is switched off from outside it:
- the line checks of the vendored chain walk (torn tail, carriage return, blank line,
  encoding, malformed, seal, chain, sequence) are switched off by dropping that kind of
  break from what the walk yields; the walk still stops there, so later records are
  not returned either;
- anchor, read-back, lock and path guard by replacing the function that decides;
- the fixture runner's checks as before.
"""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from knowledgeharness.clock import FixedClock
from knowledgeharness.records import Break

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_ROOT = REPO_ROOT / "fixtures"

_WALK = "knowledgeharness.records.store._walk"


def _off_list(_current: Any) -> Callable[..., list[Any]]:
    return lambda *_a, **_k: []


def _off_none(_current: Any) -> Callable[..., None]:
    return lambda *_a, **_k: None


def _always_true(_current: Any) -> Callable[..., bool]:
    return lambda *_a, **_k: True


def _never(_current: Any) -> Callable[..., bool]:
    return lambda *_a, **_k: False


def _all_modules(_current: Any) -> Callable[..., Any]:
    return lambda profile, catalogue: tuple(catalogue)


def _harvested(_current: Any) -> Callable[..., str]:
    return lambda *_a, **_k: "HARVESTED"


def _drop_break(kind: str) -> Callable[[Any], Callable[..., Iterator[Any]]]:
    def factory(current: Any) -> Callable[..., Iterator[Any]]:
        def walk(*args: Any, **kwargs: Any) -> Iterator[Any]:
            for item in current(*args, **kwargs):
                if isinstance(item, Break) and item.kind == kind:
                    continue
                yield item

        return walk

    return factory


# name -> [(dotted attribute, factory given the current value, returning the replacement)]
DETECTORS: dict[str, list[tuple[str, Callable[[Any], Any]]]] = {
    "torn-tail": [(_WALK, _drop_break("torn-tail"))],
    "carriage-return": [(_WALK, _drop_break("carriage-return"))],
    "blank-line": [(_WALK, _drop_break("blank-line"))],
    "encoding": [(_WALK, _drop_break("encoding"))],
    "malformed": [(_WALK, _drop_break("malformed"))],
    "seal": [(_WALK, _drop_break("seal"))],
    "chain": [(_WALK, _drop_break("chain"))],
    "sequence": [(_WALK, _drop_break("sequence"))],
    "anchor": [
        ("knowledgeharness.records.store._check_anchors", _off_none),
        ("knowledgeharness.store.anchor._anchor_break", _off_none),
    ],
    "read-back": [("knowledgeharness.records.store.RecordStore._read_back", _off_none)],
    "lock": [("knowledgeharness.records.locking._try_lock", _always_true)],
    "path-guard": [
        ("knowledgeharness.records.pathguard.find_sync_fragment", _off_none),
        ("knowledgeharness.store.pathguard._root_reason", _off_none),
    ],
    "wg-allowlist": [("knowledgeharness.gate.policy.check_allowlist", _off_none)],
    "wg-approval": [("knowledgeharness.gate.policy.check_approval", _off_none)],
    "wg-write-cap": [("knowledgeharness.gate.policy.check_write_cap", _off_none)],
    "wg-evidence": [("knowledgeharness.gate.policy.check_evidence", _off_none)],
    "wg-attendees": [("knowledgeharness.gate.policy.check_attendees", _off_none)],
    "wg-gated": [("knowledgeharness.gate.policy.check_gated", _off_none)],
    "wg-ledger-chain": [("knowledgeharness.gate.policy.check_ledger_chain", _off_none)],
    "wg-owned-event": [("knowledgeharness.gate.policy.check_owned_event", _off_none)],
    "wg-paths": [("knowledgeharness.gate.policy.check_paths", _off_none)],
    "wg-plan-token": [("knowledgeharness.gate.policy.check_plan_token", _off_none)],
    "wg-readback": [("knowledgeharness.gate.policy.readback_matches", _always_true)],
    "wg-manifest": [("knowledgeharness.gate.gate.manifest_problems", _off_list)],
    "wg-scopes": [("knowledgeharness.gate.gate.scope_problems", _off_list)],
    "wg-reconcile": [("knowledgeharness.gate.reconcile.unmatched_changes", _off_list)],
    "ur-probe": [("knowledgeharness.reader.outcome.canary_problem", _off_none)],
    "ur-completeness": [("knowledgeharness.reader.outcome.completeness_defects", _off_list)],
    "br-not-checked": [("knowledgeharness.reader.briefing.not_checked", _off_list)],
    "fixture-isolation": [("knowledgeharness.fixtures.runner._isolation_findings", _off_list)],
    "fixture-hash": [
        ("knowledgeharness.fixtures.runner._hash_findings", _off_list),
        ("knowledgeharness.fixtures.runner._manifest_findings", _off_list),
    ],
    # increment 1 (citation check): each switch replaces the function that decides.
    "cc-holdings": [
        (
            "knowledgeharness.citations.check._holdings_lookup",
            lambda _c: (
                lambda holdings, ref: __import__(
                    "knowledgeharness.refsource", fromlist=["HoldingsResult"]
                ).HoldingsResult(searched=True, index_date=None, hit=None)
            ),
        )
    ],
    "cc-probe": [("knowledgeharness.citations.check._probe_passed", _always_true)],
    "cc-failure": [("knowledgeharness.citations.check._is_failure", _never)],
    "cc-response-problem": [("knowledgeharness.citations.indexes._response_problem", _off_none)],
    "cc-year": [("knowledgeharness.citations.compare.year_reasons", _off_list)],
    "cc-author": [("knowledgeharness.citations.compare.author_reasons", _off_list)],
    "cc-title": [("knowledgeharness.citations.compare.title_reasons", _off_list)],
    "cc-venue": [("knowledgeharness.citations.compare.venue_reasons", _off_list)],
    "cc-doi-elsewhere": [("knowledgeharness.citations.compare.doi_points_elsewhere", _never)],
    "cc-disagree": [("knowledgeharness.citations.compare.index_disagreements", _off_list)],
    "cc-retraction": [
        (
            "knowledgeharness.citations.check.retraction_status",
            lambda _c: (
                lambda records, failures, has_doi: __import__(
                    "knowledgeharness.citations.retraction", fromlist=["RetractionStatus"]
                ).RetractionStatus("yes", False, ("crossref",), "")
            ),
        )
    ],
    # increment 5 (runtime): a detector is switched off by replacing the function that decides.
    "heartbeat": [("knowledgeharness.runtime.runs._is_stale", _never)],
    "catch-up": [("knowledgeharness.runtime.schedule._decide", _off_none)],
    "spend-cap": [("knowledgeharness.runtime.gateway._over_cap", _never)],
    "spend-ledger": [("knowledgeharness.runtime.gateway._write_ledger_row", _off_none)],
    "quality-record": [("knowledgeharness.runtime.gateway._record_adequate", _always_true)],
    "unusable-output": [("knowledgeharness.runtime.gateway._unusable_reason", _off_none)],
    "orphan": [("knowledgeharness.runtime.artifacts._orphans", _off_list)],
    "stand-down": [("knowledgeharness.runtime.standdown._probe_failed", _never)],
    "module-off": [("knowledgeharness.runtime.modules._enabled", _all_modules)],
    "search-log": [("knowledgeharness.runtime.searchlog._edit_findings", _off_list)],
    # increment 6 (projects)
    "pf-roundtrip": [("knowledgeharness.projects.items._changed_paths", _off_list)],
    "pf-harvest": [("knowledgeharness.projects.harvest._track_state", _harvested)],
    "pf-recurrence": [("knowledgeharness.projects.recurrence._missing_dates", _off_list)],
    "pf-revisit": [("knowledgeharness.projects.revisits._is_due", _never)],
    "pf-deadline": [("knowledgeharness.projects.deadlines._on_calendar", _always_true)],
    "pf-ruling-block": [("knowledgeharness.projects.rulings._contradiction", _off_none)],
    "pf-gate": [("knowledgeharness.projects.gates._satisfied", _always_true)],
    "pf-status-verified": [("knowledgeharness.projects.report._artifact_opened", _always_true)],
    "pf-register-edit": [("knowledgeharness.projects.register._edited", _never)],
    "pf-scaffold": [("knowledgeharness.projects.scaffold._missing", _off_list)],
}


def _keep_all(_current: Any) -> Callable[..., set[int]]:
    return lambda seq: set(range(len(seq)))


def _no_canary_problems(_current: Any) -> Callable[..., tuple[list[str], list[str]]]:
    return lambda *_a, **_k: ([], [])


def _swallow(current: Any) -> Callable[..., Any]:
    def call(*args: Any, **kwargs: Any) -> Any:
        try:
            return current(*args, **kwargs)
        except Exception:
            return ""

    return call


def _empty_text(_current: Any) -> Callable[..., str]:
    return lambda *_a, **_k: ""


_RG = "knowledgeharness.rewrite"
# increment 2 (rewrite gate): a detector is switched off by replacing the function that decides.
DETECTORS.update(
    {
        "rg-spans": [(f"{_RG}.spans.find_spans", _off_list)],
        "rg-span-bytes": [(f"{_RG}.spans.span_problems", _off_list)],
        "rg-placeholders": [(f"{_RG}.spans._placeholder_problems", _off_list)],
        "rg-freeze": [(f"{_RG}.spans._frozen", _off_list)],
        "rg-numbers": [(f"{_RG}.extract.extract_numbers", _off_list)],
        "rg-dates": [(f"{_RG}.extract.extract_dates", _off_list)],
        "rg-entities": [(f"{_RG}.extract.extract_entities", _off_list)],
        "rg-quotations": [(f"{_RG}.extract.extract_quotations", _off_list)],
        "rg-citations": [(f"{_RG}.extract.extract_citations", _off_list)],
        "rg-negation": [(f"{_RG}.extract.extract_negation", _off_list)],
        "rg-hedges": [(f"{_RG}.extract.extract_hedges", _off_list)],
        "rg-quantifiers": [(f"{_RG}.extract.extract_quantifiers", _off_list)],
        "rg-connectives": [(f"{_RG}.extract.extract_connectives", _off_list)],
        "rg-attribution": [(f"{_RG}.extract.extract_attribution", _off_list)],
        "rg-order": [
            (f"{_RG}.compare._lis_keep", _keep_all),
            (f"{_RG}.compare._forward_swap", _never),
        ],
        "rg-language": [(f"{_RG}.compare._language_problem", _never)],
        "rg-mostly-code": [(f"{_RG}.compare._mostly_code", _never)],
        "rg-alignment-floor": [(f"{_RG}.compare._alignment_below_floor", _never)],
        "rg-lexicon": [(f"{_RG}.lexicon._lexicon_problems", _off_list)],
        "rg-canary": [(f"{_RG}.canary.canary_problems", _no_canary_problems)],
        "rg-log-required": [(f"{_RG}.gate._start_record", _swallow)],
        "rg-log-crossref": [(f"{_RG}.gate._missing_log_records", _off_list)],
        "rg-unlogged-edit": [(f"{_RG}.gate._unexplained_change", _never)],
        "rg-block": [(f"{_RG}.gate._blocks", _never)],
        "rg-decisions": [(f"{_RG}.gate._undecided", _off_list)],
        "rg-citation-orphans": [(f"{_RG}.gate.RewriteGate.check_citations", _off_list)],
        "rg-diff": [(f"{_RG}.diff.word_diff", _empty_text)],
    }
)


_ZT = "knowledgeharness.refsource.zotero_guards"


def _no_precondition(_current: Any) -> Callable[..., dict[str, str]]:
    return lambda *_a, **_k: {}


def _unredacted(_current: Any) -> Callable[..., tuple[Any, list[str]]]:
    return lambda value, *_a, **_k: (value, [])


# increment Z (Zotero adapter): a detector is switched off by replacing the function that decides.
DETECTORS.update(
    {
        "zt-hard-delete": [(f"{_ZT}.method_problem", _off_none)],
        "zt-item-guard": [(f"{_ZT}.item_problem", _off_none)],
        "zt-path-guard": [(f"{_ZT}.attach_path_problem", _off_none)],
        "zt-collection-guard": [(f"{_ZT}.collection_key_problem", _off_none)],
        "zt-complete": [(f"{_ZT}.listing_problem", _off_none)],
        "zt-http-failure": [(f"{_ZT}.response_problem", _off_none)],
        "zt-write-failure": [(f"{_ZT}.write_problem", _off_none)],
        "zt-scopes": [(f"{_ZT}.extra_scopes", _off_list)],
        "zt-precondition": [(f"{_ZT}.precondition_headers", _no_precondition)],
        "zt-redaction": [(f"{_ZT}.redact", _unredacted)],
    }
)


# increment T (to-dos and calendar): each switch replaces the function that decides.
_TD = "knowledgeharness.todos"
_CAL = "knowledgeharness.calendars.google"


def _no_findings(_current: Any) -> Callable[..., list[Any]]:
    return lambda *_a, **_k: []


def _no_problem(_current: Any) -> Callable[..., None]:
    return lambda *_a, **_k: None


DETECTORS.update(
    {
        "td-evidence": [(f"{_TD}.lint.closed_problems", _no_findings)],
        "td-evidence-kind": [(f"{_TD}.evidence.evidence_problem", _off_none)],
        "td-due-or-undated": [(f"{_TD}.lint.due_problems", _no_findings)],
        "td-orphan-gate": [(f"{_TD}.lint.orphan_gate_problems", _no_findings)],
        "td-near-duplicate": [
            (f"{_TD}.sweep.near_duplicates", _no_findings),
            (f"{_TD}.sweep.similar_open", _no_findings),
        ],
        "td-one-source": [(f"{_TD}.store.source_problem", _off_none)],
        "td-overdue-gate": [(f"{_TD}.sweep.overdue_gates", _no_findings)],
        "td-owner-only": [(f"{_TD}.store.owner_only_problem", _off_none)],
        "td-recurrence": [(f"{_TD}.recurrence.skipped_dates", _no_findings)],
        "td-drift": [(f"{_TD}.drift.date_drift", _no_findings)],
        "td-overlap": [(f"{_TD}.drift.overlaps", _no_findings)],
        "td-not-checked": [(f"{_TD}.drift.unread_cause", _off_none)],
        "td-lint-gate": [(f"{_TD}.store.new_errors", _no_findings)],
        "cal-contract": [("knowledgeharness.calendars.port.read_contract_problems", _no_findings)],
        "gc-event-guard": [(f"{_CAL}.event_problem", _off_none)],
        "gc-no-notify": [(f"{_CAL}.write_query", lambda _c: lambda *_a, **_k: {})],
        "gc-scopes": [(f"{_CAL}.scopes_from_oauth", lambda _c: lambda scopes: ["calendar.events"])],
        "gc-http-failure": [(f"{_CAL}.response_problem", _off_none)],
    }
)


# increment 4 (claim ledger): each switch replaces the function that decides.
_CL = "knowledgeharness.claims"


def _no_cites(_current: Any) -> Callable[..., list[Any]]:
    return lambda *_a, **_k: []


def _no_ref(_current: Any) -> Callable[..., tuple[None, str]]:
    return lambda *_a, **_k: (None, "")


def _no_note(_current: Any) -> Callable[..., tuple[None, None, tuple[str, ...]]]:
    return lambda *_a, **_k: (None, None, ())


def _all_pages(_current: Any) -> Callable[..., tuple[list[int], str]]:
    return lambda sc, loc: (list(range(1, sc.page_count + 1)), "")


def _no_diff(_current: Any) -> Callable[..., tuple[Any, ...]]:
    return lambda *_a, **_k: ()


def _not_ocr_aware(_current: Any) -> Callable[..., bool]:
    return lambda *_a, **_k: False


def _no_orphans(_current: Any) -> Callable[..., list[Any]]:
    return lambda *_a, **_k: []


def _never_orphaned(_current: Any) -> Callable[..., list[str]]:
    return lambda *_a, **_k: []


DETECTORS.update(
    {
        "cl-uncited": [(f"{_CL}.extract.uncited_factual", _never)],
        "cl-quotations": [(f"{_CL}.extract.quotations_in", lambda _c: lambda *_a, **_k: ())],
        "cl-author-date": [(f"{_CL}.cites.match_author_date", _no_ref)],
        "cl-note-match": [(f"{_CL}.cites.resolve_note", _no_note)],
        "cl-ibid": [(f"{_CL}.cites.resolve_ibid", _no_note)],
        "cl-page-range": [(f"{_CL}.passage.page_in_range", _all_pages)],
        "cl-quote-search": [(f"{_CL}.passage.find_quote", _no_cites)],
        "cl-quote-diff": [(f"{_CL}.passage.quote_difference", _no_diff)],
        "cl-paraphrase": [
            (f"{_CL}.passage.rank_paraphrase", lambda _c: lambda *_a, **_k: ([], ""))
        ],
        "cl-instruction": [(f"{_CL}.dataguard.instruction_like", _no_cites)],
        "cl-sidecar-extracts": [(f"{_CL}.sidecar._extracts_path", _off_none)],
        "cl-sidecar-flat": [(f"{_CL}.sidecar._flat_path", _off_none)],
        "cl-numbers": [(f"{_CL}.prechecks.number_findings", _no_cites)],
        "cl-names": [(f"{_CL}.prechecks.name_findings", _no_cites)],
        "cl-strength": [(f"{_CL}.prechecks.strength_findings", _no_cites)],
        "cl-scope": [(f"{_CL}.prechecks.scope_findings", _no_cites)],
        "cl-locator-status": [
            (
                f"{_CL}.status.locator_decision",
                lambda _c: (
                    lambda loc, cite: __import__(
                        "knowledgeharness.claims.status", fromlist=["Decision"]
                    ).Decision("UNCHECKED", "off")
                ),
            )
        ],
        "cl-existence-status": [(f"{_CL}.status.existence_decision", _off_none)],
        "cl-orphans": [
            (f"{_CL}.ledger.find_orphans", _no_orphans),
            (f"{_CL}.pipeline.find_orphans", _no_orphans),
        ],
        "cl-gate-unsupported": [(f"{_CL}.ledger.ClaimLedger.unsupported", _never_orphaned)],
        "cl-gate-unchecked": [(f"{_CL}.ledger.ClaimLedger.unchecked", _never_orphaned)],
        "cl-gate-orphans": [(f"{_CL}.ledger.ClaimLedger.orphans", _never_orphaned)],
        "cl-form-limit": [(f"{_CL}.forms.limit_findings", _no_cites)],
        "cl-form-gate": [(f"{_CL}.ledger.ClaimLedger.form_problems", _never_orphaned)],
    }
)


# increment M (memory wiki): each switch replaces the function that decides.
_MW = "knowledgeharness.memory"


def _no_quote_problems(_current: Any) -> Callable[..., list[Any]]:
    return lambda *_a, **_k: []


def _verified(_current: Any) -> Callable[..., str]:
    return lambda *_a, **_k: "VERIFIED"


def _no_words(_current: Any) -> Callable[..., list[str]]:
    return lambda *_a, **_k: []


def _no_difference(_current: Any) -> Callable[..., tuple[list[str], list[str]]]:
    return lambda *_a, **_k: ([], [])


# increment I1 (ingestion): each switch replaces the function that decides.
_IN = "knowledgeharness.ingest"


def _no_front(_current: Any) -> Callable[..., Any]:
    return lambda doc: __import__("knowledgeharness.ingest.front", fromlist=["NONE"]).NONE


def _all_verified(_current: Any) -> Callable[..., tuple[str, tuple[str, ...]]]:
    return lambda claim, front: ("VERIFIED", ())


def _always_new(_current: Any) -> Callable[..., str]:
    return lambda score: "NEW"


def _first_wins(_current: Any) -> Callable[..., Any]:
    return lambda a, b: (a, b, [])


def _full_layer(_current: Any) -> Callable[..., Any]:
    return lambda pages: __import__(
        "knowledgeharness.ingest.pdfdoc", fromlist=["TextLayer"]
    ).TextLayer("FULL", 100.0, len(pages))


def _is_in_period(_current: Any) -> Callable[..., bool]:
    return lambda ts, since, until: True


def _all_arms_ok(_current: Any) -> Callable[..., dict[str, str]]:
    return lambda expected, item: {"record": "ok", "attachment": "ok", "shelf": "ok"}


DETECTORS.update(
    {
        "mw-unanchored": [(f"{_MW}.checks.unanchored", _no_findings)],
        "mw-unstructured": [(f"{_MW}.checks.unstructured_lines", _no_findings)],
        "mw-source-missing": [(f"{_MW}.checks.missing_sources", _no_findings)],
        "mw-page-range": [(f"{_MW}.checks.pages_out_of_range", _no_findings)],
        "mw-quote": [(f"{_MW}.checks.quote_problems", _no_quote_problems)],
        "mw-prechecks": [(f"{_MW}.checks.precheck_findings", _no_findings)],
        "mw-support": [(f"{_MW}.checks.support_findings", _no_findings)],
        "mw-hedge": [(f"{_MW}.checks.hedge_findings", _no_findings)],
        "mw-verified": [(f"{_MW}.checks.statement_status", _verified)],
        "mw-source-changed": [(f"{_MW}.checks.changed_sources", _no_findings)],
        "mw-superseded": [(f"{_MW}.checks.superseded_sources", _no_findings)],
        "mw-old": [(f"{_MW}.checks.old_page", _no_findings)],
        "mw-orphan": [(f"{_MW}.checks.orphan_pages", _no_findings)],
        "mw-dead-link": [(f"{_MW}.checks.dead_links", _no_findings)],
        "mw-near-duplicate": [(f"{_MW}.checks.near_duplicates", _no_findings)],
        "mw-contradiction": [(f"{_MW}.checks.contradictions", _no_findings)],
        "mw-index": [(f"{_MW}.checks.index_findings", _no_findings)],
        "mw-log": [(f"{_MW}.checks.log_findings", _no_findings)],
        "mw-raw-immutable": [("knowledgeharness.gate.policy.check_raw_source", _off_none)],
        "mw-contract": [(f"{_MW}.contract.contract_problems", _no_findings)],
        "mw-answer": [(f"{_MW}.wiki.answer_problem", _off_none)],
        "mw-unverified-note": [(f"{_MW}.wiki.unverified_statements", _no_findings)],
        "mw-unmanaged-page": [(f"{_MW}.wiki.unmanaged_page", _never)],
        "mw-rebuild-compare": [(f"{_MW}.wiki.page_set_difference", _no_difference)],
        "mw-search": [(f"{_MW}.store.words", _no_words)],
        "in-exact": [(f"{_IN}.dedup.same_bytes", _never)],
        "in-near": [(f"{_IN}.dedup.near_kind", _always_new)],
        "in-author-gate": [(f"{_IN}.dedup.author_gate", _always_true)],
        "in-keeper": [(f"{_IN}.dedup.keeper_of", _first_wins)],
        "in-library-shelf": [(f"{_IN}.dedup.shelved_before", _off_none)],
        "in-library-holdings": [(f"{_IN}.holdings.held_match", _off_none)],
        "in-image-only": [(f"{_IN}.pdfdoc.image_only", _never)],
        "in-text-layer": [(f"{_IN}.pdfdoc.text_layer", _full_layer)],
        "in-refusal": [(f"{_IN}.refusal.refusal_reason", _off_none)],
        "in-front-matter": [(f"{_IN}.front.read_front_matter", _no_front)],
        "in-identity": [(f"{_IN}.identity.identity_verdict", _all_verified)],
        "in-path-length": [(f"{_IN}.names.path_problem", _off_none)],
        "in-delimiters": [(f"{_IN}.extract.delimiter_problem", _off_none)],
        "in-receipt": [(f"{_IN}.receipts.arm_problems", _all_arms_ok)],
        "in-queue": [(f"{_IN}.queue.add_entry", _off_none)],
        "in-collection": [(f"{_IN}.catalogue.collection_key", _off_none)],
        "in-acquire": [(f"{_IN}.report.acquire_items", _off_list)],
        "in-period": [(f"{_IN}.report.in_period", _is_in_period)],
    }
)


_SJ = "knowledgeharness.claims"


def _blank(_current: Any) -> Callable[..., str]:
    return lambda *_a, **_k: ""


def _verdict_anything(_current: Any) -> Callable[..., Any]:
    from knowledgeharness.claims.calibrate import RawJudgement

    return lambda _body, spend_id: RawJudgement(None, "", None, "SUPPORTS", spend_id)


def _one_half(_current: Any) -> Callable[..., Any]:
    return lambda pairs: (list(pairs), list(pairs))


def _as_verdict(_current: Any) -> Callable[..., str]:
    return lambda *_a, **_k: "verdict"


# increment 8 (support judge, in shadow): a detector is switched off by replacing the function
# that decides.
DETECTORS.update(
    {
        "sj-verbatim": [(f"{_SJ}.judge.verbatim", _always_true)],
        "sj-prechecks": [(f"{_SJ}.judge._open_findings", _blank)],
        "sj-calibration": [(f"{_SJ}.judge._calibration_current", _always_true)],
        "sj-config": [(f"{_SJ}.calibrate._same_config", _always_true)],
        "sj-reply": [(f"{_SJ}.judge._read_reply", _verdict_anything)],
        "sj-no-passage": [(f"{_SJ}.judge._has_passage", _always_true)],
        "sj-shadow": [(f"{_SJ}.judge._written_as", _as_verdict)],
        "sj-split": [(f"{_SJ}.calibrate.split_halves", _one_half)],
    }
)


def _constant(value: Any) -> Callable[[Any], Callable[..., Any]]:
    return lambda _current: lambda *_a, **_k: value


_OC = "knowledgeharness.ingest.ocr"
# increment I2 (local OCR): each switch replaces the function that decides.
DETECTORS.update(
    {
        "ocr-skip-text": [(f"{_OC}.page.has_text_layer", _never)],
        "ocr-hint": [(f"{_OC}.page.hint_accepted", _never)],
        "ocr-hunt": [(f"{_OC}.page.hunt_wanted", _never)],
        "ocr-turn-margin": [(f"{_OC}.page.turn_accepted", _always_true)],
        "ocr-non-latin": [(f"{_OC}.page.turning_allowed", _always_true)],
        "ocr-suspect": [(f"{_OC}.page.is_suspect", _never)],
        "ocr-suspect-all": [(f"{_OC}.page.is_suspect", _always_true)],
        "ocr-gutter": [(f"{_OC}.layout.find_gutter", _off_none)],
        "ocr-collapse": [(f"{_OC}.layout.collapse_gutter", _off_none)],
        "ocr-verdict": [(f"{_OC}.quality.verdict_for", _constant("OK"))],
        "ocr-garbled": [(f"{_OC}.quality.garbled_applies", _never)],
        "ocr-blank": [(f"{_OC}.quality.is_blank", _never)],
        "ocr-file-status": [(f"{_OC}.quality.file_status", _constant("ocr_complete"))],
        "ocr-budget": [(f"{_OC}.run.budget_spent", _never)],
        "ocr-resume": [(f"{_OC}.run.reusable_part", _off_none)],
        "ocr-part-key": [(f"{_OC}.run.part_key", _constant("k"))],
        "ocr-in-place": [(f"{_OC}.run.in_place_problem", _off_none)],
    }
)


_HB = "knowledgeharness.ingest.handback"
# increment I2, owner answer 5 (finished OCR handed back to ingestion)
DETECTORS.update(
    {
        "in-handback-ready": [(f"{_HB}.ready_for_handback", _always_true)],
        "in-handback-sidecar": [(f"{_HB}.sidecar_problem", _off_none)],
        "in-handback-flags": [(f"{_HB}.ocr_flags", _off_list)],
        "in-handback-superseded": [(f"{_IN}.report.superseded", _never)],
    }
)

_TR = "knowledgeharness.ingest.transcribe"
# increment I3 (transcription)
DETECTORS.update(
    {
        "tr-video": [("knowledgeharness.ingest.pdfdoc.is_video", _never)],
        "tr-damaged": [(f"{_TR}.media.decode_problem", _off_none)],
        "tr-silent": [(f"{_TR}.media.is_silent", _never)],
        "tr-timecode": [(f"{_TR}.check.timecode_problem", _off_none)],
        "tr-no-speech": [(f"{_TR}.check.speech_problem", _off_none)],
        "tr-silent-window": [(f"{_TR}.model.window_is_silence", _never)],
        "tr-loop": [(f"{_TR}.model.is_loop", _never)],
        "tr-sidecar": [("knowledgeharness.ingest.transcript_handback.sidecar_problem", _off_none)],
        "tr-handback-ready": [
            ("knowledgeharness.ingest.transcript_handback.ready_for_handback", _always_true)
        ],
    }
)


_CN = "knowledgeharness.ingest.connect"
# increment I2, owner answer 3 (the command line builds the gate and runs the hand-back)
DETECTORS.update(
    {
        "in-cli-live": [(f"{_CN}.writes_are_live", _always_true)],
        "in-cli-not-sent": [(f"{_IN}.pipeline.plan_not_sent", _off_none)],
        "in-cli-handback": [(f"{_IN}.cli.run_hand_back", _constant(0))],
        "in-cli-handback-record": [(f"{_HB}.hand_back_done", _always_true)],
    }
)


def _shelf_extracts(_current: Any) -> Callable[..., Path]:
    return lambda args, _profile: args.sources / "_extracts"


_TH = "knowledgeharness.ingest.transcript_handback"
# I3, owner answers 3 (OCR's working folder apart from the shelf) and the not-sent path for
# recordings
DETECTORS.update(
    {
        "ocr-work-apart": [(f"{_IN}.cli.ocr_work_folder", _shelf_extracts)],
        "tr-not-sent": [(f"{_TH}.plan_not_sent", _off_none)],
        "tr-handback-record": [(f"{_TH}.hand_back_done", _always_true)],
        "tr-cli-handback": [(f"{_TR}.cli.run_hand_back", _constant(0))],
    }
)


def _resolve(dotted: str) -> tuple[Any, str]:
    parts = dotted.split(".")
    for i in range(len(parts) - 1, 0, -1):
        try:
            obj: Any = importlib.import_module(".".join(parts[:i]))
        except ModuleNotFoundError:
            continue
        for name in parts[i:-1]:
            obj = getattr(obj, name)
        return obj, parts[-1]
    raise pytest.UsageError(f"cannot resolve {dotted}")


@pytest.fixture(autouse=True)
def _disable_detectors(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    names = [n.strip() for n in os.environ.get("KH_TEST_DISABLE", "").split(",") if n.strip()]
    for name in names:
        if name not in DETECTORS:
            raise pytest.UsageError(f"unknown detector in KH_TEST_DISABLE: {name}")
        for dotted, factory in DETECTORS[name]:
            owner, attr = _resolve(dotted)
            monkeypatch.setattr(owner, attr, factory(getattr(owner, attr)))
    yield


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(datetime(2026, 11, 15, 12, 0, 0, tzinfo=UTC))


@pytest.fixture
def store_path(tmp_path: Path) -> Path:
    return tmp_path / "data" / "runs.jsonl"
