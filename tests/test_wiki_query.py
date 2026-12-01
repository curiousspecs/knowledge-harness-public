"""T-KH-57: query answers cite their pages and say when they rest on an unchecked statement."""

from __future__ import annotations

import json
import re
from pathlib import Path

from helpers_gate import ATTENDED
from wiki_rig import fixture_vault, make_wiki_rig

from knowledgeharness.clock import FixedClock
from knowledgeharness.memory import MemoryWiki, ObsidianStore, gate_writer
from knowledgeharness.runtime.stores import read_data

NOTE = "Rests on statements not verified against their source"


def _picker(needle: str, answer: str):  # type: ignore[no-untyped-def]
    def reply(prompt: str) -> str:
        for line in prompt.splitlines():
            m = re.match(r"\[(\d+)\] (.*)", line)
            if m and needle in m.group(2):
                return json.dumps({"answer": answer, "uses": [int(m.group(1))]})
        return json.dumps({"answer": "none found", "uses": []})

    return reply


def _wiki(tmp_path: Path, clock: FixedClock, reply):  # type: ignore[no-untyped-def]
    vault = fixture_vault(tmp_path)
    rig = make_wiki_rig(tmp_path, clock, vault, reply)
    store = ObsidianStore(vault, gate_writer(rig.gate, approval="grant:g1", caller=ATTENDED))
    return MemoryWiki(store, vault, rig.data_root, rig.gateway, clock=clock, run_id="r"), rig, vault


def test_an_answer_resting_on_a_paraphrase_says_it_is_not_verified(
    tmp_path: Path, clock: FixedClock
) -> None:
    wiki, rig, _vault = _wiki(
        tmp_path, clock, _picker("12 per cent", "Rents rose 12 per cent [1].")
    )
    reply = wiki.query("How far did ground rents rise?")
    assert reply.answered_by_model and "Rents rose 12 per cent" in reply.text
    assert NOTE in reply.text
    assert any("12 per cent" in s for s in reply.unverified)
    assert "harrow-1851 p.3" in reply.text  # sources come from the anchors
    assert "wiki/lower-ward-rents.md" in reply.pages
    assert {r["task_type"] for r in rig.spend()} == {"wiki.answer"}


def test_an_answer_resting_only_on_a_verified_quotation_carries_no_such_note(
    tmp_path: Path, clock: FixedClock
) -> None:
    wiki, _rig, _vault = _wiki(tmp_path, clock, _picker("stood idle", "The mill stood idle [1]."))
    reply = wiki.query("Why was the Calder Mill idle in the winter?")
    assert NOTE not in reply.text and reply.unverified == []
    assert "harrow-1851 p.4" in reply.text


def test_the_note_names_the_statements_it_means(tmp_path: Path, clock: FixedClock) -> None:
    wiki, _rig, _vault = _wiki(tmp_path, clock, _picker("12 per cent", "Rents rose [1]."))
    reply = wiki.query("ground rents rise")
    assert reply.text.count("Ground rents in the Lower Ward rose by 12 per cent") == 1


def test_an_answer_that_uses_a_statement_it_was_not_given_is_rejected(
    tmp_path: Path, clock: FixedClock
) -> None:
    bad = lambda prompt: json.dumps({"answer": "Invented.", "uses": [99]})  # noqa: E731
    wiki, _rig, _vault = _wiki(tmp_path, clock, bad)
    reply = wiki.query("ground rents rise")
    assert not reply.answered_by_model and "Invented." not in reply.text
    assert "rejected" in reply.text and "12 per cent" in reply.text  # the statements are listed


def test_an_answer_that_uses_nothing_is_not_an_answer(tmp_path: Path, clock: FixedClock) -> None:
    wiki, _rig, _vault = _wiki(
        tmp_path, clock, lambda p: json.dumps({"answer": "Yes.", "uses": []})
    )
    reply = wiki.query("ground rents rise")
    assert not reply.answered_by_model and "Yes." not in reply.text


def test_with_no_route_the_reply_is_the_matching_statements(
    tmp_path: Path, clock: FixedClock
) -> None:
    vault = fixture_vault(tmp_path)
    store = ObsidianStore(vault, None)
    wiki = MemoryWiki(store, vault, tmp_path / "d", None, clock=clock, run_id="r")
    reply = wiki.query("sewer works delayed")
    assert not reply.answered_by_model and "no answer was drafted" in reply.text.lower()
    assert "The drainage board delayed the sewer works" in reply.text


def test_a_question_nothing_matches_says_so(tmp_path: Path, clock: FixedClock) -> None:
    wiki, rig, _vault = _wiki(tmp_path, clock, lambda p: "{}")
    reply = wiki.query("zzzzqqq")
    assert "nothing in the wiki matches" in reply.text.lower() and rig.spend() == []


def test_a_query_is_logged_in_log_md_and_the_records(tmp_path: Path, clock: FixedClock) -> None:
    wiki, rig, vault = _wiki(tmp_path, clock, _picker("12 per cent", "Rents rose [1]."))
    before = (vault / "log.md").read_text(encoding="utf-8")
    wiki.query("How far did ground rents rise?")
    after = (vault / "log.md").read_text(encoding="utf-8")
    assert (
        after.startswith(before)
        and "## [2026-11-15] query | How far did ground rents rise?" in after
    )
    ops = read_data(rig.data_root / "wiki" / "ops.jsonl", "wiki_op")
    assert ops[-1]["op"] == "query" and ops[-1]["spend_ids"]


def test_when_the_raw_sources_cannot_be_read_nothing_counts_as_verified(
    tmp_path: Path, clock: FixedClock
) -> None:
    wiki, _rig, vault = _wiki(tmp_path, clock, _picker("stood idle", "Idle [1]."))
    import shutil

    shutil.rmtree(vault / "raw")
    reply = wiki.query("mill idle winter")
    assert NOTE in reply.text
