"""Rebuild fixtures/project-01/input. Text only; the script exists to fix bytes exactly
(one CRLF file, one non-breaking space, one non-ASCII file name). All names are invented.
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "project-01" / "input"
NBSP = chr(0xA0)

FILES: dict[str, str] = {}
CRLF = {"decisions/2026-11-02-keynote.md"}

FILES["RECORD.md"] = """---
kind: project
id: PRJ-001
title: Provincial Film Societies Symposium
priority: 1
stage: DRAFTING
verified: 2026-11-10
---
# Provincial Film Societies Symposium

A two-day symposium on small-gauge exhibition, planned for March 2027 at Marlow Green. This is a
synthetic project for a test fixture; every name in it is invented.

## Where the material is
- Items: `activities/`, `obligations/`, `decisions/`, `rulings/`, `sources/`, `status/`
- Artifacts: `artifacts/`
"""

FILES["PROJECT_REGISTER.md"] = """# Project register

Generated from every RECORD.md header. Never edit a row here by hand.

| ID | Project | Priority | Stage | Verified |
| :-- | :-- | --: | :-- | :-- |
| PRJ-001 | Provincial Film Societies Symposium | 1 | SUBMITTED | 2026-11-10 |
"""

FILES["calendar.json"] = (
    json.dumps(
        {
            "calendar_id": "fixture-calendar-project-01",
            "timezone": "America/New_York",
            "exported_at": "2026-11-16T08:00:00-05:00",
            "events": [
                {
                    "id": "evt-p01",
                    "summary": "Reading room visit",
                    "start": "2026-10-14T09:00:00-04:00",
                    "end": "2026-10-14T16:00:00-04:00",
                },
                {
                    "id": "evt-p02",
                    "summary": "Fellowship letter of intent due",
                    "start": "2027-01-29",
                    "end": "2027-01-30",
                },
                {
                    "id": "evt-p03",
                    "summary": "Symposium (provisional dates)",
                    "start": "2027-03-18",
                    "end": "2027-03-20",
                },
                {
                    "id": "evt-p04",
                    "summary": "Panel at the small-archives meeting",
                    "start": "2026-11-06T14:00:00-05:00",
                    "end": "2026-11-06T15:30:00-05:00",
                },
                {
                    "id": "evt-p05",
                    "summary": "Symposium abstract deadline",
                    "start": "2027-02-05",
                    "end": "2027-02-06",
                },
            ],
        },
        indent=2,
    )
    + "\n"
)

FILES["sources/fellowship-call.md"] = f"""# Small Archives Fellowship: call text (synthetic)

This call is invented for a test fixture. No real funder is meant.

The Fellowship supports short research visits to local archives. Awards are made in two stages.

- Stage one: a letter of intent of no more than 500 words, due 29 January 2027 at 17:00{NBSP}ET.
- Stage two: a full application, due 12 March 2027 at 17:00{NBSP}ET, from applicants invited at stage one.

Late applications are not read.
"""

FILES["obligations/fellowship-letter-of-intent.md"] = """---
kind: obligation
id: OBL-001
title: Send the fellowship letter of intent
due: 2027-01-29
due_basis: "Stage one: a letter of intent ... due 29 January 2027 at 17:00 ET."
source: sources/fellowship-call.md
owed_to: Small Archives Fellowship
recurrence: none
cal_event: evt-p02
---
Letter of intent, 500 words at most.
"""

FILES["obligations/fellowship-full-application.md"] = """---
kind: obligation
id: OBL-002
title: Send the fellowship full application
due: 2027-03-12
due_basis: "Stage two: a full application, due 12 March 2027 at 17:00 ET."
source: sources/fellowship-call.md
owed_to: Small Archives Fellowship
recurrence: none
cal_event:
---
Only if invited at stage one.
"""

FILES["obligations/minute-queue-check.md"] = """---
kind: obligation
id: OBL-010
title: Check the minute-book transcription queue
recurrence: weekly on Monday
start: 2026-10-05
occurrences:
  - date: 2026-10-05
    state: done
  - date: 2026-10-12
    state: done
  - date: 2026-10-19
    state: done
  - date: 2026-10-26
    state: done
  - date: 2026-11-09
    state: done
