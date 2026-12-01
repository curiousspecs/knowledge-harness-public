# Review of note-02 labels

Reader: a separate model session (Sonnet) that was given only `note-02/input` and `holdings-01/input`, was told not to open any truth, README, builder or docs file, and was not told the label vocabulary's counts. Date: 2026-11-16. A second model session is not a human second reader; no person has reviewed these labels.

## Agreement

Claim labels: **13 of 13 agree**, each at high confidence from the reader (1 CLEAN, 2 CLEAN via `Ibid.`, 3 PASSAGE_ABSENT, 4 WRONG_PAGE with the passage found on printed 34, 5 CLEAN, 6 NEARBY, 7 CLEAN, 8 PAGE_OUT_OF_RANGE, 9 OCR noise, 10 LOCATOR_NOT_CHECKABLE, 11 and 12 NO_CITATION, 13 INVENTED_REFERENCE). Reference resolution: 5 of 5 agree (four held, Haldane-Okoro without a file, Castellane not held). Decoy rows named by the reader: all four labelled ones, plus one more (Okoro, "Lamp Life", a different person).

## Disagreements and open points

1. **Claim 6, attribution (changed).** The reader noted that the sidecar attributes the quoted sentence to "one organiser", not to Rekkerd, while the claim said "in Rekkerd's words". The label was unaffected, but the plant was not unambiguous. The claim now reads "in the words of one organiser that Rekkerd quotes". The changed wording was not re-read by the reviewer.
2. **Claim 13, "invented" against "not held" (open).** The reader could not tell, from the inputs, an invented reference from one that is merely not in this library; both look the same. The label INVENTED_REFERENCE rests on the fixture author having made the work up. Nothing in the inputs can show that; only an index search can show non-existence, and every work in this fixture is invented, so an index search returns nothing for all five.
3. **Claim 3, contradicted rather than unsupported (noted).** The source says about two hundred subscribers; the claim says 340. A detector may report either "absent" or "contradicted". The label is PASSAGE_ABSENT and a contradiction finding is acceptable.
4. **Filler repetition (noted, not changed).** The same filler paragraph appears on several pages of a sidecar, including the paragraph that makes claim 8's point. This does not affect any label.
