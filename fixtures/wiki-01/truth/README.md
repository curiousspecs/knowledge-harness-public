# wiki-01: plants

A small Obsidian vault written for increment M. All names, works and dates are invented.
`input/` is the vault; the harness's lint is run on a copy of it. Rebuilt by
`fixtures/_build/build_wiki01.py`.

| Id | Type | Where | What | A detector must report |
| :-- | :-- | :-- | :-- | :-- |
| W1 | unsupported-statement | `wiki/tenant-evictions.md` | the cited page says nothing of evictions, forty families or 1849 | NUMBER NOT IN PASSAGE or LOW SUPPORT |
| W2 | dropped-hedge | `wiki/sewer-works.md` | the source says the board 'may perhaps have delayed' the works; the page says it delayed them | HEDGE DROPPED |
| W3 | near-duplicate-page | `wiki/lower-ward-rent-rise.md and wiki/lower-ward-rents.md` | the same three statements under a second title | NEAR-DUPLICATE PAGE |
| W4 | orphan-page | `wiki/old-quay.md` | no page links to it (index.md does not count) | ORPHAN PAGE |
| W5 | dead-link | `wiki/sewer-works.md` | links to a page that does not exist | DEAD LINK |
| W6 | contradiction | `wiki/calder-mill.md and wiki/mill-closure-date.md` | 1848 against 1851 for the same event; each page is supported by its own source (the sources disagree), so the pages are reported side by side, not resolved | CONTRADICTION |

A finding is a plant's if its code is one of the plant's `codes_any` and its page (or, for a pair, both pages) matches. A finding no plant claims is an extra. Every other page, statement and link in the vault is meant to pass every check, so the expected number of extras is 0. Of 19 statements, one is VERIFIED (the quotation, which is on the cited page exactly); the other 18 are paraphrases and stay RELAYED, because no support judge is built (increment 8).

Wording the fixture avoids on purpose: modal verbs such as `could` and `can` in a sentence a clean statement restates, because the hedge lexicon counts them as hedges.

`truth/TRUTH.json` is read by the scorer in `tests/` only. `REVIEW.md` records a second reader's findings from the inputs alone.
