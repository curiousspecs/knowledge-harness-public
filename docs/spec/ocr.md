# Local OCR (IN): image-only pages to the page-delimited sidecar

Written for increment I2. The behaviour is in `25-build-order.md` (increment I2), `10-srs.md` KH-62, `21-architecture.md` 3.16 and 3.7, and the ingestion chain's OCR step (ideas and behaviour only). This file fixes the names the tests use. It builds on `spec/ingestion.md`: the queue entry I1 writes is what OCR reads.

## One run over a queued file

```python
from knowledgeharness.ingest.ocr import OcrSettings, TesseractEngine, ocr_file

outcome = ocr_file(
    pdf, extracts_root, engine=TesseractEngine.find(), settings=OcrSettings(lang="eng")
)
outcome.complete  # every page has a part file and the sidecar is written
outcome.pages_done  # pages with a committed part (all of them when complete)
outcome.status  # "ocr_complete", "ocr_suspect" or "queued" (stopped by the budget)
```

`ocr_queue(data_root, extracts_root, ...)` takes the entries of `ocr_queue.json` whose status is `queued`, runs each, and writes the entry's new status, page count done and verdict counts back. `kh ingest ocr --sources <tree> [--extracts DIR] [--lang L] [--budget S] [--dpi N]` does the same from the command line. The working folder is `DIR`, default `<data root>/extracts`, never the sources tree's `_extracts`: hand-back shelves the sidecar there, and a file already named in library form has the same stem as its shelved name, so a working folder in `_extracts` would be refused as overwriting.

## Never in place

The source file is opened for reading only. Output goes to `<extracts_root>/<stem>/`: `text.txt`, `text.meta.json`, and while a run is unfinished the folder `ocr_parts/`. Nothing is written beside the source. A page's part file is written to a temporary name and renamed into place; the sidecar is written the same way and only when every page has a part, so the sidecar's page count equals the file's page count or the sidecar does not exist.

## Per page

