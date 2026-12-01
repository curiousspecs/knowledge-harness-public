"""Increment I3: the checks on what a transcription model returns (timecodes, speech), the
time-coded sidecar lines, and the word-level spot check. Pure functions: nothing here runs a
model or a media program. No test reads a truth file."""

from __future__ import annotations

import pytest
from tr_rig import word_errors

from knowledgeharness.ingest.transcribe import check
from knowledgeharness.ingest.transcribe.check import Segment

S = Segment


def segs(*rows: tuple[float, float, str]) -> tuple[Segment, ...]:
    return tuple(S(a, b, t) for a, b, t in rows)


# -- timecodes ---------------------------------------------------------------------------


def test_timecodes_in_order_are_accepted() -> None:
    assert check.timecode_problem(segs((0, 3, "a"), (3, 6.5, "b"), (7, 9, "c")), 10.0) is None


@pytest.mark.parametrize(
    ("rows", "duration", "fragment"),
    [
        ([(0, 3, "a"), (2, 6, "b"), (1, 7, "c")], 10.0, "segment 3 starts"),  # a start goes back
        ([(0, 5, "a"), (3, 4, "b")], 10.0, "segment 2 ends"),  # an end goes back
        ([(4, 3, "a")], 10.0, "segment 1 ends before it starts"),
        ([(-1, 3, "a")], 10.0, "segment 1 starts before 0"),
        ([(0, 3, "a"), (3, 99, "b")], 10.0, "past the end of the recording"),
    ],
)
def test_timecodes_out_of_order_are_named(
    rows: list[tuple[float, float, str]], duration: float, fragment: str
) -> None:
    why = check.timecode_problem(segs(*rows), duration)
    assert why is not None and fragment in why, why


def test_an_end_a_little_past_the_file_is_tolerated() -> None:
    assert check.timecode_problem(segs((0, 10.4, "a")), 10.0) is None


# -- speech ------------------------------------------------------------------------------


def test_no_segment_text_is_no_speech() -> None:
    assert check.speech_problem(()) == "no speech recognised"
    assert check.speech_problem(segs((0, 1, "  "), (1, 2, ""))) == "no speech recognised"
    assert check.speech_problem(segs((0, 1, "hello"))) is None


# -- the sidecar's lines -----------------------------------------------------------------


def test_timecode_format_and_the_sidecar_round_trip() -> None:
    assert check.format_timecode(0) == "00:00:00.000"
    assert check.format_timecode(3725.0426) == "01:02:05.043"
    original = segs((0.0, 3.2, "First line."), (3.2, 4.0, "Second."), (3661.5, 3700.25, "Late."))
    text = check.sidecar_text(original)
    assert text.splitlines()[0] == "[00:00:00.000 --> 00:00:03.200] First line."
    back = check.read_sidecar(text)
    assert [(s.start, s.end, s.text) for s in back] == [(s.start, s.end, s.text) for s in original]


def test_a_line_that_is_not_a_segment_makes_the_sidecar_unreadable() -> None:
    with pytest.raises(ValueError, match="line 2"):
        check.read_sidecar("[00:00:00.000 --> 00:00:01.000] ok\nnot a segment\n")


def test_word_count() -> None:
    assert check.word_count(segs((0, 1, "Forty-four visitors, before noon."))) == 5


# -- word error rate and the spot check --------------------------------------------------


def test_word_error_rate_counts_each_kind_of_error() -> None:
    r = check.word_error_rate("the cat sat on the mat", "the cat sat on a mat")
    assert (r.substitutions, r.deletions, r.insertions, r.reference_words) == (1, 0, 0, 6)
    assert r.errors == 1 and r.wer == pytest.approx(1 / 6) and r.hits == 5
    r = check.word_error_rate("the cat sat on the mat", "the sat on the mat and dog")
    assert (r.substitutions, r.deletions, r.insertions) == (0, 1, 2)
    assert r.reference_words == 6 and r.hits == 5


def test_punctuation_case_and_hyphens_are_not_errors() -> None:
    r = check.word_error_rate(
        "Forty four visitors, before noon.", "forty-four VISITORS before noon"
    )
    assert r.errors == 0 and r.hits == 5


def test_the_scorer_in_the_tests_agrees_with_the_product_count() -> None:
    ref, hyp = "a b c d e f g h", "a x c d f g h h"
    r = check.word_error_rate(ref, hyp)
    assert (r.substitutions, r.deletions, r.insertions, r.reference_words) == word_errors(ref, hyp)


def test_spot_check_finds_the_passage_and_its_timecode() -> None:
    transcript = segs(
        (0.0, 4.0, "The committee met on Tuesday."),
        (4.0, 9.5, "A spare lamp was bought for the projector."),
        (9.5, 14.0, "The meeting closed at nine."),
    )
    found = check.spot_check(transcript, "a spare lamp was bought for the projector")
    assert found.found and found.result.errors == 0 and found.result.reference_words == 8
    assert (found.start, found.end) == (4.0, 9.5)
    off = check.spot_check(transcript, "a spare lamp was bought for the projectionist")
    assert off.found and off.result.errors == 1 and (off.start, off.end) == (4.0, 9.5)


def test_spot_check_over_two_segments_spans_both() -> None:
    transcript = segs((0, 3, "alpha beta gamma"), (3, 6, "delta epsilon zeta"), (6, 9, "eta theta"))
    found = check.spot_check(transcript, "gamma delta epsilon")
    assert found.result.errors == 0 and (found.start, found.end) == (0.0, 6.0)


def test_a_passage_that_is_not_there_is_not_found() -> None:
    transcript = segs((0, 3, "the committee met on tuesday"), (3, 6, "a spare lamp was bought"))
    gone = check.spot_check(transcript, "the harbour board voted to dredge the north channel")
    assert not gone.found and gone.result.wer > 0.5