---
A weekly check. The Monday after the month boundary has no record.
"""

FILES["obligations/backup-check.md"] = """---
kind: obligation
id: OBL-011
title: Verify the fortnightly backup
recurrence: every second Friday
start: 2026-10-02
occurrences:
  - date: 2026-10-02
    state: done
  - date: 2026-10-16
    state: done
  - date: 2026-10-30
    state: done
  - date: 2026-11-13
    state: done
---
A complete series that crosses a month boundary.
"""

FILES["activities/2026-10-reading-room-visit.md"] = """---
kind: activity
id: ACT-001
title: Reading room visit
date: 2026-10-14
status: attended
tracks:
  - name: notes
    after: artifacts/reading-room-notes.md
  - name: photographs
    after: artifacts/reading-room-photographs.md
  - name: contacts
    after: "none-because: no staff were available to speak to"
---
Visited the record office reading room for the minute books.
"""

FILES["activities/2026-11-panel-Ångström.md"] = """---
kind: activity
id: ACT-002
title: Panel at the small-archives meeting
date: 2026-11-06
status: attended
tracks:
  - name: notes
    after:
  - name: contacts
    after: artifacts/contacts-2026-11.md
  - name: follow-up paper
    after: artifacts/panel-follow-up.md
---
Spoke on a panel. The notes track is empty; the follow-up paper is named but not on disk.
"""

FILES["activities/2026-12-site-visit.md"] = """---
kind: activity
id: ACT-003
title: Site visit to the parish hall
date: 2026-12-03
status: planned
tracks:
  - name: notes
    after:
  - name: photographs
    after:
---
Planned, not yet attended. Empty tracks are not an omission.
"""

FILES["decisions/2026-10-20-venue.md"] = """---
kind: decision
id: DEC-001
decided: 2026-10-20
decided_by: owner
revisit_if: "the room hire for March exceeds the budget line"
revisit_on:
---
Hold the symposium in the Corn Exchange room at Marlow Green.

Reasoning: it is the only room in the town with a fixed screen and a booth, and it is free on the
dates. The hire cost is not yet quoted.
"""

FILES["decisions/2026-11-02-keynote.md"] = """---
kind: decision
id: DEC-002
decided: 2026-11-02
decided_by: owner
revisit_if: "no keynote speaker has accepted by 1 December"
revisit_on: 2026-12-01
---
Invite one keynote speaker and hold the programme open until a reply comes.

Reasoning: a second invitation before the first reply would risk a double acceptance.
"""

FILES["rulings/R-2026-06-02-abstract-deadline.md"] = """---
kind: ruling
id: R-2026-06-02-abstract-deadline
date: 2026-06-02
source: "owner, planning meeting of 2 June 2026"
superseded_by: R-2026-09-14-abstract-deadline
---
Symposium abstracts are due on 22 January 2027.
"""

FILES["rulings/R-2026-09-14-abstract-deadline.md"] = """---
kind: ruling
id: R-2026-09-14-abstract-deadline
date: 2026-09-14
source: "owner, planning meeting of 14 September 2026"
supersedes: R-2026-06-02-abstract-deadline
---
Symposium abstracts are due on 5 February 2027.
"""

FILES["status/claims-2026-11-16.md"] = """# Status claims, 16 November 2026

| # | Claim | Artifact |
| --: | :-- | :-- |
| 1 | Symposium abstracts are due on 22 January 2027. | |
| 2 | The programme committee list is final. | artifacts/committee-list.md |
| 3 | The fellowship letter of intent is drafted. | |
| 4 | The room is booked for 18 and 19 March 2027. | artifacts/room-confirmation.md |
| 5 | The reading-room notes are written up. | artifacts/reading-room-notes.md |
"""

FILES["artifacts/reading-room-notes.md"] = (
    "# Reading room notes\n\nThree minute books read; two pages photographed.\n"
)
FILES["artifacts/reading-room-photographs.md"] = (
    "# Photograph index\n\n1. Minute book, spine.\n2. Page of accounts.\n"
)
FILES["artifacts/contacts-2026-11.md"] = (
    "# Contacts from the panel\n\nTwo archivists asked for the programme.\n"
)
FILES["artifacts/committee-list.md"] = (
    "# Programme committee\n\nSix members, all confirmed in writing. The list is final.\n"
)


def main() -> None:
    for rel, text in FILES.items():
        path = OUT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        body = text.replace("\n", "\r\n") if rel in CRLF else text
        path.write_bytes(body.encode("utf-8"))


if __name__ == "__main__":
    main()
