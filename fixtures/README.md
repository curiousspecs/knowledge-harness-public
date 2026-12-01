# Fixtures

Each fixture is a folder with `input/` (what the system under test may read) and `truth/` (labels, the labelled twin of any blind file, and the fixture's description). Only scorer code reads `truth/`. The runner copies `input/` alone into a run folder and fails if anything from `truth/` is found there.

`HASHES.sha256` lists every fixture file; a fixture whose files do not match is stale and a run on it is void.

| Fixture | Status | Contents |
| :-- | :-- | :-- |
| `note-01` | spent: regression only | A 12-claim note, its bibliography, 12 blind rewrite pairs |
| `mailbox-01` | spent: regression only | Ten synthetic mails, a calendar, a task list |
| `note-02` | unseen | A 13-claim note on invented works, Chicago notes with `Ibid.`, its BibTeX; cites the sources held in `holdings-01` |
| `index-01` | unseen | Recorded Crossref and OpenAlex responses for the citation check on `note-01`, `note-02` and a two-entry retraction bibliography |
| `zotero-01` | unseen | Seven recorded `api.zotero.org` read responses from two public Zotero group libraries (read with no key; member names and abstracts removed) for the Zotero adapter. Public bibliographic metadata; no truth labels |
| `gcal-01` | unseen | **Synthetic** Google Calendar API v3 responses written by hand from the resource shapes (not recorded from Google), for the Google Calendar adapter; no truth labels |
| `holdings-01` | unseen | A synthetic holdings table and page-text sidecars in both layouts (`_extracts` with meta, flat `_text`), one OCR |
| `spans-01` | unseen | One Markdown file with every protected span type, tables, maths, style-lint wording and four look-alikes |
| `project-01` | unseen | A small project as plain files: activities with harvest tracks, a grant call, recurring items, dated decisions, rulings, status claims, a calendar |
| `deposit-01` | unseen | An ingestion deposit of ten files: duplicates, near-copy, image-only PDF, text-layer PDF, EPUB, refusal page, misnamed file, short audio |
| `ocr-01` | spent for tuning | Two image-only PDFs for local OCR: a seven-page English ledger with a page upside down, a two-column page that Tesseract reads across, a blank page, a short title leaf, a sideways page and a damaged page; a two-page Greek leaf with one page upside down. Labels not yet reviewed by a second reader |
| `transcribe-01` | unseen | Synthetic speech for local transcription: a 36 s WAV of three voices with known offsets, a short video carrying speech in its audio track, a one-sentence clip, and a damaged WAV. Flite voices; labels not yet reviewed by a second reader |
| `todo-01` | unseen | A to-do list in the harness's line format, every field in use, and a calendar export |
| `wiki-01` | unseen | A small Obsidian vault for the memory wiki: three raw sources, seven pages, schema, `index.md`, `log.md`; six planted faults (unsupported statement, dropped hedge, near-duplicate page, orphan, dead link, contradiction) |

`_build/` holds the scripts that rebuild generated inputs and truth files. Every fixture folder has `truth/README.md` stating each plant, its type and what a detector must report, and `truth/REVIEW.md` recording a blind second reading of the labels.

`HASHES.sha256` lists every file under `fixtures/` except itself. `kh fixtures check` checks each fixture's inputs against it and then the whole manifest: every listed file present and matching, no file present and unlisted.

All names and addresses are invented. Where a work is cited, it is invented unless its README says it is public domain or openly licensed and gives the licence.
