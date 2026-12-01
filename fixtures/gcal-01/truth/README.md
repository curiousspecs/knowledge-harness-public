# Fixture gcal-01

> **SYNTHETIC. These responses were not recorded from Google.** They were written by hand from
> the Google Calendar API v3 resource shapes (CalendarList, Events list, Events get,
> Events insert, Events patch, Events delete) so that the Google Calendar adapter could be built
> and tested with no network call. The adapter has not met the real API. Every id, address and
> name is invented; the addresses use the reserved `example.invalid` domain.

Status: unseen. Built 2026-11-23. No truth labels: the files say what a replay answers, and the
tests assert on the adapter's requests and results. A second reader has not reviewed it.

## Layout

`input/recordings/<scenario>/NN-name.json`, one recording per request. A recording is
`{"request": {"method", "path", "query"}, "response": {"status", "headers", "body"}}`. A replay
serves a scenario's files in file-name order, one per request, matched on method, path and
query; a request with no recording left is a failure, so a request the adapter was not meant to
make cannot pass unseen. `body` is the decoded JSON, or a string for a non-JSON body.

| Scenario | Holds |
| :-- | :-- |
| `read-events` | calendar list; events list in two pages (a `nextPageToken`); get; get of a missing event (404); a search; an empty calendar; a changes listing with one created, one updated and one cancelled event |
| `write-lifecycle` | insert, get, get, patch, get, delete, get-after-delete (the event, `status: cancelled`) for one all-day event |
| `errors` | 401, 403, 429 with `Retry-After`, 503, 410, and a 200 whose body is HTML |

## What differs from the real API, as far as is known

- Update is `events.patch` (HTTP PATCH with the changed fields), not `events.update` (PUT with
  the whole event): the Write Gate hands the adapter only the fields to change.
- Every write carries `sendUpdates=none`.
- Field values are plausible, not observed: a real response may carry fields this one omits
  (for example `conferenceData` or `birthdayProperties`), and a real echo of `start` may add or
  normalise `timeZone`.
- Rate-limit and backend-error bodies follow the documented error resource; their `reason`
  strings are the documented ones, not observed ones.

## Not tested

Time zones other than one fixed zone; recurring events and `recurringEventId`; `syncToken`
paging; `410 Gone` on a sync token; attachments; conference data; a real OAuth token or token
refresh.
