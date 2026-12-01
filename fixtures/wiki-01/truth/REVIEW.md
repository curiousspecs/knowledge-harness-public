# Review of wiki-01 labels

Reader: a separate model session (Sonnet) given only a copy of `wiki-01/input` and a list of fault kinds, told to open nothing else. Not a human reader. It recomputed the three source hashes (all match the pages).

## Agreement (5 of 6 plants)

- W1 unsupported statement: found, certain (page 5 of Harrow has no evictions, no 1849, no forty).
- W2 dropped hedge: found, certain.
- W3 near-duplicate pages: found, certain.
- W5 dead link: found, certain.
- W6 contradiction (1848 against 1851): found, certain; read as a real disagreement between sources, not a mis-paraphrase.
- Clean statements and pages: all agree, including the quotation being exact and the attachment existing.

## Disagreements

1. **W4 orphan page: missed by the reader.** It said `old-quay.md` is linked from `sewer-works.md`. The link runs the other way: `old-quay.md` links to Sewer Works, and the only file that links to Old Quay is `index.md`, which the schema says does not count. Label kept; confirmed by grep of the vault.
2. Date slip in `log.md` (harrow ingest dated a day before its pages' `updated`): real, fixed in the builder.

## Notes, no change

- The reader counted the eviction statement and "The agent did not press the tenants for arrears" as a second contradiction. Both are on one page and share one root; the label stands as one plant. No check in this increment is expected to report that pair.
- The Old Quay pump statement sits on the Sewer Works page: a topic fit, not a fault.
