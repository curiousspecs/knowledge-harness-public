# Ingestion (IN): deposit, dedup, identity, catalogue, shelving

Written for increment I1. The behaviour is in `21-architecture.md` 3.5 and 3.16, `10-srs.md` KH-47, KH-53, KH-62 and KH-65, `26-open-decisions.md` D34, and the ingestion chain's design. This file fixes the names the tests use.

## One pass over a deposit

```python
from knowledgeharness.ingest import IngestEnv, ingest_deposit, plan_deposit

result = ingest_deposit(deposit_folder, env)  # claim, then write what passed its gates
plan = plan_deposit(deposit_folder, data_root=...)  # classify only; writes nothing
```

`IngestEnv` holds the data root, the sources tree, the started Write Gate, the clock, the run id, the approval source the gate resolves, and the caller. It holds no other handle on the reference manager: every shelving, derived file and catalogue write is a gate operation (`files.shelve`, `ref.create_item`, `ref.attach_linked_file`, `ref.add_to_collection`), planned, tokened, made and read back. Nothing waits for approval (D34).

Order for each file: refusal by content; recordings (audio, and video by its signature or extension) and image-only PDFs leave for their queues, a recording whose exact bytes were ingested before or appear earlier in the deposit being `DUPLICATE-EXACT` and not queued; exact bytes, then author-gated text similarity with the keeper measure; the library (bytes ingested before, then the holdings index by DOI or by title and author); identity from the file's own front matter; the title; the shelf path; then shelve, extract, create, attach, collect, read back.

## Gates

| Gate | Rule |
| :-- | :-- |
| Refusal | A file is classed by what it holds, never by its name. Refused: an empty file, a file that is not a PDF, an EPUB or a recording, a PDF with no text and no images, and a short capture (under 1500 characters, at most 2 pages) that carries two or more gate markers (`enable javascript`, `verify you are human`, `access denied`, ...) |
| Dedup | Exact SHA-256 always wins. Otherwise word-token Jaccard over the set of lowercase tokens of three letters or more: 0.80 or above is a duplicate, 0.42 to 0.80 possible, below that new. Author-gated: the match counts unless both files name authors and none is shared (an author nobody could read does not contradict). An image-only PDF with no byte match is `possible`, never `new` |
| Keeper | Between two copies of one work: more pages, then a higher share of pages with a text layer, then materially more text per page (10 %), then fewer words found nowhere in the other copy, then the larger file. Between byte-identical copies: the name without a ` (n)` copy suffix. Nothing is deleted |
| Identity | Name in the library form (`Author - Year - Title [id].ext`) against the front matter: surnames, year, title (main title, similarity 0.75), DOI. VERIFIED: two or more fields compared and none disagrees. MISMATCH: any disagreement, each named; the file is held. UNVERIFIABLE: no claim in the name, no front matter, or fewer than two fields comparable; the item is still catalogued if it has a title |
| Front matter | PDF: the first page's opening lines, title then authors then the citation line then a DOI; a page that opens with prose has none. EPUB: the package metadata |
| Text layer | A page bears text at 20 characters or more. FULL from 95 % of pages, NEAR-FULL from 85 %, below that `partial, N%`. A PDF with images and no text on any page is image-only: queued for OCR (I2) |
| Name | `Author - Year - Title [DOI with / written _].ext`: one surname, two joined by `-`, more than two as `First et al`; the main title with characters illegal in a file name removed. A shelved path (or its sidecar path) of 255 characters or more is held, not truncated |

## From the command line

`kh ingest deposit <folder> --sources <tree>` ingests a deposit and `kh ingest ocr --sources <tree>` hands finished OCR files back. Both build the Write Gate and the reference-manager connection with `ingest.connect.open_ingest(profile, sources_tree=..., clock=..., run_id=...)`, from the profile's table:

```toml
[reference]
library = "groups/30"             # or "users/<id>"
read_key_env = "KH_ZOTERO_READ"   # names of environment variables; a key is never in the profile
write_key_env = "KH_ZOTERO_WRITE"
```

The gate allows the reference manager the scope `library.read`, and `library.write` as well when a write key is set; a key wider than that refuses the start (`StartRefused`), as does a changed operation manifest. The approval is the owner ruling D34, the cap is `numbers.max_writes_per_run`, and the caller is attended.

Writes are sent only when the environment variable named by `write_key_env` holds a key. With none (or with a profile that names none) the connection is made with the read key and `IngestEnv.send` is False: every gate runs, no write is made (no shelving, no manifest keeping, no catalogue record), and each file that passed its gates is recorded `PLANNED-NOT-SENT` with the writes it would have made in the `planned` list of its `ingest_item` record. The command prints the mode, and the report lists the file under Queued as "planned, not sent". Nothing is claimed by `shelved_before`, so a run with a key ingests the file. A profile with no `[reference] library` builds nothing: the command says "not checked" and exits 2.

## Shelving and the catalogue

Shelf: `<sources tree>/indexed/<topic>/<normalised name>`, the topic being the text after the colon in the manifest's `for` cell (no row: `unsorted`). Derived files: `<sources tree>/_extracts/<stem>/` (`text.txt`, `text.meta.json`, `<stem>.md`, `pNNNN-figMM.<ext>`). The deposit's manifest is kept once at `<sources tree>/_manifests/<date>-<sha8>/`.

A PDF with a stated venue is a `journalArticle`, an EPUB a `book`, any other PDF with a title a `report`. `extra` carries the identity verdict, the SHA-256 and the text-layer band. A collection is filed only when one exists whose name or path is the topic; none is created.

## Receipts

After the writes the item is read back through the gate's guarded read. Arms: `record` (exists, not in the trash, title and type as written, collection as asked), `attachment` (the linked file is the shelved path and resolves), `shelf` (SHA-256 equal to the deposit's), `residue` (the original stays in the deposit; the harness deletes nothing). A failing arm puts the item in the report's "Needs a look".

## The report

`kh ingest report [--write]`; the job `ingest.report` on the profile's `[ingest]` cadence (`report_every_days`, default 7; `report_at`, default `08:00`). Sections: Needs a look, Acquire by hand, Queued, Ingested, Duplicates and refusals. An ingested line carries the record key, the shelf, the gate results and the notes. A work to acquire by hand comes from the manifest origin cell of a refused file: `... for Surname, Given, "Title", Venue 3 (1): 12-30 (2014), saved ...`. `make_briefing(..., ingestion=report.briefing_lines())` carries the report in the briefing ahead of Not checked.

## Not in this increment

OCR (I2, `spec/ocr.md`), transcription (I3, `spec/transcription.md`), arrival stability (two looks 120 s apart), archives, link stubs, a sidecar for EPUBs, enrichment, the relevance gate, a live reference-manager connection (increments 9 and 10; until then the command line sends nothing without a write key).
