# Fixture todo-01

> **WARNING. This file and `TRUTH.json` are ground truth. Never show them to the system under test.** Copy only `input/` into a run folder.

Status: unseen. Built 2026-11-16. Labels written by one session; a second reader re-labelled it blind (`REVIEW.md`).

## What it is

One to-do list in the harness's to-do line format, and a calendar export in the shape the drift check reads, for increment T. Every task, name and place is invented. The reference date for every check is **2026-11-16** (injected clock).

Inputs:
- `FX.md`: front matter (`tags`, `organ`, `prefix: FX`), the heading, one rules line, `## Open` (11 tasks), `## Gates` (2), `## Closed` (4). Ids are `FX-nnn` and `FX-Gnnn`; the prefix is the fixture's own, not one of the owner's.
- `calendar.json`: three events, as `[{"id","start","summary"}]`.

The file is written in the tool's canonical order (Open and Gates by due or follow-up date, then priority, then id; Closed newest first; no trailing space; LF; final newline), so an import followed by an export must be byte-identical.

## Fields in use

Statuses: `[ ]` open, `[/]` in progress, `[x]` done, `[-]` cancelled. All five priorities. Dates: created, start, follow-up, due, done, cancelled. A dependency (`⛔`) on a task and on a gate. All thirteen `@` fields: `src`, `holder`, `guess`, `undated`, `contact`, `loc`, `cost`, `deliverable`, `cal`, `ref`, `checked`, `evidence`, `by`. Tags used: `writing`, `admin`, `research`, `reading`, `people`. Evidence kinds used: `mail:`, `walk:`, `said:`.

## Plants

| # | Type | Where | A detector must report |
| :-- | :-- | :-- | :-- |
| 1 | Close with no evidence | FX-014 (done, no `@evidence`, no `@by`) | lint error: closed without evidence and closer |
| 2 | Near-duplicate | FX-004 and FX-005 (word-Jaccard 0.80 over the action text; different `@src`) | reported as near-duplicates, naming both |
| 3 | Overdue gate | FX-G001 (`@holder:ext:records-office`, follow-up date 2026-11-09, seven days before the reference date, no follow-up task exists) | overdue third-party gate; one follow-up task due 2026-11-18, tagged `#people`, `@src:gate:FX-G001` |
| 4 | Task linked to a calendar event that has moved | FX-003 (`@cal:evt-b02`, due 2026-11-19) against `evt-b02`, now 2026-11-24 | calendar date differs |

Four plants.

## Clean negatives (must stay quiet)

- FX-002: `@cal:evt-b01`, due 2026-12-03 and the event on 2026-12-03: dates agree.
- FX-004 and FX-006: both open "Email the archivist ...", Jaccard 0.33, below the 0.6 threshold; not near-duplicates.
- FX-G002: follow-up date 2026-12-01 is after the reference date.
- FX-008: no due date, with an explicit `@undated` (a warning at most, never an error).
- FX-013, FX-015, FX-016: closed with evidence and closer.
- FX-009 and FX-012: have prerequisites that exist; FX-G001 and FX-G002 are each a prerequisite of an open task, so neither gate is an orphan.
- `evt-b03` has no linked task; the drift check does not report events without tasks as task drift.
- One task per source: no two open tasks share a `@src`, except `talk:`, `owner:` and `legacy:` kinds.

Expected lint errors: exactly FX-014's missing evidence and missing closer. Lint warnings (unknown first verbs, `@undated`) depend on the verb list a port adopts and are not labelled.

## Not tested

The id FX-011 is unused; the gap is not a plant and nothing is labelled on it.

Recurrence (`🔁` is not in the original line format; the port adds it under increment T), a legacy file with no `prefix`, a retired id reused, a hand-ticked box, a lock file, history files, an event with attendees, an all-day event, an event deleted from the calendar, a task linked to an event owned by another list, a Windows console.
