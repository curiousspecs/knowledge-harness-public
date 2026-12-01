"""LaTeX accents and escapes in BibTeX values, decoded to Unicode."""

from __future__ import annotations

import re
import unicodedata

_COMBINING = {
    "'": "\u0301", "`": "\u0300", '"': "\u0308", "^": "\u0302", "~": "\u0303", "=": "\u0304",
    ".": "\u0307", "u": "\u0306", "v": "\u030c", "H": "\u030b", "c": "\u0327", "d": "\u0323",
    "b": "\u0331", "k": "\u0328", "r": "\u030a",
}  # fmt: skip
_SPECIAL = {
    "ss": "ß", "o": "ø", "O": "Ø", "aa": "å", "AA": "Å", "ae": "æ", "AE": "Æ", "oe": "œ",
    "OE": "Œ", "l": "ł", "L": "Ł", "i": "i", "j": "j",
}  # fmt: skip
_ESCAPES = re.compile(r"\\([&%$#_])")
_SYMBOL_ACCENT = re.compile(r"\\(['`\"^~=.])\s*(?:\{\s*\\?([A-Za-z])\s*\}|\\?([A-Za-z]))")
_LETTER_ACCENT = re.compile(r"\\([uvHcdbkr])(?:\s*\{\s*\\?([A-Za-z])\s*\}|\s+([A-Za-z]))")
_SPECIAL_RE = re.compile(r"\\(ss|aa|AA|ae|AE|oe|OE|o|O|l|L|i|j)(?![A-Za-z])\s?")
_COMMAND = re.compile(r"\\[A-Za-z]+\*?\s?")


def latex_to_text(s: str) -> str:
    """Decode accents and escapes, drop commands and braces, collapse white space."""
    s = _ESCAPES.sub(r"\1", s)

    def accent(m: re.Match[str]) -> str:
        letter = m.group(2) or m.group(3)
        return unicodedata.normalize("NFC", letter + _COMBINING[m.group(1)])

    s = _SYMBOL_ACCENT.sub(accent, s)
    s = _LETTER_ACCENT.sub(accent, s)
    s = _SPECIAL_RE.sub(lambda m: _SPECIAL[m.group(1)], s)
    s = _COMMAND.sub("", s)
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", s).strip()
