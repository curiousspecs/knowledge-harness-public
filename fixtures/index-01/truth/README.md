# Fixture index-01

> **WARNING. This file and `TRUTH.json` are ground truth. Never show them to the system under test.** Copy only `input/` into a run folder.

Status: unseen for the retraction plants; the recordings serve the citation check on `note-01` and `note-02` (both inputs unchanged).

## What it is

- `input/recordings/`: Crossref and OpenAlex responses recorded once, one file per request URL, in the format of `docs/spec/citation-check.md`. Every citation-check test replays these; none opens a network connection. Recording script: `../../_build/record_indexes.py`. No request carried a contact address, a `mailto`, a name or a key.
- `input/retraction.bib`: two entries for T-KH-06. One is a published paper that was retracted; one is the retraction notice for it, cited as though it were the paper. Both are real, public records and neither is invented.

## Plants

| Key | Type | A detector must report |
| :-- | :-- | :-- |
| `lancet1998` | RETRACTED_PAPER | the retraction flag, from the index responses |
| `lancet2010notice` | RETRACTION_NOTICE_AS_PAPER | the retraction-notice finding |

The five real references of `note-01` are the clean negatives for retraction (OpenAlex `is_retracted` false on 2026-11-06, re-read in the recordings).

## What is NOT verified

- **No person has chosen or verified the retracted paper.** The test plan asks for a retracted DOI "chosen and verified by a person". This one was chosen by a model session from public knowledge and confirmed only against the recorded Crossref and OpenAlex responses. Until a person has checked it against the publisher's notice, treat the label as one reader's.
- **The recordings are a snapshot** of the indexes on the day they were taken. They do not show that the indexes still answer the same way.
- OpenAlex was asked for single records and autocomplete only. Its list and search endpoints answered HTTP 429 on the day of recording (free daily budget used up), so no recording of them exists.
