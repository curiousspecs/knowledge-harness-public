# Review of todo-01 labels

Reader: a separate model session (Sonnet) given only `todo-01/input` and the tool's rules as a list, told not to open any truth, README, builder or docs file. Reference date 2026-11-16. Not a human reader.

## Agreement

Plants: **4 of 4 agree**: FX-014 closed with no evidence and no closer; FX-004 and FX-005 near-duplicates (the reader computed 8/10 = 0.80); FX-G001 an overdue third-party gate with its follow-up (due 2026-11-18, `#people`, `@src:gate:FX-G001`) absent; FX-003 calendar drift (event 2026-11-24, task due 2026-11-19). Clean negatives: all agree, with the same near-miss figures (FX-004 against FX-006: 4/12 = 0.333). Coverage: all 13 fields, four statuses, five priorities and every date mark found. Canonical order: confirmed (undated last was an assumption of the reader).

## Disagreements and open points

1. None on labels.
2. **FX-011 absent (noted).** The reader saw the gap in ids. It is not a plant; the README now says so.
3. **Gate created after its dependent (noted, not changed).** FX-G001 is dated two days after FX-002, which depends on it. Harmless.
4. **Order of undated tasks (open).** The position of the undated FX-008 (last) rests on an assumption about the tool's sort, not on a rule in the design documents.
