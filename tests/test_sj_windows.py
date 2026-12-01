"""The judge model's reading of a passage: sentence windows cut from the passage itself, so the
sentence a judge relies on is verbatim by construction (KH-04 step 3)."""

from __future__ import annotations

from knowledgeharness.runtime.nli_backend import passage_windows

TEXT = (
    "The survey of 40 halls suggests that night programmes were common.  Attendance fell after "
    "1950.\nSome halls closed. Dr. Okafor disagrees! Is that so? Yes."
)


def test_windows_are_substrings_of_the_passage():
    wins = passage_windows(TEXT, sizes=(1, 2))
    assert wins
    for w in wins:
        assert w in TEXT


def test_single_sentences_and_adjacent_pairs_are_produced():
    wins = passage_windows(TEXT, sizes=(1, 2))
    assert "Attendance fell after 1950." in wins
    assert any(w.startswith("Attendance fell") and w.endswith("Some halls closed.") for w in wins)
    assert len(passage_windows(TEXT, sizes=(1,))) < len(wins)


def test_an_empty_passage_has_no_windows():
    assert passage_windows("   \n ", sizes=(1, 2)) == []


def test_a_long_run_without_stops_is_still_cut():
    text = " ".join(["word"] * 600)
    wins = passage_windows(text, sizes=(1,), max_chars=400)
    assert len(wins) > 1 and all(len(w) <= 400 for w in wins)
