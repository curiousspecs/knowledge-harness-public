# Citation check (CL stage 2): interface and recording format

Written for increment 1. It fixes the names the tests use; the behaviour is in `21-architecture.md` 3.7, `22-data-model.md` 6 and `re/claim-integrity/FINDINGS.md` 4.

## Entry point

```python
from knowledgeharness.citations import run_check

run = run_check(
    source,  # a ReferenceSource (the port); the check reads references only through it
    transport=transport,  # a Transport; tests pass ReplayTransport(recordings_dir)
    holdings=holdings,  # HoldingsIndex or None
    clock=clock,  # injected clock
    sleep=sleep,  # injected; tests pass a function that records the wait and returns
)
run.records()  # one citation_check record (a dict) per reference, in list_items() order
run.header()  # text printed before the results: thresholds and where they were fixed
```

`records()` returns the `citation_check` shape of `22-data-model.md` 6. The fields a scorer reads:

| Field | Content |
| :-- | :-- |
| `citation_key` | the key in the bibliography |
| `existence` | `CONFIRMED`, `CONFIRMED WITH DIFFERENCES`, `SINGLE INDEX ONLY`, `HELD ONLY`, `NOT FOUND`, `UNCHECKED` |
| `reasons` | list of `{code, severity, index, detail, text}`; `severity` is `flag` or `info` |
| `flagged` | true when the owner must look: existence is `NOT FOUND`, `UNCHECKED` or `SINGLE INDEX ONLY`, or any reason has severity `flag`, or the retraction is flagged |
| `holdings` | `{searched, index_date, hit}`; `hit` is `null` or `{key, title, year, extra}` |
| `lookups` | per request: `{index, kind, query, response_ref, retrieved_at, answered, cause}`; `kind` is `doi`, `title`, `probe-doi`, `probe-title`; `answered` is `yes`, `none`, `failed` |
| `index_metadata` | per index that returned the matched record: the values as the index returned them, with `index`, `retrieved_at`, `response_ref` |
| `retraction` | `{checked, sources, data_date, flagged, cause}`; `checked` is `yes`, `no`, `not-checkable` |
| `scope` | `{searched, probes}`: which scopes were searched and whether each index returned the known item the run probed it with |
| `thresholds` | the title-similarity values used |

## Reason codes

`NOT FOUND`, `TITLE DIFFERS`, `AUTHOR DIFFERS` (detail: `missing`, `extra`, `reordered`, `cited`, `found`), `YEAR DIFFERS` (detail: `cited`, `found`, `index`), `YEAR VARIANT` (info), `VENUE DIFFERS`, `DOI POINTS ELSEWHERE`, `DOI NOT FOUND`, `INDEXES DISAGREE` (detail: both values), `RETRACTION NOTICE`, `POSSIBLE MATCH` (info; the candidate is shown, never accepted).

A `TITLE DIFFERS` whose only difference is an omitted or added subtitle is `info`.

## Verdicts

As `21-architecture.md` 3.7, plus `HELD ONLY`: both indexes answered "none" and the holdings table holds the item. It is not an error and it is not a confirmation by an index; the holdings hit is in `holdings.hit`. The holdings table is searched before any `NOT FOUND`.

Any index that fails to answer makes the verdict `UNCHECKED` with the cause in `lookups`; the answers that did arrive are kept in `reasons` and `index_metadata`. The first time an index answers "none" in a run, the run asks it for a known item (a probe: a DOI lookup and a title search). An index that does not return it cannot report "none"; its "none" answers become `UNCHECKED` with that cause. A run in which every citation is found makes no probe request.

## Requests

One request at a time per index; spacing and back-off are in `Politeness`. No request carries a contact address, a `mailto`, a name or a key.

| Index | Request |
| :-- | :-- |
| Crossref, DOI | `GET /works?filter=doi:<doi>&rows=1&select=<fields>`; zero items means none |
| Crossref, title | `GET /works?query.bibliographic=<title> <first surname>&rows=5&select=<fields>` |
| OpenAlex, DOI | `GET /works/https://doi.org/<doi>?select=<fields>`; HTTP 404 means none |
| OpenAlex, title | `GET /autocomplete/works?q=<title>`, then `GET /works/<id>?select=<fields>` for the best candidate when it is at or above the accept threshold |

Observed 2026-11-21: OpenAlex answers its list and search endpoints with HTTP 429 (`daily_budget`) once the free budget shared by the network address is spent; its single-record and autocomplete endpoints reported a cost of 0. The design therefore does not use the list endpoint.

## Thresholds

Title similarity is the `difflib` ratio of the two normalised titles (accents folded, case folded, markup and punctuation removed, white space collapsed). Accept at or above the accept threshold; between possible and accept is `POSSIBLE MATCH`; below possible is no match. The values are set in `knowledgeharness.citations.compare.THRESHOLDS` with the fixture they were fixed on and are printed in `run.header()`.

## Recordings

A recording is a file `<root>/<host>/<sha256 of the URL>.json`:

```json
{"url": "...", "status": 200, "content_type": "application/json", "recorded_at": "...", "body": "<response text>"}
```

`ReplayTransport(root)` answers from these files and never opens a socket; a URL with no recording raises `TransportError("no recording for <url>")`. `RecordingTransport(inner, root, clock)` writes a file for each authoritative answer (HTTP 200 with a body, and HTTP 404); it does not store 429, 5xx or empty bodies. The recordings of increment 1 are in `fixtures/index-01/input/recordings/`.
