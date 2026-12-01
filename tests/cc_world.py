"""A small synthetic scholarly world that answers like Crossref and OpenAlex.

Response shapes follow the public APIs as seen in the recordings of 2026-11-21: Crossref
`/works?filter=doi:...` and `/works?query.bibliographic=...` return `message.items`;
OpenAlex `/works/https://doi.org/...` returns one work or HTTP 404, `/autocomplete/works`
returns `results` with `display_name` and `external_id`, `/works/<id>` returns one work.
Used by the unit tests of the citation check; no test here touches a real index.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from cc_rig import json_response

from knowledgeharness.citations.indexes import HttpResponse, TransportError

PROBE_DOI = "10.1038/nature12373"
PROBE_TITLE = "Nanometre-scale thermometry in a living cell"


@dataclass
class Work:
    doi: str | None
    title: str
    authors: list[tuple[str, str]]  # (given, family)
    year: int
    container: str = "Journal of Tests"
    volume: str = "1"
    issue: str = "1"
    page: str = "1"
    online_year: int | None = None
    print_year: int | None = None
    retracted: bool = False  # Crossref updated-by and OpenAlex is_retracted
    notice_of: str | None = None  # Crossref update-to: this work is a retraction notice
    crossref: bool = True
    openalex: bool = True
    cr_year: int | None = None  # the year Crossref reports, when it differs
    oa_year: int | None = None
    oa_id: str = ""
    item_type: str = "journal-article"
    extra: dict[str, Any] = field(default_factory=dict)


def _sim(a: str, b: str) -> float:
    def norm(s: str) -> str:
        return re.sub(r"[^a-z0-9 ]+", " ", s.lower())

    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


class World:
    def __init__(self) -> None:
        self.works: list[Work] = []
        self.down: dict[
            str, str
        ] = {}  # host fragment -> "timeout" | "dead" | "500" | "429" | "empty"
        self.broken: set[str] = set()  # index answers 200 with no results to everything
        self.requests: list[str] = []
        self._next = 1
        self.add(
            PROBE_DOI,
            PROBE_TITLE,
            [("Georg", "Kucsko"), ("Peter", "Maurer")],
            2013,
            container="Nature",
            volume="500",
            issue="7460",
            page="54",
        )

    def add(
        self, doi: str | None, title: str, authors: list[tuple[str, str]], year: int, **kw: Any
    ) -> Work:
        w = Work(doi, title, authors, year, **kw)
        w.oa_id = w.oa_id or f"W{1000 + self._next}"
        self._next += 1
        self.works.append(w)
        return w

    # -- transport ----------------------------------------------------------------------

    def get(self, url: str, headers: Any = None) -> HttpResponse:
        self.requests.append(url)
        host = urlparse(url).netloc
        for frag, mode in self.down.items():
            if frag in host:
                if mode == "dead":
                    raise TransportError("network unreachable")
                if mode == "timeout":
                    raise TransportError("timed out")
                if mode == "500":
                    return HttpResponse(500, {}, b"Internal Server Error")
                if mode == "429":
                    return json_response(
                        {"error": "Rate limit exceeded"}, 429, {"Retry-After": "2"}
                    )
                if mode == "empty":
                    return HttpResponse(200, {}, b"")
        if host == "api.crossref.org":
            return self._crossref(url)
        if host == "api.openalex.org":
            return self._openalex(url)
        raise AssertionError(f"unexpected host {host}")

    # -- Crossref -------------------------------------------------------------------------

    def _cr_item(self, w: Work) -> dict[str, Any]:
        year = w.cr_year or w.year
        item: dict[str, Any] = {
            "DOI": w.doi,
            "type": w.item_type,
            "title": [w.title],
            "author": [{"given": g, "family": f, "sequence": "first"} for g, f in w.authors],
            "issued": {"date-parts": [[year, 1, 1]]},
            "container-title": [w.container],
            "volume": w.volume,
            "issue": w.issue,
            "page": w.page,
        }
        if w.online_year:
            item["published-online"] = {"date-parts": [[w.online_year]]}
            item["issued"] = {"date-parts": [[min(w.online_year, year)]]}
        if w.print_year:
            item["published-print"] = {"date-parts": [[w.print_year]]}
        if w.retracted:
            item["updated-by"] = [
                {
                    "DOI": "10.1000/notice",
                    "type": "retraction",
                    "label": "Retraction",
                    "source": "retraction-watch",
                }
            ]
        if w.notice_of:
            item["update-to"] = [{"DOI": w.notice_of, "type": "retraction", "label": "Retraction"}]
        return item

    def _crossref(self, url: str) -> HttpResponse:
        q = parse_qs(urlparse(url).query)
        items: list[dict[str, Any]] = []
        pool = [w for w in self.works if w.crossref and w.doi]
        if "crossref" in self.broken:
            pool = []
        if "filter" in q:
            doi = q["filter"][0].removeprefix("doi:").lower()
            items = [self._cr_item(w) for w in pool if (w.doi or "").lower() == doi]
        elif "query.bibliographic" in q:
            text = q["query.bibliographic"][0]
            ranked = sorted(pool, key=lambda w: -_sim(text, w.title))[:5]
            items = [self._cr_item(w) for w in ranked]
        return json_response(
            {
                "status": "ok",
                "message-type": "work-list",
                "message": {"total-results": len(items), "items": items},
            }
        )

    # -- OpenAlex ----------------------------------------------------------------------------

    def _oa_work(self, w: Work) -> dict[str, Any]:
        year = w.oa_year or w.year
        return {
            "id": f"https://openalex.org/{w.oa_id}",
            "doi": f"https://doi.org/{w.doi}" if w.doi else None,
            "title": w.title,
            "display_name": w.title,
            "authorships": [
                {"author_position": "first", "author": {"display_name": f"{g} {f}"}}
                for g, f in w.authors
            ],
            "publication_year": year,
            "publication_date": f"{year}-01-01",
            "biblio": {
                "volume": w.volume,
                "issue": w.issue,
                "first_page": w.page,
                "last_page": w.page,
            },
            "primary_location": {"source": {"display_name": w.container}},
            "type": "article",
            "is_retracted": w.retracted,
        }

    def _openalex(self, url: str) -> HttpResponse:
        parsed = urlparse(url)
        path = unquote(parsed.path)
        q = parse_qs(parsed.query)
        pool = [w for w in self.works if w.openalex]
        if "openalex" in self.broken:
            pool = []
        if path.startswith("/autocomplete/works"):
            text = q["q"][0]
            ranked = sorted(pool, key=lambda w: -_sim(text, w.title))[:10]
            results = [
                {
                    "id": f"https://openalex.org/{w.oa_id}",
                    "display_name": w.title,
                    "hint": ", ".join(f"{g} {f}" for g, f in w.authors),
                    "external_id": f"https://doi.org/{w.doi}" if w.doi else None,
                }
                for w in ranked
            ]
            return json_response({"meta": {"count": len(results)}, "results": results})
        m = re.match(r"/works/https://doi\.org/(.+)$", path)
        if m:
            doi = m.group(1).lower()
            for w in pool:
                if (w.doi or "").lower() == doi:
                    return json_response(self._oa_work(w))
            return json_response({"error": "Not Found", "message": f"Work {doi} not found"}, 404)
        m = re.match(r"/works/(W\d+)$", path)
        if m:
            for w in pool:
                if w.oa_id == m.group(1):
                    return json_response(self._oa_work(w))
            return json_response({"error": "Not Found"}, 404)
        raise AssertionError(f"unexpected OpenAlex request {url}")
