"""Form limits (KH-51): the target's word and character limits are data on the piece, and the
draft is counted against them by script. Counts and limits are always printed together."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

_BACK = re.compile(
    r"^#{1,6}[ \t]*(?:references|bibliography|works cited|notes|endnotes|footnotes|sources)"
    r"[ \t]*#*[ \t]*$",
    re.I | re.M,
)
_HEADING = re.compile(r"^#{1,6}[ \t].*$", re.M)
_FRONT = re.compile(r"\A---[ \t]*\n.*?\n---[ \t]*(?=\n|\Z)", re.S)
_FN_DEF = re.compile(r"^\[\^[^\]\s]+\]:.*(?:\n(?:    |\t).*)*", re.M)
_MARKS = re.compile(r"\[\^[^\]\s]+\]|^\[\d+\][ \t]+|(?<=\s)\[\d+\](?=\s)", re.M)


@dataclass(frozen=True)
class FormLimits:
    words_max: int | None = None
    words_min: int | None = None
    chars_max: int | None = None
    chars_min: int | None = None
    spaces: bool = True  # characters counted with spaces
    scope: str = "body"  # body: before the references and notes; all: the whole file

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> FormLimits:
        keys = cls.__dataclass_fields__
        return cls(**{k: v for k, v in data.items() if k in keys})  # type: ignore[arg-type]


@dataclass(frozen=True)
class FormFinding:
    limit: str  # words or characters
    count: int
    maximum: int | None = None
    minimum: int | None = None

    def text(self) -> str:
        if self.maximum is not None and self.count > self.maximum:
            return f"{self.limit}: {self.count} over the limit of {self.maximum}"
        return f"{self.limit}: {self.count} under the minimum of {self.minimum}"


def counted_text(text: str, scope: str) -> str:
    text = _FRONT.sub("", text)
    if scope == "body":
        back = _BACK.search(text)
        if back:
            text = text[: back.start()]
    text = _FN_DEF.sub("", text)
    text = _HEADING.sub("", text)
    text = _MARKS.sub("", text)
    return text


def counts(text: str, limits: FormLimits) -> tuple[int, int]:
    body = counted_text(text, limits.scope)
    words = sum(1 for w in body.split() if any(c.isalnum() for c in w))
    flat = " ".join(body.split())
    chars = len(flat) if limits.spaces else len("".join(flat.split()))
    return words, chars


def limit_findings(text: str, limits: FormLimits) -> list[FormFinding]:
    words, chars = counts(text, limits)
    out: list[FormFinding] = []
    for name, count, lo, hi in (
        ("words", words, limits.words_min, limits.words_max),
        ("characters", chars, limits.chars_min, limits.chars_max),
    ):
        if (hi is not None and count > hi) or (lo is not None and count < lo):
            out.append(FormFinding(name, count, hi, lo))
    return out


def form_findings(text: str, limits: FormLimits) -> list[FormFinding]:
    return limit_findings(text, limits)
