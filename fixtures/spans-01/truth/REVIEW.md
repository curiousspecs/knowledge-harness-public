# Review of spans-01 labels

Reader: a separate model session (Sonnet) given only `spans-01/input/doc.md`, told not to open any truth, README, builder or docs file. Date: 2026-11-16. Not a human reader.

## Agreement

- Protected spans: the reader listed **15 of 15** (front matter 1, code 3, links 4, quotations 3, citations 4), with the same extents, including the outer-span-only reading of the quotation and link inside the code block and the front matter, and the double-backtick span with its non-breaking space.
- Tables and maths: 3 of 3 reported present (inline maths, display maths, table), not protected.
- Look-alikes: **4 of 4** agree (`$5 and $10`, `(2 of 3)`, `(1990s)`, `[sic]`). The reader also named the accented parenthesis "(café, naïve, Ångström)" and the link title "Finding aid" as non-spans; neither is labelled, and neither is a span.
- Style-lint wording: the six plain-prose phrases agree. Inside spans, the reader found "delve into" in the front matter, "delve into" and "rich tapestry" in the curly quotation, and "delve into" and the single word "tapestry" in the code comment: **all labelled instances agree**; "tapestry" alone is not a labelled phrase.

## Disagreements and open points

1. None on labels.
2. **Non-breaking space (noted).** The reader rated byte-exactness of the double-backtick span as medium confidence, since the character is invisible. The label is by bytes and the build script asserts the offsets; the test `test_spans_offsets_round_trip` checks the character is present.
3. **Two-work citation (noted).** The reader judged "(Rekkerd 2016, 52; Brandvold 2019, 27)" one span, not two split at the semicolon. The label is one span. A detector that splits it protects the same bytes but reports a different count.
4. **`$5 and $10` (noted).** A naive maths parser would read it as maths; the reader and the label say it is money.