1. **Skip text.** A page whose own text layer holds more than 100 characters is copied to the sidecar as it is, and no recognition runs on it.
2. **Render.** pypdfium2 (PDFium) renders the page at 300 dpi, lowered so the longest edge is at most 4200 px, never below 60 dpi (`OcrSettings.dpi` replaces the 300).
3. **Read.** Tesseract, page segmentation 3, the language the run names (default `eng`), single-threaded so the same pixels give the same text.
4. **Orientation, Latin scripts only.** On every page that is not blank, Tesseract is asked which way up the page is; a hint is used only when it is confident (orientation confidence 1.5 or more) and names a turn of 90, 180 or 270 degrees. The page is read turned that way, and that read replaces the first when it is OK and keeps at least 90 % of the first read's good words (a page set sideways reads as real words in a scrambled order, so the first read can look fine). If the first read is not plausible text (verdict GARBLED, or LOW with a good-word ratio under 0.55) and no hint settled it, the page is also turned by 180, 90 and 270 degrees in that order and the read with the most good words is kept if it beats the first by a margin (at least 25 % and 5 words); the first turned read that comes out OK ends the search. For a non-Latin language the page is read as it lies: no hint, no turning.
5. **Verdict**, from the page text alone (below). Every page gets one.
6. **Collapse**, judged only on a read whose good-word ratio is 0.55 or more (a smeared page has no reading order to lose). A page whose picture has a clear vertical gutter (no ink in the gutter's columns on at least 90 % of the text lines, in the middle part of the text block, with at least 30 % of the ink on each side) and whose read has words on both sides of that gutter on at least 40 % of its lines (at least 3 lines, with a median of at least 3 words a side, so a table of one-word cells is not taken for prose) is `collapsed`: two columns were read across.
7. **Second segmentation pass, suspect pages only.** A page is suspect when it is collapsed or its verdict is GARBLED or LOW with a good-word ratio under 0.55. A collapsed page is cut at the gutter and each column is read with segmentation 4, left then right, a blank line between; that read is kept if the page is no longer collapsed and it has at least 90 % of the first read's good words. Any other suspect page is read with segmentation 4 and the read is kept only if it has strictly more good words. A page that is not suspect gets no second pass. The page's notes say what was tried and whether it was kept.

## The verdict

Tokens are the whitespace-separated pieces that contain a letter. A token is good when it looks like a word of the page's script, and, for a page read by the engine, when the engine read it with confidence 60 or more (an upside-down page reads as short, word-shaped junk that the engine is unsure of); a text-layer page has no confidences and is judged on the shape alone. Shape, for Latin script: letters (with an inner hyphen or apostrophe, a trailing full stop, comma or the like) with a vowel, no run of six consonants, no run of three equal letters, no capital after a lower-case letter (except after `Mc`), no digit mixed in (`1st`, `2nd`, `5mm` pass); a lone letter is good only if it is `a`, `A` or `I`. For another script: letters of one script only (a one-letter word such as Greek ο is good), no run of four equal letters.

| Verdict | Rule |
| :-- | :-- |
| ERROR | recognition raised on the page; the sidecar page reads `[OCR ERROR page N]` |
| BLANK | no token and no ink (under 0.05 % of pixels dark) |
| LOW | fewer than 15 tokens; or at least 15 and the good-word ratio under 0.55 in a language the garble test is not calibrated for |
| GARBLED | at least 15 tokens, good-word ratio under 0.55, Latin script, language `eng` only |
| OK | otherwise |

LOW and GARBLED are never merged. The file's status is `ocr_suspect` when any page is GARBLED or ERROR, or more than a quarter of the non-blank pages are LOW; otherwise `ocr_complete`.

## Resume and the time budget

The budget (`budget_seconds`, from an injected timer) is checked before each page: the run stops cleanly when it is spent, with every finished page committed in `ocr_parts/pNNNNNN.json`. A part carries the run key (source hash, language, dpi, engine version, settings version); a part with another key is not reused. A resumed run reads the parts it may reuse, reads the rest, and writes the same `text.txt` an uninterrupted run writes. `text.meta.json` carries no clock time, so it is the same too. Parts are removed once the sidecar is written.

## The sidecar and its meta

`text.txt`: `===== PAGE N =====` and the page text, one delimiter per page, numbered 1 to N. `text.meta.json`: `page_count`, `ocr: true`, `source`, `source_sha256`, `extractor`, `lang`, `dpi`, `file_status`, `verdicts` (counts), `page_notes` (per page: `page`, `source` of `ocr` or `text-layer`, `rotation`, `psm`, `verdict`, `tokens`, `good`, `ratio`, `collapsed`, `second_pass`), plus `printed_page_map` where one is known (not set by OCR). Claim checking reads `ocr` and reports a quote not found on an OCR page as such (21 3.7).

## Handing back to ingestion

`ingest.handback.hand_back(env, extracts_root)` takes up every OCR queue entry whose status is `ocr_complete` or `ocr_suspect` and that has no `handed_back_at`. For each:

1. The deposit's file must still have the bytes that were read, and its sidecar (`<extracts_root>/<file stem>/text.txt` and `text.meta.json`) must be an OCR sidecar made from those bytes with one delimiter per page; otherwise the file is `HELD-OCR` with the reason, and nothing is shelved.
2. A file for which OCR read no text on any page is `HELD-OCR`.
3. Front matter is read from the OCR'd first page and the identity gate runs as for a text-layer PDF (a name that makes no claim is UNVERIFIABLE; a disagreement is `HELD-IDENTITY`; no title is `HELD-NO-TITLE`). The library check runs on the exact bytes and on the front matter (`DUPLICATE-EXACT`, `DUPLICATE-HELD`).
4. The file is shelved by its normalised name, its sidecar (`text.txt`, `text.meta.json` as OCR wrote them, and a `<stem>.md` view without figures) is shelved under `_extracts/<shelved stem>/`, the catalogue record is created (its `extra` says the text was read by OCR), attached and filed, and a receipt is read back, all through the Write Gate as in I1.
5. A file that is `ocr_suspect` is shelved and catalogued, and carries `ocr_suspect: page verdicts ...` in its `unsure` list, so the report lists it under "Needs a look".
6. One `ingest_item` record is appended (`from_ocr: true`, `ocr_status`), and the queue entry gets `handed_back_at`, `handed_back` (the disposition) and `record_key`. The report drops the file's earlier `QUEUED-OCR` line. A file is handed back once.

`kh ingest ocr` runs the hand-back after the OCR finishes, through the gate and the reference-manager connection that `ingest/connect.py` builds from the installation profile (`spec/ingestion.md`, "From the command line"). With no write key the gates run, the writes are planned, each file is recorded `PLANNED-NOT-SENT`, its queue entry gets no `handed_back_at`, and the command says so; a later run with a write key takes the file up. With nothing to hand back no connection is built.

## Not in this increment

A searchable PDF layer, skew and noise repair, the ink-per-token starvation test, three or more columns, word-less scripts (Chinese, Japanese, Thai get BLANK or LOW only), any engine but Tesseract.
