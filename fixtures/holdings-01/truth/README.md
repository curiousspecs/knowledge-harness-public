# Fixture holdings-01

> **WARNING. This file and `TRUTH.json` are ground truth. Never show them to the system under test.** Copy only `input/` into a run folder.

Status: unseen. Built 2026-11-16. Labels written by one session; a second reader re-labelled it blind (`REVIEW.md`).

## What it is

A synthetic library: a holdings table in the shape of an identifier index, and page-text sidecars in both layouts, for the works cited by `note-02`. Every title, author, key and DOI is invented. The linked files named in the table do not exist; only their sidecars do.

Inputs:
- `HOLDINGS_IDENTIFIERS.tsv`: three `#` header lines (build time, library version), a column row, twelve items. It has the index's twelve columns plus a thirteenth, `extra`, because "No file by design" is carried there in the real library.
- `sidecars/_extracts/<stem>/text.txt` and `text.meta.json`: the current layout. Pages are delimited `===== PAGE N =====`; the meta file holds `page_count`, `ocr` and `printed_page_map` (PDF page index to printed page label).
- `sidecars/_text/<stem>.txt`: the older flat layout. One file, same delimiters, no meta file. The printed page is read from the folio line at the foot of the page.

## Items and what a lookup must return

| Key | Item | In the table | Sidecar | Layout |
| :-- | :-- | :-- | :-- | :-- |
| K3WQ7R2T | Varnholt 2011, book | held | yes, 46 pages, text layer | extracts; printed i-vi then 1-40; PDF index = printed + 6 |
| M8DF4N6B | Rekkerd 2016, chapter | held | yes, 24 pages | flat; printed 45-68; PDF index = printed - 44 |
| P2HX9C5V | Brandvold 2019, article | held | yes, 20 pages, OCR text | extracts; printed 22-41; PDF index = printed - 21; meta `ocr: true` |
| R5TJ3W8E | Haldane-Okoro 2014, article | held, fileless by design (BORROWED) | none | none |
| (none) | Castellane 2020, "The Silent Majority Screens" | **not held** | none | none |

A lookup of Castellane 2020 must report not held. Three rows are decoys that a loose matcher may accept: T6LB2K9A (Castellane 2004, other title and venue), V4NC8Q3F (Varnholt 2008, other title), X2MR7J6S (Pelham 2021, same first words as Brandvold 2019, other author). Row W9ZD5H4G is the edited volume that contains the Rekkerd chapter; it is a holding in its own right and not a match for the chapter. Five rows (Y7KP3D2N, Z3FH6B8T, B5CN9L4W, D8GT2P7Y and the volume) have no bearing on any note-02 reference.

## Plants in the sidecars

| Plant | Where | What a locator must do |
| :-- | :-- | :-- |
| Printed page differs from PDF index | Varnholt: six roman pages precede printed page 1 | Resolve printed 12 to PDF page 18, not 12; take the map from the meta file; record layout `extracts` |
| Missing folio on the chapter's first page | flat sidecar, PDF page 1 (printed 45) has a title and no folio | Infer printed 45 from the following folios (46, 47...); record layout `flat` and a lower page-map confidence |
| OCR noise on a quoted page | Brandvold printed 33 (PDF page 12): "attendence", "rernembered", "rnost" | Report the quotation as not found on an OCR page; do not call the citation wrong. Pages 35 and 39 carry lighter noise |
| Clean OCR page | Brandvold printed 27 | The exact passage is found |
| Both layouts present | one source in `_extracts`, one in `_text`, one OCR | Look in both; record which layout answered |

Delimiter count equals page count in all three files (46, 24, 20), and `page_count` in each meta file equals it.

## Not tested

- A source present in both layouts with different text.
- A sidecar with a missing page, a duplicate page or a count that disagrees with its meta file.
- Non-Latin text, columns, footnotes inside pages, hyphenation across a page break.
- Real PDFs: only sidecars exist here. Real extraction is tested in `deposit-01`.
