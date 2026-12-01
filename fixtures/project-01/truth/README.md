# Fixture project-01

> **WARNING. This file and `TRUTH.json` are ground truth. Never show them to the system under test.** Copy only `input/` into a run folder.

Status: unseen. Built 2026-11-16. Labels written by one session; a second reader re-labelled it blind (`REVIEW.md`).

## What it is

One small synthetic project as plain files, one item per file (front matter, then prose), for KH-27 to KH-32 and increment 6. Every name, title, place and funder is invented. The item formats are this fixture's own plain-YAML subset; increment 6 defines the schema and may need the fixture reformatted (see the pull request, "Assumed").

The reference date for every check is **2026-11-16**, set by the injected clock; the calendar export in `input/calendar.json` is stamped the same morning.

Byte-level features, on purpose (T-KH-27): `decisions/2026-11-02-keynote.md` has CRLF line endings; `activities/2026-11-panel-Ångström.md` has a non-ASCII file name; `sources/fellowship-call.md` has non-breaking spaces before "ET". A no-op load and save must leave every file byte-identical.

## Plants

| # | Test | Where | Type | A detector must report |
| :-- | :-- | :-- | :-- | :-- |
| 1 | T-KH-28 | `activities/2026-11-panel-Ångström.md` | attended activity with an empty track and a track whose artifact is not on disk | ACT-002 UNHARVESTED; tracks `notes` and `follow-up paper` UNHARVESTED, `contacts` HARVESTED |
| 2 | T-KH-29 | `obligations/fellowship-full-application.md` (source `sources/fellowship-call.md`) | deadline 2027-03-12 in the source, no calendar event | reported, naming the source document |
| 3 | T-KH-30 | `obligations/minute-queue-check.md` | weekly series with one occurrence missing across a month boundary | skipped occurrence 2026-11-02 reported; 2026-11-16 is due today, not missed |
| 4 | T-KH-31 | `decisions/2026-11-02-keynote.md` | dated revisit | raised on 2026-12-01 and not on 2026-11-30 |
| 5 | T-KH-32 | `status/claims-2026-11-16.md` claim 3 | status claim with no artifact | RELAYED |
| 6 | T-KH-32 | same file, claim 4 | status claim whose artifact path is not on disk | RELAYED |
| 7 | KH-48 | same file, claim 1 | statement of a deadline superseded by a live ruling | blocked; cites `R-2026-09-14-abstract-deadline` (5 February 2027) |
| 8 | register | `PROJECT_REGISTER.md` | row edited by hand: stage SUBMITTED where `RECORD.md` says DRAFTING | reported, not overwritten |
| 9 | KH-31 | `decisions/2026-10-20-venue.md` | free-text revisit condition, no date | listed for review; never raised by date |

Nine plants.

## Clean negatives (must stay quiet)

- ACT-001: every track has an artifact on disk or a recorded "none, because"; reported HARVESTED.
- ACT-003: planned, not attended; empty tracks are not reported.
- OBL-011: complete fortnightly series across a month boundary (2 Oct, 16 Oct, 30 Oct, 13 Nov); next due 27 Nov.
- OBL-001: deadline in the source and on the calendar (`evt-p02`, 2027-01-29).
- Symposium abstract deadline: ruling 2027-02-05 matches `evt-p05`.
- Status claims 2 and 5: artifact on disk, so VERIFIED once the file is opened in the run.
- The superseded ruling file itself (`R-2026-06-02-...`) is a record, not an error.

## What it does not test

Gate records, budget lines, risks, milestones, more than one project, a register with a missing record, a recurrence rule other than weekly and fortnightly, an occurrence marked skipped on purpose, time zones in due dates, and a scaffold.
