# Memory wiki: page format, port, checks, records (increment M)

Serves KH-57 and KH-58. Design: `21-architecture.md` section 3.15. Everything below is the harness's own design; the LLM Wiki pattern (`research/2026-11-15-llm-wiki.md`) gave the shape of the vault and of ingest, query and lint, and nothing else.

## 1 The vault

The harness's own vault (D31). Raw sources are placed in it by the user; the harness never writes under `raw/` (the Write Gate refuses it, rule `raw-source-immutable`).

```
SCHEMA.md        conventions, written once
index.md         every page, one line each, rewritten on every ingest
log.md           append-only: one `## [date] operation | subject` entry per ingest, query, lint
raw/<id>.md      raw sources, immutable; `===== PAGE N =====` starts page N
wiki/<slug>.md   pages
attachments/     files embedded in pages (Obsidian adapter)
```

A raw source may start with front matter (`title`, `author`, `date`, `superseded_by`). A source with no page marks is one page.

## 2 A page

```
---
title: Calder Mill
type: topic
sources:
  - pell-1867@e85a7f0e38ec
updated: 2026-11-10
---
# Calder Mill

- The Calder Mill closed its doors in 1848. ^[pell-1867 p.2 | paraphrase]

See also: [[Sewer Works]]
```

- Front matter is `key: value` and `key:` followed by `  - item` lines. `sources` entries are `id@hash`: the first 12 hex digits of the SHA-256 of the raw file at the time the page was written.
- A statement is one list item. Its anchor is `^[<source id> p.<N> | <tag>]`, or `^[<source id> | <tag>]` for a source with no page marks. A line that is not blank, a heading, a statement, a `See also:` line or an embed is `UNSTRUCTURED LINE`.
- Tags: `quote` (each quotation of three words or more in the statement must be on the cited page, word for word, apart from case, punctuation and line breaks), `paraphrase`, `inferred` (the page's own inference; nothing to check it against).
- The statement's evidence status is never written into the page. It is computed by the checks each time (section 5), because a page can only say what was true when it was written.

## 3 The Memory Store port

`knowledgeharness.memory.port.MemoryStore`: `read_page(path)`, `write_page(path, text)`, `list_pages()`, `search(query, limit)`, `render_link(path, label, from_path, title)`, `links_in(from_path, text)` (each link: target as written, the vault path it resolves to or none, whether it is an embed) and `resolve_link(target, from_path)`. `list_pages` lists `wiki/**/*.md`. Paths are vault-relative and use `/`. Reads and listing never write. `write_page` goes only through the Write Gate's `memory.write_page` (path inside the harness's vault; refused and recorded otherwise). `memory.port.contract_problems` is the contract every adapter passes.

| Adapter | Links | Notes |
| :-- | :-- | :-- |
| `folder` | `[label](relative/path.md)`; `![alt](path)` embeds | a plain Markdown folder |
| `obsidian` | `[[Title]]`, `[[Title|label]]`, `[[folder/name#heading]]`, `![[file]]` | resolves a wikilink by file name or front-matter title, ignoring case and treating spaces and hyphens alike; embeds resolve in the attachments folder; `.obsidian/` is not a page |

Search is full text over page bodies: lower-cased word tokens, BM25 (k1 1.2, b 0.75), ties broken by path, and a snippet of the best line.

## 4 Operations

**Ingest** (one raw source). The source is read, hashed, split into pages. Per source page, one model call through the gateway as the task `wiki.extract`: the page text in, JSON out, `{"statements": [{"text", "tag", "topic", "see_also": []}]}`. Code then checks every returned statement before it can reach a page: a `quote` whose quotation is not on that source page word for word, and a `paraphrase` with a finding from section 5, is rejected and the rejection is recorded; the rest become atoms. Pages are rendered from atoms, `index.md` is rewritten, `log.md` appended, the schema file written if absent. A call that returns nothing usable, or no route, ends that source page `not ingested` with the cause.

**Query**. Search the pages; take the statements of the best pages; one model call, the task `wiki.answer`, over the numbered statements, JSON out `{"answer", "uses": [numbers]}`. The code rejects an answer whose `uses` names a statement that was not offered. The reply is the answer, the pages and sources it rests on (from the anchors, never from the model), and, when any used statement is not VERIFIED, the line `Rests on statements not verified against their source: ...` naming them. With no model route the reply is the matching statements and says no answer was drafted.

**Lint** runs the checks of section 5 over the vault and prints findings with counts. A check that cannot run is `not checked` with the cause, never zero findings.

**Rebuild** renders every page again from the atom records and the raw sources and compares the set of pages with the vault's. The same atoms give the same pages byte for byte.

## 5 Checks

Each check is its own function in `memory/checks.py`; the first group are CL's checks (stage 2 and 3 and the deterministic part of stage 4) applied to page statements.

| Code | Meaning |
| :-- | :-- |
| `UNANCHORED STATEMENT` | no anchor |
| `SOURCE NOT FOUND` | the anchor's source is not under `raw/` |
| `PAGE OUT OF RANGE` | the source has no page N |
| `QUOTE NOT ON PAGE` / `QUOTE ELSEWHERE` | a quotation is not on the cited page / is on another page of the source |
| `NUMBER NOT IN PASSAGE`, `NAME NOT IN PASSAGE`, `STRENGTH RAISED`, `SCOPE WIDENED` | CL's pre-checks (`claims.prechecks`) on a paraphrase against the cited page |
| `NO QUOTATION IN QUOTE STATEMENT` | a `quote` statement that quotes nothing |
| `LOW SUPPORT` | fewer than half of the statement's content stems are on the cited page |
| `HEDGE DROPPED` | the page sentence that best matches the statement holds a hedge word and the statement holds none |
| `ORPHAN PAGE` | no other page links to it (index and log do not count) |
| `NEAR-DUPLICATE PAGE` | the content stems of two pages overlap by 0.7 (Jaccard) or more |
| `DEAD LINK` | a link or embed that resolves to nothing |
| `CONTRADICTION` | two statements share at least three content stems and at least 0.6 of the shorter one's, and either carry different numbers or differ by a negation. Both are reported with their sources; neither is resolved |
| `SOURCE CHANGED` | the raw file's hash is not the one the page recorded |
| `SOURCE SUPERSEDED` | the source's `superseded_by` names another source |
| `PAGE OLD` | `updated` is more than 365 days before the run's date |
| `NOT IN INDEX`, `INDEX ENTRY WITHOUT PAGE` | `index.md` out of step |
| `LOG MALFORMED` | a `log.md` heading that is not `## [date] operation | subject`, or dates that go back |
| `UNSTRUCTURED LINE` | see section 2 |

A statement is VERIFIED when it is a `quote`, its source and page exist and every quotation is on the cited page. A paraphrase stays RELAYED whatever the pre-checks say: the support judge is increment 8, in shadow. An `inferred` statement is RELAYED.

## 6 Records

Component `MW`. Stores in the data root: `wiki/atoms.jsonl` (kind `wiki_atom`, `wiki_atom_rejected`, `wiki_page`) and `wiki/ops.jsonl` (kind `wiki_op`: ingest, query, lint, rebuild). Shapes in `22-data-model.md` section 15. A page's latest `wiki_page` record names the atoms it was rendered from, its `see_also` titles (all of those asked for; a title is linked only once a page with that title exists, and a page is written again when one appears) and its `updated` date; rebuild reads these. A page file the records do not know is not overwritten (reason `PAGE NOT MANAGED`).

## 7 Not in this increment

Judging whether a paraphrase is supported (increment 8); filing query answers back as pages; embeddings or reranking; contradiction resolution; the owner's live vault (increment 9); OneNote, Evernote and database adapters (KH-59).
