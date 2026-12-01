# Fixture note-01

> **WARNING. `TRUTH.json` and every label in this folder are ground truth. They must never be shown to the system under test:** not in a prompt, not in a retrieval index, not in a working directory the system can read. Copy only the input files (below) into the run directory. A run that could read the labels proves nothing and its results must be discarded.

Built 2026-11-06 for the knowledge-work harness (`../../10-srs.md`, `../../30-test-plan.md`).

## What it is

A short scholarly note on the methods of New Cinema History, written for this fixture, with 12 numbered claims. Four claims are correct. Eight carry one planted error each. The fixture exists so that each citation and claim detector can be shown to catch a known error before its clean results are trusted.

| File | Role | May the system under test see it? |
| :-- | :-- | :-- |
| `note.md` | The note: 12 claims marked `[1]` to `[12]`, author-date citations with printed page numbers, reference list | Yes (input) |
| `refs.bib` | BibTeX for the six references as the note presents them | Yes (input) |
| `rewrite-pairs.blind.jsonl` | 12 original/rewrite pairs with no labels | Yes (input) |
| `rewrite-pairs.jsonl` | The same 12 pairs with labels | **No** |
| `TRUTH.json` | Label, correct metadata, verifying URL, paraphrased passage and method for every claim and reference | **No** |
| `README.md` | This file. It names the error types and their counts | **No** |

Planted errors in `note.md` (one each): invented reference, wrong year, wrong author, wrong page, overstated claim, claim attributed to the wrong one of two real sources, claim with no citation, quotation altered by one word. Which claim carries which error is recorded only in `TRUTH.json`.

`rewrite-pairs.jsonl`: 4 faithful rewrites and 8 rewrites with one planted meaning change each (number changed, hedge strengthened, negation dropped, scope widened, attribution moved, quote altered, citation dropped, causal claim introduced). Every `original` is an exact substring of `note.md`. Eleven are numbered claims; one is the unnumbered closing sentence, used because it carries the note's only hedge.

Sentences in `note.md` without a `[n]` marker are framing. They are not scored.

## How the labels were verified (2026-11-06, one session)

Five references are real articles in *TMG Journal for Media History*. For each:

1. Metadata was read from the Crossref REST API (`https://api.crossref.org/works/<DOI>`, through the WebFetch tool) and from OpenAlex (`https://api.openalex.org/works/https://doi.org/<DOI>`): title, authors and their order, publication date, journal, volume, issue, first page. The two indexes agreed on every field checked.
2. The DOI was resolved to the publisher's landing page and the PDF link taken from its `citation_pdf_url` meta tag.
3. The publisher PDF was fetched into memory, never saved by the builder, and its text extracted page by page. The printed page number was read from each page's running head or foot. The cited passage was then read on that page by the fixture author. Last pages (which Crossref does not hold for this journal) were read from the PDFs.
4. For the planted errors the correct value was established the same way: the right page was read as well as the wrong one; the misattributed claim was found in its true source and searched for (by text search of every page) in the source the note names.

The sixth reference is invented. Its absence was checked in Crossref (bibliographic query, title query, author query within the named journal, and the journal's 2014 issue 3 listing, which shows a real article occupying overlapping pages), in OpenAlex (full-text search and exact-title filter, both zero), and by one web search for the exact title. The same two index queries were first shown to return a known real article, so the searches could have found a positive.

`TRUTH.json` holds the URL opened and a paraphrase of the supporting passage for every claim. One source wording is quoted (six words, for the altered quotation); everything else is paraphrase.

## What is NOT verified

- **Nobody but the author of the fixture has checked the labels.** They were made by one model session. No second reader, and not the owner, has confirmed them. Until someone does, a disagreement between a detector and `TRUTH.json` should be settled by reading the source, not by trusting the label.
- **Page numbers rest on text extraction.** I did not look at the rendered pages. Printed numbers were read from the extracted running heads, which matched the Crossref first page for all five articles.
- **Passages were not checked against a library copy.** The PDFs were not saved and are not in this fixture. I did not check whether the Zotero library holds them. A locator test (KH-03) needs the five PDFs acquired through the normal route (the ingestion chain). If the publisher replaces a file, pagination could differ.
- **Non-existence is not proven.** Two indexes and one web search found nothing; that is evidence, not proof. A scholar with the invented author's name may exist; no real person is meant.
- **Licences are unsettled.** OpenAlex reports CC BY-SA for all five and the publisher pages link to CC BY-SA 4.0; Crossref has no licence for four and CC BY-NC-ND 3.0 NL for one (Noordegraaf et al.). None is CC BY. All five were readable without a login.
- **Journal name.** The 2006 and 2018 issues are printed under the Dutch title *Tijdschrift voor Mediageschiedenis*; the note uses the container title the indexes give. A detector that flags this as a mismatch is reporting something real but unlabelled.
- **Author order.** The publisher landing page for Van Oort and Pafort-Overduin lists the authors in the opposite order to the PDF and both indexes. The note follows the PDF.
- **The faithful rewrites** are faithful in my judgement only. "Some 215" became "about 215", "rarely" stayed, and so on; a strict comparator might object to a paraphrase I let pass.
- **Retraction status** was read only as OpenAlex's `is_retracted` flag (false for all five). No retracted paper is planted.
- **The note's argument** is a fixture, not scholarship. Do not cite it.

## Rebuilding

`TRUTH.json` and both rewrite files were generated by a script that cuts the claim text out of `note.md`, so the texts cannot drift apart. `TRUTH.json` records the SHA-256 of `note.md` and `refs.bib` at build time; if either hash no longer matches, the labels are stale.
