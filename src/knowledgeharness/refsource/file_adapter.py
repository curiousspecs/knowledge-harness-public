# ruff: noqa: RUF001
"""The `file` adapter of the Reference Source port: BibTeX and CSL-JSON exports.

Read-only. Any reference manager can write one of these formats.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from knowledgeharness.refsource.latex import latex_to_text
from knowledgeharness.refsource.port import FileLocation, Person, Reference, ReferenceFormatError
from knowledgeharness.textnorm import normalise_doi

_BIB_TYPES = {
    "article": "article", "book": "book", "booklet": "book", "incollection": "chapter",
    "inbook": "chapter", "techreport": "report", "report": "report",
}  # fmt: skip
_CSL_TYPES = {
    "article-journal": "article", "article": "article", "book": "book", "chapter": "chapter",
    "report": "report",
}  # fmt: skip


def _dashes(s: str) -> str:
    return re.sub(r"\s*(?:--|[–—])\s*", "-", s)


def _text(raw: str) -> str:
    s = latex_to_text(raw)
    return s.replace("---", "—").replace("--", "–")


# -- BibTeX -----------------------------------------------------------------------------------


class _Scanner:
    def __init__(self, text: str) -> None:
        self.t = text
        self.i = 0

    def line(self, pos: int | None = None) -> int:
        return self.t.count("\n", 0, self.i if pos is None else pos) + 1

    def skip_space(self) -> None:
        while self.i < len(self.t) and self.t[self.i].isspace():
            self.i += 1

    def balanced(self, open_ch: str, close_ch: str) -> str:
        """Text inside a balanced group starting at self.i (which is on the opening char)."""
        start, depth = self.i, 0
        while self.i < len(self.t):
            ch = self.t[self.i]
            if ch == "\\":
                self.i += 2
                continue
            if ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    inner = self.t[start + 1 : self.i]
                    self.i += 1
                    return inner
            self.i += 1
        raise ReferenceFormatError(f"line {self.line(start)}: unbalanced {open_ch}")

    def quoted(self) -> str:
        start = self.i
        self.i += 1
        depth = 0
        out_start = self.i
        while self.i < len(self.t):
            ch = self.t[self.i]
            if ch == "\\":
                self.i += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            elif ch == '"' and depth == 0:
                inner = self.t[out_start : self.i]
                self.i += 1
                return inner
            self.i += 1
        raise ReferenceFormatError(f"line {self.line(start)}: unterminated quoted value")

    def value(self, macros: dict[str, str]) -> str:
        parts: list[str] = []
        while True:
            self.skip_space()
            if self.i >= len(self.t):
                raise ReferenceFormatError(f"line {self.line()}: value expected")
            ch = self.t[self.i]
            if ch == "{":
                parts.append(self.balanced("{", "}"))
            elif ch == '"':
                parts.append(self.quoted())
            else:
                m = re.compile(r"[A-Za-z0-9_:.\-]+").match(self.t, self.i)
                if not m:
                    raise ReferenceFormatError(f"line {self.line()}: value expected")
                self.i = m.end()
                word = m.group(0)
                parts.append(macros.get(word.lower(), word))
            self.skip_space()
            if self.i < len(self.t) and self.t[self.i] == "#":
                self.i += 1
                continue
            return "".join(parts)


def _split_authors(raw: str) -> list[str]:
    parts: list[str] = []
    depth, i = 0, 0
    cur: list[str] = []
    while i < len(raw):
        ch = raw[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if depth == 0 and re.match(r"\s+and\s+", raw[i:], flags=re.IGNORECASE):
            m = re.match(r"\s+and\s+", raw[i:], flags=re.IGNORECASE)
            assert m is not None
            parts.append("".join(cur))
            cur = []
            i += m.end()
            continue
        cur.append(ch)
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def _split_top(s: str, sep: str) -> list[str]:
    out: list[str] = []
    depth = 0
    cur: list[str] = []
    for ch in s:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if ch == sep and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def _person(raw: str) -> Person:
    raw = raw.strip()
    if raw.startswith("{") and raw.endswith("}") and "}" not in raw[1:-1].split("{")[0:1][0]:
        inner = raw[1:-1]
        if inner.count("{") == inner.count("}"):
            return Person(_text(inner))
    parts = [p.strip() for p in _split_top(raw, ",")]
    if len(parts) > 1:
        return Person(_text(parts[0]), _text(parts[-1]))
    tokens = raw.split()
    if len(tokens) == 1:
        return Person(_text(tokens[0]))
    i = len(tokens) - 1
    while i > 1 and tokens[i - 1][:1].islower():
        i -= 1
    return Person(_text(" ".join(tokens[i:])), _text(" ".join(tokens[:i])))


def _authors(raw: str) -> tuple[tuple[Person, ...], bool]:
    people: list[Person] = []
    et_al = False
    for name in _split_authors(raw):
        if name.lower() == "others":
            et_al = True
        else:
            people.append(_person(name))
    return tuple(people), et_al


def _parse_bibtex(text: str) -> list[tuple[str, str, dict[str, str]]]:
    sc = _Scanner(text)
    macros: dict[str, str] = {}
    entries: list[tuple[str, str, dict[str, str]]] = []
    seen: set[str] = set()
    while True:
        at = text.find("@", sc.i)
        if at < 0:
            return entries
        sc.i = at + 1
        m = re.compile(r"[A-Za-z]+").match(text, sc.i)
        if not m:
            raise ReferenceFormatError(f"line {sc.line()}: entry type expected after @")
        kind = m.group(0).lower()
        sc.i = m.end()
        sc.skip_space()
        if sc.i >= len(text) or text[sc.i] not in "{(":
            raise ReferenceFormatError(f"line {sc.line()}: '{{' expected after @{kind}")
        close = "}" if text[sc.i] == "{" else ")"
        open_ch = text[sc.i]
        if kind in ("comment", "preamble"):
            sc.balanced(open_ch, close)
            continue
        if kind == "string":
            start = sc.i
            body = sc.balanced(open_ch, close)
            name, _, rest = body.partition("=")
            sub = _Scanner(rest)
            macros[name.strip().lower()] = sub.value(macros)
            sc.i = max(sc.i, start)
            continue
        start = sc.i
        body_end_scan = _Scanner(text)
        body_end_scan.i = start
        body_end_scan.balanced(open_ch, close)  # raises, with its line, if unbalanced
        sc.i += 1
        km = re.compile(r"\s*([^,\s]+)\s*,").match(text, sc.i)
        if not km:
            raise ReferenceFormatError(f"line {sc.line()}: citation key expected")
        key = km.group(1)
        if key in seen:
            raise ReferenceFormatError(f"line {sc.line()}: duplicate key {key}")
        seen.add(key)
        sc.i = km.end()
        fields: dict[str, str] = {}
        while True:
            sc.skip_space()
            if sc.i >= len(text):
                raise ReferenceFormatError(f"line {sc.line(start)}: entry {key} is not closed")
            if text[sc.i] == close:
                sc.i += 1
                break
            if text[sc.i] == ",":
                sc.i += 1
                continue
            fm = re.compile(r"([A-Za-z][A-Za-z0-9_\-]*)\s*=").match(text, sc.i)
            if not fm:
                raise ReferenceFormatError(f"line {sc.line()}: field name expected in {key}")
            sc.i = fm.end()
            fields[fm.group(1).lower()] = sc.value(macros)
        entries.append((kind, key, fields))


def _bib_reference(kind: str, key: str, f: dict[str, str]) -> tuple[Reference, FileLocation]:
    authors, et_al = _authors(f["author"]) if "author" in f else ((), False)
    year = f.get("year") or f.get("date", "")[:4] or None
    container = f.get("journal") or f.get("journaltitle") or f.get("booktitle")
    ref = Reference(
        key=key,
        item_type=_BIB_TYPES.get(kind, "other"),
        title=_text(f["title"]) if "title" in f else None,
        authors=authors,
        year=_text(year) if year else None,
        container=_text(container) if container else None,
        doi=normalise_doi(_text(f["doi"])) if "doi" in f else None,
        volume=_text(f["volume"]) if "volume" in f else None,
        issue=_text(f["number"]) if "number" in f else None,
        pages=_dashes(_text(f["pages"])) if "pages" in f else None,
        publisher=_text(f["publisher"]) if "publisher" in f else None,
        isbn=_text(f["isbn"]) if "isbn" in f else None,
        et_al=et_al,
    )
    return ref, FileLocation(file=f["file"].strip() if f.get("file") else None)


# -- CSL-JSON ---------------------------------------------------------------------------------


def _csl_year(item: dict[str, Any]) -> str | None:
    issued = item.get("issued")
    if isinstance(issued, dict):
        parts = issued.get("date-parts")
        if parts and parts[0]:
            return str(parts[0][0])
        raw = issued.get("raw") or issued.get("literal")
        if raw:
            m = re.search(r"\d{4}", str(raw))
            return m.group(0) if m else None
    return None


def _csl_reference(item: dict[str, Any]) -> Reference:
    people: list[Person] = []
    et_al = False
    for a in item.get("author") or []:
        literal = a.get("literal") or a.get("name")
        if literal is not None and not a.get("family"):
            if str(literal).strip().lower() == "others":
                et_al = True
            else:
                people.append(Person(str(literal)))
        else:
            people.append(Person(str(a.get("family", "")), str(a.get("given", ""))))

    def s(name: str) -> str | None:
        v = item.get(name)
        return str(v) if v not in (None, "") else None

    page = s("page")
    return Reference(
        key=str(item["id"]),
        item_type=_CSL_TYPES.get(str(item.get("type")), "other"),
        title=s("title"),
        authors=tuple(people),
        year=_csl_year(item),
        container=s("container-title"),
        doi=normalise_doi(s("DOI")),
        volume=s("volume"),
        issue=s("issue"),
        pages=_dashes(page) if page else None,
        publisher=s("publisher"),
        isbn=s("ISBN"),
        et_al=et_al,
    )


class FileSource:
    """A BibTeX (`.bib`) or CSL-JSON (`.json`) export read through the port. Read-only."""

    name = "file"

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    def _load(self) -> list[tuple[Reference, FileLocation]]:
        raw = self._path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        suffix = self._path.suffix.lower()
        if suffix in (".bib", ".bibtex"):
            return [_bib_reference(k, key, f) for k, key, f in _parse_bibtex(raw)]
        if suffix == ".json":
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ReferenceFormatError(f"{self._path.name}: not valid JSON: {exc}") from exc
            if isinstance(data, dict):
                data = data.get("items", data.get("references"))
            if not isinstance(data, list):
                raise ReferenceFormatError(f"{self._path.name}: expected a list of CSL items")
            return [(_csl_reference(i), FileLocation()) for i in data]
        raise ReferenceFormatError(f"{self._path.name}: unsupported export format {suffix!r}")

    def list_items(self) -> list[Reference]:
        return [ref for ref, _loc in self._load()]

    def get(self, key_or_doi: str) -> Reference | None:
        wanted = key_or_doi.strip()
        items = self._load()
        for ref, _loc in items:
            if ref.key == wanted:
                return ref
        doi = normalise_doi(wanted)
        for ref, _loc in items:
            if doi is not None and ref.doi == doi:
                return ref
        return None

    def locate(self, key: str) -> FileLocation:
        for ref, loc in self._load():
            if ref.key == key:
                return loc
        raise KeyError(key)
