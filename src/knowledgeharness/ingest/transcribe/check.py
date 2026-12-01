"""What a transcript must satisfy, the sidecar's text form, and the word-level spot check.

Pure functions: no model, no media program, no clock. `timecode_problem` and `speech_problem`
are the detectors on a model's reply (a reply that fails either is not used). The sidecar line
`[HH:MM:SS.mmm --> HH:MM:SS.mmm] text` is the form a locator in a recording takes (KH-49).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

END_TOLERANCE = 0.5  # seconds a last end may run past the file's length
FOUND_AT = 0.5  # a passage is found where the word error rate of the best stretch is at most this
_LINE = re.compile(
    r"^\[(\d{2,}):(\d{2}):(\d{2})\.(\d{3}) --> (\d{2,}):(\d{2}):(\d{2})\.(\d{3})\] (.*)$"
)


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str
    avg_logprob: float | None = None
    no_speech_prob: float | None = None


def timecode_problem(segments: Sequence[Segment], duration: float) -> str | None:
    """Why these segment times cannot be trusted, or None: starts and ends must not go back,
    each end is at or after its start, and the last end is within the file."""
    prev_start = prev_end = 0.0
    for n, s in enumerate(segments, 1):
        if s.start < 0:
            return f"segment {n} starts before 0 ({s.start:.3f} s)"
        if s.end < s.start:
            return f"segment {n} ends before it starts ({s.start:.3f} s to {s.end:.3f} s)"
        if s.start < prev_start:
            return (
                f"segment {n} starts at {s.start:.3f} s, before segment {n - 1} "
                f"({prev_start:.3f} s)"
            )
        if s.end < prev_end:
            return (
                f"segment {n} ends at {s.end:.3f} s, before segment {n - 1} ends ({prev_end:.3f} s)"
            )
        if s.end > duration + END_TOLERANCE:
            return (
                f"segment {n} ends at {s.end:.3f} s, past the end of the recording "
                f"({duration:.3f} s)"
            )
        prev_start, prev_end = s.start, s.end
    return None


def speech_problem(segments: Sequence[Segment]) -> str | None:
    if not any(s.text.strip() for s in segments):
        return "no speech recognised"
    return None


def format_timecode(seconds: float) -> str:
    total = round(seconds * 1000)
    h, rest = divmod(total, 3_600_000)
    m, rest = divmod(rest, 60_000)
    return f"{h:02d}:{m:02d}:{rest // 1000:02d}.{rest % 1000:03d}"


def _seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def sidecar_text(segments: Sequence[Segment]) -> str:
    return "".join(
        f"[{format_timecode(s.start)} --> {format_timecode(s.end)}] {' '.join(s.text.split())}\n"
        for s in segments
    )


def read_sidecar(text: str) -> tuple[Segment, ...]:
    out: list[Segment] = []
    for n, line in enumerate(text.splitlines(), 1):
        m = _LINE.match(line)
        if not m:
            raise ValueError(f"line {n} is not a time-coded segment: {line[:60]!r}")
        g = m.groups()
        out.append(Segment(_seconds(*g[0:4]), _seconds(*g[4:8]), g[8]))
    return tuple(out)


def tokens(text: str) -> list[str]:
    """Words for counting: lower case, punctuation removed, hyphens read as spaces."""
    return re.sub(r"[^\w' ]+", " ", text.lower().replace("-", " ").replace("_", " ")).split()


def word_count(segments: Sequence[Segment]) -> int:
    return sum(len(tokens(s.text)) for s in segments)


@dataclass(frozen=True)
class WordErrors:
    reference_words: int
    substitutions: int
    deletions: int
    insertions: int

    @property
    def errors(self) -> int:
        return self.substitutions + self.deletions + self.insertions

    @property
    def hits(self) -> int:
        return self.reference_words - self.substitutions - self.deletions

    @property
    def wer(self) -> float:
        return self.errors / self.reference_words if self.reference_words else 1.0


def _align(ref: list[str], hyp: list[str], *, free_ends: bool) -> tuple[WordErrors, int, int]:
    """Edit distance on words; with `free_ends` the reference may match any stretch of `hyp`
    (the unmatched words on either side cost nothing). Returns the counts and the stretch
    [start, end) of `hyp` that was matched."""
    # cell: (cost, subs, dels, inss, start)
    prev = [(0, 0, 0, 0, j) if free_ends else (j, 0, 0, j, 0) for j in range(len(hyp) + 1)]
    for i in range(1, len(ref) + 1):
        row = [(i, 0, i, 0, 0)]
        for j in range(1, len(hyp) + 1):
            c, s, d, n, st = prev[j - 1]
            diag = (c, s, d, n, st) if ref[i - 1] == hyp[j - 1] else (c + 1, s + 1, d, n, st)
            c, s, d, n, st = prev[j]
            up = (c + 1, s, d + 1, n, st)
            c, s, d, n, st = row[j - 1]
            left = (c + 1, s, d, n + 1, st)
            row.append(min(diag, up, left, key=lambda cell: (cell[0], -cell[4])))
        prev = row
    end = min(range(len(hyp) + 1), key=lambda j: (prev[j][0], j)) if free_ends and hyp else len(hyp)
    _, s, d, n, start = prev[end]
    return WordErrors(len(ref), s, d, n), start, end


def word_error_rate(reference: str, hypothesis: str) -> WordErrors:
    return _align(tokens(reference), tokens(hypothesis), free_ends=False)[0]


@dataclass(frozen=True)
class SpotCheck:
    result: WordErrors
    found: bool
    start: float | None  # seconds: the first segment the matched stretch touches
    end: float | None  # seconds: the last


def spot_check(segments: Sequence[Segment], passage: str) -> SpotCheck:
    """Align a known passage with the best matching stretch of the transcript."""
    words: list[str] = []
    owner: list[int] = []
    for i, s in enumerate(segments):
        found = tokens(s.text)
        words += found
        owner += [i] * len(found)
    ref = tokens(passage)
    result, a, b = _align(ref, words, free_ends=True)
    if not ref or b <= a:
        return SpotCheck(result, False, None, None)
    first, last = segments[owner[a]], segments[owner[b - 1]]
    return SpotCheck(result, result.wer <= FOUND_AT, first.start, last.end)
