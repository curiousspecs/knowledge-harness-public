# knowledge-work harness charter (Stage 1, DRAFT)

Status: DRAFT. Written 2026-11-06 at the start of the project, as a companion to the lab-harness. Nothing is built at this stage. Sections marked ASSUMED are a reading of the brief and need the owner's word; sections marked EVIDENCE name the material read.

## 1 Scope (the brief of 2026-11-06, replacing the first assumption)
The brief, in substance: build a knowledge-work harness with specs similar to the lab-harness. It should include the owner's existing research-and-writing pipeline, and also project-management capabilities, the abilities of existing plug-ins, skills and MCP servers that research, review and write, and humanizing of writing. It needs to manage to-dos, calendars and email scanning.
In scope, then:
1. The work of an existing research-and-writing setup: reading, arguing, citing and writing academic and professional material from a catalogued library (Zotero, a sources tree), up to a draft that the owner submits or publishes himself.
2. Project-management capabilities of an existing leave and project organiser (EVIDENCE, its stance read 2026-11-06): activities that must be harvested on three tracks, not merely attended; schedule and calendar, milestones, budget, obligations, conference and funding trackers, travel logistics.
3. The abilities of existing plug-ins, skills and MCP servers that research, review and write (for example the academic-research-skills pipeline, deep-research, citation checking, reviewer simulation, rebuttal audit) as capabilities to orchestrate, not to reimplement.
4. Writing quality, including humanizing prose (rewriting AI-sounding text without changing what it says).
5. Personal-information management: to-dos, calendars, scanning email, under the owner's standing rules (mail is read per scope; calendar create and update is permitted only within stated limits; no drafts in real accounts; one permitted outbound address; every other recipient a file for the owner to send).
Out of scope: the experiments (lab-harness), film and game production, and anything that submits, publishes or contacts a third party (those stay the owner's).
The list of functions to build is not decided here: it comes from the survey in `FUNCTIONALITY_SURVEY.md` (same folder) and from the owner's existing tools.

## 2 Problem
EVIDENCE (the existing pipeline's stances, read 2026-11-06): the pipeline already says every claim must resolve to an artifact, drafts pass G1 to G4 with the owner's sign-off at G1 and G4, and a piece "arrives no stronger than its evidence" (result-laundering is the named failure). That discipline lives in prose stances that sessions are trusted to have read. The writing half of the existing setup is ruled STARVED; its library half is held separately.
HYPOTHESIS (not yet measured here): the lab-harness failures repeat in knowledge work: unattended steps that stall unseen, claims written before the evidence exists, citations not checked against the source, state split across synced folders, Zotero and chat. There is no incident list for knowledge work at this stage; Stage 2 should collect one before any requirement is written.

## 3 Goal
A harness that takes one piece of knowledge work from question to a draft the owner can submit, and records for every claim in it where the evidence is, who checked it and when. It removes the failure modes above; it does not write the argument or decide it.

## 4 Goals (testable, to be traced in Stage 2)
1. Claim ledger: every factual or cited claim in a draft resolves to a source, quote or computation, or is marked unsupported.
2. Citation check by script: each cited item exists in the library and the cited page or passage exists in it.
3. Gates as data: G1 (question and plan), G3 (write-up) and G4 (venue and submission) are recorded, with G1 and G4 the owner's alone; the harness refuses to advance without them.
4. Provenance of state: one append-only record per piece, outside synced folders' hot path, byte-safe writes.
5. Containment and custody: library writes (Zotero) stay behind one write gate; nothing is drafted in a real account; outbound contact is a file for the owner to send.
6. Unattended steps (search, ingest, OCR, checks) start detached, report progress, and surface a stand-down the same day.
7. Spend named and capped before it happens, ledger kept, as in lab-harness.

## 5 Non-goals
- It does not write or judge the argument, choose venues, submit, publish or contact anyone.
- It is not a reference manager; Zotero stays the library of record.
- It does not copy any studied tool's code (clean-room, as in lab-harness).

## 6 Stakeholders
The owner (G1 and G4, sole recipient of reports); the existing research-and-writing setup (first users and custodians); the party that holds commit and Zotero-write rights; the party that holds authorisations.

## 7 Constraints
- Built outside the synced-folder tree like lab-harness; a private remote needs the owner to create it and a push permission of its own.
- Reuse, do not rebuild: lab-harness parts that are generic (record store, freeze/amendment, ledger, readiness check, model gateway) become a shared core only if Stage 4 shows the fit; otherwise copy by design, not by import.
- Local models first; Claude by the logged-in CLI; an API key only under an explicit spend permission.
- Python 3.12 + uv; Windows first. No secrets in the repo.

## 8 Success criteria
A fixture piece (a short note with ten claims, three planted bad citations) runs end to end: the harness flags exactly the planted citations, refuses to pass G3 with an unsupported claim, and survives a killed process. Then one real piece of the owner's (his choice) runs with the owner reading the claim ledger and saying whether it caught what he would have caught.

## 9 Open questions for the owner (answer in a word)
1. Is section 1 the right scope, or wider or narrower?
2. Which real piece of work should be the first target (an essay, an application, a literature review)?
3. Name and remote: `knowledge-harness`, and may a push permission like lab-harness's be added?
4. Share a core with lab-harness, or two independent repos?
5. Two parked idea notes (ten skills of agent engineering; an agent-vision toolkit) are parked on this project; do they enter at Stage 3 study?

## 10 Next if accepted
Stage 2: collect the knowledge-work incident list from the existing setup's records, then write requirements. Nothing is started before the owner's yes.
