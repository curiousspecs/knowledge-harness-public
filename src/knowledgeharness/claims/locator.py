"""Locators: where in a cited work the passage is (data model section 5)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_ROMAN = r"[ivxlcdm]{1,8}"
_PAGE = rf"(?:\d{{1,5}}[a-z]?|{_ROMAN})"
_TIMECODE = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?(?:\s*[-–—]\s*\d{1,2}:\d{2}(?::\d{2})?)?$")
_SECTION = re.compile(
    r"^(?:ch(?:apter|\.)?|sec(?:tion|\.)?|§|part|scene|reel|act|book|canto|verse|l(?:ine)?s?\.?)"
    r"\s*\.?\s*[\w.\-–]+$",
    re.I,
)
_RANGE = re.compile(rf"^({_PAGE})\s*[-–—]\s*({_PAGE})$", re.I)
_SINGLE = re.compile(rf"^{_PAGE}$", re.I)


@dataclass(frozen=True)
class Locator:
    type: str  # page, range, section, timecode
    value: str
    printed_or_index: str = "printed"

    def pages(self) -> tuple[str, str] | None:
        """First and last printed page label of a page or a range."""
        if self.type == "page":
            return self.value, self.value
        if self.type == "range":
            a, b = self.value.split("-")
            return a, b
        return None

    def to_dict(self) -> dict[str, str]:
        return {"type": self.type, "value": self.value, "printed_or_index": self.printed_or_index}


def parse_locator(raw: str | None) -> Locator | None:
    if raw is None:
        return None
    text = raw.strip().rstrip(".").strip()
    text = re.sub(r"^(?:pp?\.|pages?)\s*", "", text, flags=re.I).strip()
    if not text:
        return None
    if _TIMECODE.match(text):
        return Locator("timecode", re.sub(r"\s+", "", text.replace("–", "-").replace("—", "-")))
    m = _RANGE.match(text)
    if m:
        return Locator("range", f"{m.group(1).lower()}-{m.group(2).lower()}")
    if _SINGLE.match(text):
        return Locator("page", text.lower())
    if _SECTION.match(text):
        return Locator("section", text.lower())
    return None
