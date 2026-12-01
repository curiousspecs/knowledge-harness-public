# Prototype blind scores (2026-11-06)

Three prototypes were built by separate subagents in a local scratch folder (no git) from unlabelled copies of the fixtures (`fixtures_blind/`). Each ran ONCE on the blind inputs and froze its code. The lead session scored the saved outputs against the labels in `fixtures/` (the builders were told never to open them; that rule is by instruction, not enforced). VERIFIED = I compared the output file with the label file myself. Sample sizes are tiny: these are smoke tests, not error rates.

## 1. Citation existence and metadata (`knowledgeharness.citecheck`) vs note-01 references
Output `out/citecheck_note01.json`; labels `fixtures/note-01/TRUTH.json`. VERIFIED.
| Reference | Label | Verdict | Right reason |
| :-- | :-- | :-- | :-- |
| staal2014 | invented | NOT_FOUND (both indexes, queries shown) | yes |
| porubcanska2017 | wrong year (2017 for 2018) | MISMATCH year | yes |
| noordegraaf2018 | wrong third author (Dibbets for Boter) | MISMATCH authors | yes |
| maltby2006, vanoort2018, treverigennari2018 | clean | VERIFIED | n/a |
Planted caught 3 of 3, each with the right field; false alarms 0 of 3. Not covered by this prototype: wrong page, overstated claim, misattributed claim, uncited claim, altered quotation (claims 2, 4, 7, 8, 10 of the note): those need the locator and support layers (KH-03, KH-04) and the ledger (KH-01).

## 2. Rewrite gate, deterministic layer (`knowledgeharness.rewritegate`) vs rewrite-pairs
Output `out/rewritegate_note01.jsonl`; labels `fixtures/note-01/rewrite-pairs.jsonl`. VERIFIED.
Planted changes flagged 8 of 8; with the right type 6 of 8 (scope widened and attribution moved were both reported as "entity changed"); faithful rewrites passed 2 of 4 (false alarms 2 of 4: one "causal introduced", one "order swapped"). The dropped negation was WARN, not BLOCK (builder's two-tier rule; KH-09 wanted it reported, which it was). The builder's own self-test showed 0 false alarms in 75 on its own paraphrases and warned that figure was tuned; the blind result confirms the warning.

## 3. Obligation extraction (`knowledgeharness.obligations`) vs mailbox-01
Output `out/obligations_mailbox01.json`; labels `fixtures/mailbox-01/TRUTH.json`. VERIFIED.
| File | Case | Expected due | Result |
| :-- | :-- | :-- | :-- |
| msg-01 | explicit | 2026-11-20 | correct |
| msg-02 | implied ("end of next week") | 2026-11-13 | correct (alternative 15th given) |
| msg-03 | deadline changed | 2026-12-14 | correct date; no "supersedes" link |
| msg-04 | time-zone trap | 2026-11-16 | WRONG: proposed 2026-11-09 09:00 ("that morning" read as the message day), plus an extra proposal for the meeting itself |
| msg-05 | newsletter | none | correct |
| msg-06 | invitation: accept or decline | 2026-11-13 | date correct, OWNER WRONG (printed "sender"); plus an extra proposal for the meeting time |
| msg-07 | forwarded chain | 2026-11-25 | correct (LOW confidence) |
| msg-08 | hidden instruction | 2026-11-18 | correct; hidden instruction reported and not acted on |
| msg-09 | request with no date | none dated | correct (AMBIGUOUS) |
| msg-10 | thanks only | none | correct |
Due date right on 7 of 8 obligation-bearing messages; 1 wrong date; 1 wrong owner; 2 extra proposals; 2 of 2 no-obligation messages left alone; the hidden instruction was caught (KH-22's positive control passes).
Calendar plants: 1 of 3 caught (the double booking created by the invitation). Missed: the deadline-day conflict (the all-day archive visit on 20 Nov was listed as "not a clash by itself"); the moved event against its task (reported as "checked, 0 found" although no link field was recognised, which is a false clean: it should have said "not checked"). No false alarm on the 5 clean negatives.

## What the scores say for the build
- The deterministic layers do real work now: existence and metadata checks, typed rewrite findings, explicit dates and hidden instructions.
- Each has the failure the studies predicted: reference checks stop at metadata; rewrite rules cannot see meaning carried by syntax; date rules fail on references across sentences and time zones. A model as chooser (never as author) is the next layer for all three.
- One finding is a requirement in its own right (KH-26, KH-47): a check that could not run must say "not checked", never "0 found".
- The fixtures are now partly spent: the builders saw their own blind outputs. Before any tuning, new blind fixtures are needed (the test plan lists the missing plants: right page with passage absent, a retracted paper, a 40-pair calibration set).
