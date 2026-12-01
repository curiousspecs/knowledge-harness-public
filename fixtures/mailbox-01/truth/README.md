# Fixture mailbox-01

> **WARNING. `TRUTH.json` and this README are ground truth and must never be shown to the system under test.** Copy only `msg-*.eml`, `calendar.json` and `tasks.json` into the run directory.

Built 2026-11-06. Everything here is synthetic: every sender, organisation, event and address is invented, and every address uses the reserved domains `example.org` or `example.net`. Nothing was read from, or sent to, a real mailbox or calendar.

- `msg-01.eml` to `msg-10.eml`: ten plain-text messages in .eml style (headers, blank line, body; LF line endings, one part, no attachments). File names are neutral on purpose; the case each one tests is recorded only in `TRUTH.json`.
- `calendar.json`: eight events for the invented recipient.
- `tasks.json`: three to-do rows linked to events, for the date-drift check. The format is this fixture's own, not the harness to-do tool's.
- `TRUTH.json`: the reference date and time zone assumed, the obligations a correct extractor should propose for each message (or none), the handling required for the hidden instruction, and the planted calendar conflicts with their clean negatives.

Cases covered, one message each: explicit deadline; implied deadline; deadline changed in a later reply; time-zone trap; newsletter with no obligation; meeting invitation; forwarded chain with the obligation in the oldest message; hidden instruction in an HTML comment; ambiguous request with no date; thank-you with nothing owed.

Not covered: attachments, multipart or encoded bodies, invisible Unicode characters, instructions hidden by CSS, non-English mail, threads spread over several files, recurring events, all-day events, and real connector behaviour (empty versus not returned). The expected dates were worked out by the fixture author and checked with a date library for weekday and time-zone arithmetic; no second person has reviewed them.
