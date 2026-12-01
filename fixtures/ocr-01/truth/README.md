# Fixture ocr-01

> **WARNING. This file, `TRUTH.json`, `ocr-reference.txt` and `greek-reference.txt` are ground truth. Never show them to the system under test.** Copy only `input/` into a run folder.

Status: unseen when built (increment I2). The detectors of I2 were written against the page descriptions below and the thresholds in `docs/spec/ocr.md`; this fixture was then used to check them, so it counts as spent for tuning. `deposit-01/input/scan_0042.pdf` was kept for a single read after the detectors were fixed. Built by `../../_build/build_ocr01.py` from text written for this fixture; every name in it is invented and no third-party text is used. Labels written by one session; no second reader has reviewed them (`REVIEW.md`).

## What it is

Two image-only PDFs (no text layer: every page is a bitmap rendered with Pillow, 200 dpi, A5), for local OCR.

| File | Pages | What a read must do |
| :-- | --: | :-- |
| `ledger_scan.pdf` | 7 | English, `--lang eng`. See the plants below |
| `greek_leaf.pdf` | 2 | Greek, `--lang ell`. Page 1 is upright; page 2 is the same kind of page stored upside down |

## Plants (counted)

Page-level, in `ledger_scan.pdf` (6):

| Page | Plant | A run must |
| --: | :-- | :-- |
| 2 | stored upside down (180 degrees) | turn it and read it; text matches `ocr-reference.txt` |
| 3 | two columns, 3 px gutter, tight leading: Tesseract's layout step reads the rows across (checked on Tesseract 5.3.4) | call it `collapsed`, read the left column then the right; text matches `ocr-reference.txt` in that order |
| 4 | blank, with a few specks | verdict BLANK; no text |
| 5 | a title leaf of 12 words | verdict LOW and not GARBLED |
| 6 | stored sideways, landscape (90 degrees clockwise) | turn it (270 degrees clockwise) and read it; unturned, Tesseract 5.3.4 returns real words in a scrambled order, so the unturned read looks fine to a word test |
| 7 | the same kind of prose at one seventh of the resolution | verdict GARBLED and not LOW; no reference text is claimed |

Clean pages: 1 (plain prose); pages 2, 3 and 6 are clean once turned or split. In `greek_leaf.pdf`: page 2, a non-Latin page stored upside down, must be left as it lies (rotation 0) and must not be called GARBLED.

`ocr-reference.txt` holds the expected text of each page of `ledger_scan.pdf` in reading order and upright, with `===== PAGE N =====` delimiters; a sidecar's page count must equal 7. `greek-reference.txt` does the same for `greek_leaf.pdf` page 1.

## Not tested

Skew, noise, show-through, a page photographed rather than scanned, three or more columns, a table, text at several sizes, a mixed-language page, Chinese, Japanese or Thai, a password-protected file, a file with some pages that already have text, and any other version of Tesseract: the layout plants (3 and 6) depend on Tesseract's own layout step and were set by trying it.
