# Review of ocr-01 labels

Second reader: a separate model session (Sonnet) that was given only the nine pages of the two input PDFs as images, at 100 dpi, as stored (not turned), and the label vocabulary (orientation, layout, legibility, script, word count, first line, verdict OK, LOW, GARBLED or BLANK). It was told not to open `truth/` or anything else, did not run OCR, and wrote its labels before the comparison below was made. It is a model reading images, not a person; the labels have not been read by a person.

## Agreement with `TRUTH.json` and the reference texts

| Page | Stored orientation | Layout | Script | Verdict | First line |
| :-- | :-- | :-- | :-- | :-- | :-- |
| ledger 1 | agrees (upright) | agrees (one column) | agrees | agrees (OK) | identical |
| ledger 2 | agrees (rotated 180) | agrees | agrees | agrees (OK) | identical |
| ledger 3 | agrees (upright) | agrees (two columns) | agrees | agrees (OK) | identical |
| ledger 4 | agrees (no text; not decidable) | agrees (blank) | agrees (none) | agrees (BLANK) | agrees (none) |
| ledger 5 | agrees (upright) | agrees (short title leaf, fewer than 15 words) | agrees | agrees (LOW) | same words, line break one word earlier |
| ledger 6 | agrees (rotated 90 clockwise) | agrees | agrees | agrees (OK) | identical |
| ledger 7 | agrees (upright) | agrees (damaged) | agrees | agrees (GARBLED; the reader marked itself unsure) | a guess that matches the text |
| greek 1 | agrees (upright) | agrees | agrees (Greek) | agrees (OK) | identical |
| greek 2 | agrees (rotated 180) | agrees | agrees (Greek) | agrees (not GARBLED; the reader said OK) | matches the text in the build script |

Orientation, layout, script and verdict: 9 of 9 pages agree (95% CI 0.66 to 1.00). The reader marked two pages unsure (ledger 7, greek 2); both agree with the label.

## Disagreements

Word-count estimates differ from the reference texts and decide no label: ledger 1 (reader 95, reference 102), ledger 3 (120, 174), ledger 5 (13, 14), ledger 6 (100, 71), greek 1 (50, 56). Only ledger 5's "fewer than 15 words" is a label, and it agrees.

No label was changed by this review. The labels for page 7 (damaged) and greek page 2 rest on one reader's view of a page it could not fully read.
