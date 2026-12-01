# ruff: noqa: E501
"""Scholarly indexes (Crossref, OpenAlex): transports, recordings, politeness, clients.

One request at a time per index, spacing and back-off from `Politeness`, every authoritative
answer cached on disk, no contact address, name or key in any request. A failed lookup is
`failed` with its cause; it is never `none` and never a find.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import quote, urlparse

from knowledgeharness import __version__
from knowledgeharness.citations.model import Candidate, IndexRecord, Retraction
from knowledgeharness.clock import Clock
from knowledgeharness.refsource import Person, Reference
from knowledgeharness.textnorm import (
    THRESHOLDS,
    normalise_doi,
    same_surname,
    title_or_main_similarity,
)

USER_AGENT = f"knowledgeharness/{__version__}"
_RETRACTION_TYPES = frozenset({"retraction", "withdrawal", "removal"})

CROSSREF_SELECT = (
    "DOI,title,author,issued,published-print,published-online,container-title,volume,issue,"
    "page,type,update-to,updated-by"
)
OPENALEX_SELECT = (
    "id,doi,title,display_name,authorships,publication_year,publication_date,biblio,"
    "primary_location,type,is_retracted"
)


# -- transports -----------------------------------------------------------------------------


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


class TransportError(Exception):
    """No HTTP answer at all: unreachable, timed out, or no recording."""

    def __init__(self, cause: str) -> None:
        super().__init__(cause)
        self.cause = cause


class Transport(Protocol):
    def get(self, url: str, headers: Mapping[str, str] | None = None) -> HttpResponse: ...


def _recording_path(root: Path, url: str) -> Path:
    host = urlparse(url).netloc
    return Path(root) / host / f"{hashlib.sha256(url.encode('utf-8')).hexdigest()}.json"


def _read_recording(root: Path, url: str) -> HttpResponse | None:
    path = _recording_path(root, url)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    body = data["body"].encode("utf-8") if "body" in data else b""
    headers = {"content-type": data.get("content_type", "")}
    return HttpResponse(int(data["status"]), headers, body)


class ReplayTransport:
    """Answers from recording files and never opens a socket."""

    def __init__(self, root: Path | str) -> None:
        self._root = Path(root)

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> HttpResponse:
        resp = _read_recording(self._root, url)
        if resp is None:
            raise TransportError(f"no recording for {url}")
        return resp


def _storable(resp: HttpResponse) -> bool:
    return resp.status in (200, 404) and len(resp.body) > 0


class RecordingTransport:
    """Cache, then the inner transport: each authoritative answer (HTTP 200 or 404 with a
    body) is written once as a recording; 429, 5xx and empty bodies are never stored."""

    def __init__(self, inner: Transport, root: Path | str, *, clock: Clock) -> None:
        self._inner = inner
        self._root = Path(root)
        self._clock = clock

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> HttpResponse:
        cached = _read_recording(self._root, url)
        if cached is not None:
            return cached
        resp = self._inner.get(url, headers)
        if _storable(resp):
            path = _recording_path(self._root, url)
            path.parent.mkdir(parents=True, exist_ok=True)
            record = {
                "url": url,
                "status": resp.status,
                "content_type": dict((k.lower(), v) for k, v in resp.headers.items()).get(
                    "content-type", "application/json"
                ),
                "recorded_at": self._clock.now().isoformat(),
                "body": resp.body.decode("utf-8"),
            }
            tmp = path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
            )
            os.replace(tmp, path)
        return resp


class LiveTransport:
    """HTTPS GET with urllib. Sends a generic product User-Agent and nothing that names anyone."""

    def __init__(self, timeout: float = 20.0) -> None:
        self._timeout = timeout

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> HttpResponse:
        req = urllib.request.Request(url, headers=dict(headers or {}), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as r:
                return HttpResponse(r.status, dict(r.headers.items()), r.read())
        except urllib.error.HTTPError as exc:
            return HttpResponse(exc.code, dict(exc.headers.items()), exc.read())
        except TimeoutError:
            raise TransportError("timed out") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise TransportError("timed out") from None
            raise TransportError(f"network unreachable ({exc.reason})") from None
        except OSError as exc:
            raise TransportError(f"network unreachable ({exc})") from None


# -- politeness -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Politeness:
    """Crossref public pool: one list query per second. OpenAlex: ten requests per second."""

    spacing_s: Mapping[str, float] = field(
        default_factory=lambda: {"crossref": 1.0, "openalex": 0.2}
    )
    max_attempts: int = 4
    backoff_base_s: float = 1.0
    backoff_cap_s: float = 20.0


# -- answers ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Answer:
    index: str
    via: str  # doi or title
    query: str
    status: Literal["yes", "none", "failed"]
    records: tuple[IndexRecord, ...] = ()
    possible: tuple[Candidate, ...] = ()
    response_refs: tuple[str, ...] = ()
    retrieved_at: str = ""
    cause: str | None = None


def _is_failure(ans: Answer) -> bool:
    return ans.status == "failed"


def _response_problem(name: str, resp: HttpResponse) -> str | None:
    if len(resp.body) == 0:
        return f"{name}: empty response body (HTTP {resp.status})"
    if resp.status >= 500 or (resp.status >= 400 and resp.status not in (404, 429)):
        return f"{name}: HTTP {resp.status}"
    return None


def _first_int(date: Any) -> int | None:
    try:
        return int(date["date-parts"][0][0])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def _year_of(value: Any) -> int | None:
    m = re.match(r"\s*(\d{4})", str(value or ""))
    return int(m.group(1)) if m else None


def _first(value: Any) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    return str(value) if value not in (None, "") else None


def parse_crossref_item(
    item: dict[str, Any], *, response_ref: str = "", retrieved_at: str = "", via: str = "doi"
) -> IndexRecord:
    people = []
    for a in item.get("author") or []:
        fam = a.get("family") or a.get("name") or ""
        people.append(Person(str(fam), str(a.get("given", ""))))
    issued = _first_int(item.get("issued"))
    online = _first_int(item.get("published-online"))
    printed = _first_int(item.get("published-print"))
    years = tuple(sorted({y for y in (issued, online, printed) if y is not None}))
    year = issued if issued is not None else (years[0] if years else None)
    retraction: Retraction | None = None
    if "updated-by" in item:
        flagged = any(
            str(u.get("type", "")).lower() in _RETRACTION_TYPES for u in item["updated-by"] or []
        )
        retraction = Retraction(flagged, ("crossref",))
    notice = any(
        str(u.get("type", "")).lower() in _RETRACTION_TYPES for u in item.get("update-to") or []
    )
    kind = {
        "journal-article": "article",
        "book": "book",
        "book-chapter": "chapter",
        "report": "report",
    }
    raw_type = str(item.get("type", "")) or None
    return IndexRecord(
        index="crossref",
        title=_first(item.get("title")),
        authors=tuple(people),
        year=year,
        years=years,
        container=_first(item.get("container-title")),
        doi=normalise_doi(item.get("DOI")),
        volume=_first(item.get("volume")),
        issue=_first(item.get("issue")),
        pages=_first(item.get("page")),
        item_type=kind.get(raw_type or "", raw_type),
        retraction=retraction,
        is_notice=notice,
        response_ref=response_ref,
        retrieved_at=retrieved_at,
        via=via,
    )


def _split_name(display: str) -> Person:
    tokens = display.split()
    if not tokens:
        return Person("")
    return Person(tokens[-1], " ".join(tokens[:-1]))


def parse_openalex_work(
    work: dict[str, Any], *, response_ref: str = "", retrieved_at: str = "", via: str = "doi"
) -> IndexRecord:
    people = [
        _split_name(str((a.get("author") or {}).get("display_name", "")))
        for a in work.get("authorships") or []
    ]
    year = work.get("publication_year")
    date_year = _year_of(work.get("publication_date"))
    years = tuple(sorted({int(y) for y in (year, date_year) if y is not None}))
    biblio = work.get("biblio") or {}
    first, last = biblio.get("first_page"), biblio.get("last_page")
    pages = None
    if first:
        pages = str(first) if not last or last == first else f"{first}-{last}"
    source = (work.get("primary_location") or {}).get("source") or {}
    retraction = (
        Retraction(bool(work["is_retracted"]), ("openalex",)) if "is_retracted" in work else None
    )
    return IndexRecord(
        index="openalex",
        title=work.get("title") or work.get("display_name"),
        authors=tuple(people),
        year=int(year) if year is not None else None,
        years=years,
        container=source.get("display_name"),
        doi=normalise_doi(work.get("doi")),
        volume=biblio.get("volume"),
        issue=biblio.get("issue"),
        pages=pages,
        item_type=work.get("type"),
        retraction=retraction,
        response_ref=response_ref,
        retrieved_at=retrieved_at,
        via=via,
    )


# -- clients --------------------------------------------------------------------------------------


class _Index:
    name = ""

    def lookup_doi(self, doi: str) -> Answer:
        raise NotImplementedError

    def search_title(self, ref: Reference) -> Answer:
        raise NotImplementedError

    def __init__(
        self,
        transport: Transport,
        *,
        clock: Clock,
        sleep: Callable[[float], None] = time.sleep,
        politeness: Politeness | None = None,
    ) -> None:
        self._transport = transport
        self._clock = clock
        self._sleep = sleep
        self._pol = politeness or Politeness()
        self._lock = threading.Lock()
        self._last: Any = None
        self._slept = 0.0

    def _wait(self, seconds: float) -> None:
        self._sleep(seconds)
        self._slept += seconds

    def _spacing(self) -> None:
        if self._last is None:
            return
        elapsed = (self._clock.now() - self._last).total_seconds() + self._slept
        need = self._pol.spacing_s.get(self.name, 0.0) - elapsed
        if need > 0:
            self._wait(need)

    def _get(self, url: str) -> tuple[HttpResponse | None, str | None, str]:
        """One request at a time for this index. Returns (response, failure cause, response ref)."""
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        with self._lock:
            for attempt in range(1, self._pol.max_attempts + 1):
                self._spacing()
                self._last, self._slept = self._clock.now(), 0.0
                try:
                    resp = self._transport.get(url, headers)
                except TransportError as exc:
                    return None, f"{self.name}: {exc.cause}", ""
                if resp.status != 429:
                    problem = _response_problem(self.name, resp)
                    ref = hashlib.sha256(resp.body).hexdigest()
                    return (None, problem, ref) if problem else (resp, None, ref)
                hint = _retry_after(resp.headers)
                cap = self._pol.backoff_cap_s
                if hint is not None and hint > cap:
                    return (
                        None,
                        (
                            f"{self.name}: HTTP 429, retry after {int(hint)} s "
                            f"(longer than the {cap:g} s cap)"
                        ),
                        "",
                    )
                if attempt == self._pol.max_attempts:
                    return (
                        None,
                        (f"{self.name}: HTTP 429 after {self._pol.max_attempts} attempts"),
                        "",
                    )
                self._wait(
                    hint
                    if hint is not None
                    else min(self._pol.backoff_base_s * 2 ** (attempt - 1), cap)
                )
        return None, f"{self.name}: no attempt made", ""

    def _json(self, url: str) -> tuple[Any, str | None, str, int]:
        resp, cause, ref = self._get(url)
        if resp is None:
            return None, cause, ref, 0
        if resp.status == 404:
            return None, None, ref, 404
        try:
            return json.loads(resp.body.decode("utf-8")), None, ref, resp.status
        except (ValueError, UnicodeDecodeError):
            return None, f"{self.name}: unparseable response", ref, resp.status

    def _failed(self, via: str, query: str, cause: str | None, ref: str = "") -> Answer:
        return Answer(self.name, via, query, "failed", cause=cause or f"{self.name}: failed",
                      response_refs=(ref,) if ref else (), retrieved_at=self._clock.now().isoformat())  # fmt: skip

    def _score(self, cited: str, found: str | None) -> float:
        return title_or_main_similarity(cited, found) if found else 0.0

    def _pick(
        self, ref: Reference, scored: list[tuple[float, IndexRecord]]
    ) -> tuple[IndexRecord | None, tuple[Candidate, ...]]:
        scored.sort(key=lambda t: -t[0])
        possible = tuple(
            Candidate(r.title or "", r.year, r.doi, s)
            for s, r in scored
            if THRESHOLDS.possible <= s < THRESHOLDS.accept
        )
        if not scored or scored[0][0] < THRESHOLDS.accept:
            return None, possible
        rec = scored[0][1]
        short = len((ref.title or "").split()) < 4 and ref.authors
        if short and not any(
            same_surname(a.family, b.family) for a in ref.authors for b in rec.authors
        ):
            return None, possible
        return rec, possible


def _retry_after(headers: Mapping[str, str]) -> float | None:
    for k, v in headers.items():
        if k.lower() == "retry-after":
            try:
                return float(v)
            except ValueError:
                return None
    return None


def _q(**params: str) -> str:
    return "&".join(f"{k}={quote(v, safe=':/,()-._~')}" for k, v in params.items())


class CrossrefIndex(_Index):
    name = "crossref"
    base = "https://api.crossref.org/works"

    def _items(
        self, via: str, query: str, url: str
    ) -> tuple[list[dict[str, Any]] | None, Answer | None, str]:
        data, cause, ref, _status = self._json(url)
        if cause is not None or data is None:
            return None, self._failed(via, query, cause or f"{self.name}: no answer", ref), ref
        items = (data.get("message") or {}).get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            return (
                None,
                self._failed(via, query, f"{self.name}: unexpected response shape", ref),
                ref,
            )
        return items, None, ref

    def lookup_doi(self, doi: str) -> Answer:
        d = normalise_doi(doi) or doi
        url = f"{self.base}?{_q(filter='doi:' + d, rows='1', select=CROSSREF_SELECT)}"
        items, failure, ref = self._items("doi", d, url)
        if failure is not None:
            return failure
        assert items is not None
        now = self._clock.now().isoformat()
        if not items:
            return Answer(self.name, "doi", d, "none", response_refs=(ref,), retrieved_at=now)
        rec = parse_crossref_item(items[0], response_ref=ref, retrieved_at=now, via="doi")
        return Answer(self.name, "doi", d, "yes", (rec,), response_refs=(ref,), retrieved_at=now)

    def search_title(self, ref: Reference) -> Answer:
        surname = ref.authors[0].family if ref.authors else ""
        text = f"{ref.title or ''} {surname}".strip()
        url = f"{self.base}?{_q(**{'query.bibliographic': text, 'rows': '5', 'select': CROSSREF_SELECT})}"
        items, failure, rref = self._items("title", text, url)
        if failure is not None:
            return failure
        assert items is not None
        now = self._clock.now().isoformat()
        recs = [
            parse_crossref_item(i, response_ref=rref, retrieved_at=now, via="title") for i in items
        ]
        scored = [(self._score(ref.title or "", r.title), r) for r in recs]
        best, possible = self._pick(ref, scored)
        if best is None:
            return Answer(
                self.name,
                "title",
                text,
                "none",
                possible=possible,
                response_refs=(rref,),
                retrieved_at=now,
            )
        return Answer(
            self.name, "title", text, "yes", (best,), response_refs=(rref,), retrieved_at=now
        )


class OpenAlexIndex(_Index):
    name = "openalex"
    base = "https://api.openalex.org"

    def lookup_doi(self, doi: str) -> Answer:
        d = normalise_doi(doi) or doi
        url = f"{self.base}/works/https://doi.org/{quote(d, safe=':/,()-._~')}?select={OPENALEX_SELECT}"
        data, cause, ref, status = self._json(url)
        now = self._clock.now().isoformat()
        if cause is not None:
            return self._failed("doi", d, cause, ref)
        if status == 404:
            return Answer(self.name, "doi", d, "none", response_refs=(ref,), retrieved_at=now)
        if not isinstance(data, dict) or "id" not in data:
            return self._failed("doi", d, f"{self.name}: unexpected response shape", ref)
        rec = parse_openalex_work(data, response_ref=ref, retrieved_at=now, via="doi")
        return Answer(self.name, "doi", d, "yes", (rec,), response_refs=(ref,), retrieved_at=now)

    def search_title(self, ref: Reference) -> Answer:
        text = (ref.title or "")[:200]
        url = f"{self.base}/autocomplete/works?{_q(q=text)}"
        data, cause, aref, _status = self._json(url)
        now = self._clock.now().isoformat()
        if cause is not None:
            return self._failed("title", text, cause, aref)
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            return self._failed("title", text, f"{self.name}: unexpected response shape", aref)
        cands = sorted(
            ((self._score(ref.title or "", c.get("display_name")), c) for c in results),
            key=lambda t: -t[0],
        )
        possible = tuple(
            Candidate(str(c.get("display_name", "")), None, normalise_doi(c.get("external_id")), s)
            for s, c in cands
            if THRESHOLDS.possible <= s < THRESHOLDS.accept
        )
        if not cands or cands[0][0] < THRESHOLDS.accept:
            return Answer(
                self.name,
                "title",
                text,
                "none",
                possible=possible,
                response_refs=(aref,),
                retrieved_at=now,
            )
        wid = str(cands[0][1].get("id", "")).rsplit("/", 1)[-1]
        data2, cause2, wref, status2 = self._json(
            f"{self.base}/works/{wid}?select={OPENALEX_SELECT}"
        )
        if cause2 is not None:
            return self._failed("title", text, cause2, wref)
        if status2 == 404 or not isinstance(data2, dict) or "id" not in data2:
            return self._failed(
                "title", text, f"{self.name}: candidate {wid} could not be fetched", wref
            )
        rec = parse_openalex_work(data2, response_ref=wref, retrieved_at=now, via="title")
        best, _p = self._pick(ref, [(self._score(ref.title or "", rec.title), rec)])
        if best is None:
            return Answer(
                self.name,
                "title",
                text,
                "none",
                possible=possible,
                response_refs=(aref, wref),
                retrieved_at=now,
            )
        return Answer(
            self.name, "title", text, "yes", (best,), response_refs=(aref, wref), retrieved_at=now
        )
