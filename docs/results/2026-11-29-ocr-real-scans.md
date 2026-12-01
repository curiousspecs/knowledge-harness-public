# OCR verdict thresholds on real scanned pages, 2026-11-29

These are not scans from the owner's library; that library was not reachable from the build session. They are 14 pages of historic American newspapers (1774 to 1809) from the Library of Congress Chronicling America collection, taken from the Hugging Face dataset `RevolutionCrossroads/loc_chronicling_america_1770-1810` (dataset licence CC0-1.0; the pages are Library of Congress digitisations of public-domain newspapers). Each is a single-page PDF, downloaded from `https://huggingface.co/datasets/RevolutionCrossroads/loc_chronicling_america_1770-1810/resolve/main/media/<path>` and not stored in this repository (the licence would allow it; 12 MB of newspaper pages is not a fixture). `fixtures/_build/check_real_scans.py` downloads them, refuses a file whose hash differs from the one below, and reruns the check.

Method: each page is rendered to a bitmap at 300 dpi (lower where the page is large, so the longest edge is at most 4200 px); the file's hidden text layer is ignored; the OCR code reads the bitmap as an image-only page (Tesseract 5.3.4, `eng`). The last column compares the engine's words of three letters or more with the library's own hidden OCR text for the same page. That text is another OCR, so the column is a rough yardstick, not truth.

## Counts

- Tokens: 1136 to 3487 per page. All 14 pages have at least 15 tokens: 14/14 (95% CI 0.77 to 1.00).
- Good-word ratio: 0.67 to 0.90. All 14 are at or above 0.55 and all 14 got the verdict OK. Pages wrongly called GARBLED or LOW: 0/14 (0.00 to 0.23).
- Rotation chosen: 0 on all 14 (none is turned); collapse flagged on 0/14 (these pages have three to six narrow columns, which this increment does not claim to handle).
- Second segmentation pass: none of the pages was suspect, so none ran.
- The two lowest ratios (0.67, 0.70) are also the two lowest shares of engine words found in the library's text (0.63, 0.53), so the ratio moved with the page's readability on this sample.

## What this does not check

- The 15-token floor: every page here is dense, so a sparse real page (a title leaf, a page that is mostly an illustration) was not tried. Not checked.
- The 0.55 ratio on pages that are really unreadable: none of these pages is. Whether a real smeared page falls under 0.55, and whether a real clean page of another kind (typewriter, tables, other languages) stays above it, is not checked. The check only shows that a clean historic page does not fall under it, with the lowest observed at 0.67.
- Long-s and other period letterforms may lower the ratio on these pages; that bias cannot be separated here.

## Pages

| Page (path under the dataset's media folder) | sha256 | dpi | tokens | good | ratio | verdict | engine words also in the library's text |
| :-- | :-- | --: | --: | --: | --: | :-- | --: |
| sn82014782/1791-04-16_2_2.pdf | d58ee629353c19281ae60dd42d2ad188e2f1d44ad7edb44bfd2fbd96e6d06781 | 268 | 1136 | 794 | 0.6989 | OK | 0.53 |
| sn82014782/1795-06-06_1_4.pdf | e5c732086df06e00c9ba47764443234da31466243ce157f094243d27c55ef5fa | 242 | 1857 | 1247 | 0.6715 | OK | 0.63 |
| sn82016133/1778-02-17_1_1.pdf | 0e1b6f83abe4f2d8920286ed07b09eddfb6e275443c42117d26f4790190da565 | 297 | 1888 | 1480 | 0.7839 | OK | 0.76 |
| sn82016133/1778-02-17_1_2.pdf | ec9673e471745ea64aff28f137916eff18f2e0b108b224416f86a6ed7ac4e0f1 | 294 | 1858 | 1559 | 0.8391 | OK | 0.73 |
| sn82016376/1774-02-08_1_4.pdf | 39ba39aa9001740a740df64fd9246bfe215f7876ee6d953438ab650a8af18024 | 280 | 1624 | 1306 | 0.8042 | OK | 0.72 |
| sn82016376/1774-03-22_1_2.pdf | 686295be6b17b921b0cf8ae69294ff4116e2cdb7744b506ea46579c481bd17b9 | 282 | 2127 | 1667 | 0.7837 | OK | 0.68 |
| sn83016063/1800-03-31_1_2.pdf | 145e81de21775671a4387c2972588a5d8e2a70ae6168f18d808e2e6d543a3b64 | 176 | 3487 | 3140 | 0.9005 | OK | 0.83 |
| sn83016063/1801-02-09_1_3.pdf | e4699eecd559141acea24af7dce593c4f175bd5d5ec20511e69f09bb8c675961 | 157 | 2481 | 1980 | 0.7981 | OK | 0.73 |
| sn83020452/1776-07-19_1_1.pdf | 2f642732b728aa6d4bd8ffd417734567e9d44126630a9ac6964e7eb8ba2f4fe0 | 270 | 1881 | 1474 | 0.7836 | OK | 0.65 |
| sn83020452/1776-07-19_1_3.pdf | 6161fcf3f380294aaee727bcfa90e40e039a3f1c59505e72c08df7578b63cc1f | 270 | 1768 | 1483 | 0.8388 | OK | 0.76 |
| sn82014385/1809-07-08_1_1.pdf | 73edc82b6c773bef7b9759de0b96c4d7f7283534b19ea8979d38bf727ccbf2e7 | 297 | 2225 | 1698 | 0.7631 | OK | 0.74 |
| sn82014385/1809-07-08_1_2.pdf | 279fc21d637ee0bbce004b24f3927f2078451e387dd8b639a8adfa5a7ead0a77 | 294 | 3413 | 2615 | 0.7662 | OK | 0.73 |
| sn82014385/1809-07-12_1_1.pdf | 28f4f8656f9bb9dd848d254dc64e0bdc0bac49e41125a68225ba6fabe161cc49 | 299 | 2325 | 2094 | 0.9006 | OK | 0.88 |
| sn82014385/1809-07-15_1_3.pdf | bfaaeb6756c03bd473e1a3e5ffc8bc03fb30fe6664a338b6bf84e75e6b24e877 | 297 | 3404 | 2912 | 0.8555 | OK | 0.83 |
