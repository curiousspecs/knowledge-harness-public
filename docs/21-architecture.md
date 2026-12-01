# Knowledge-work harness: architecture (Stage 4, DRAFT for the owner's review)

Written 2026-11-06. Nothing here is built or decided. Inputs read: `00-charter.md`, `10-srs.md` (v0.1 plus Amendments v0.2, which govern), the owner's access rulings and recorded incidents (not published), `FUNCTIONALITY_SURVEY.md`, `30-test-plan.md`, the PROPOSAL sections of the three `re/*/FINDINGS.md` files (sections 2 to 6 of claim-integrity, 1.4 to 9 of pim-safety, 5 to 11 of rewrite-gate; the per-tool study sections before them were not read line by line), and from lab-harness `docs/10-srs.md`, `docs/adr/0001-record-store.md`, a study of OpenWorker (sections 1 to 6 and Lessons). `fixtures/` was not opened. No third-party source was opened.

Marks: **ASSUMED** = my choice where the record is silent (each is repeated in `26-open-decisions.md`). **[U]** = not determined; the check is named. `CP/` = the root of the owner's existing project tree. `KH-nn` = SRS row; `T-KH-nn` = test-plan row. An `organ` is one of the owner's separate project set-ups; the word survives as a field name in records.

## 1 Context

### 1.1 The owner and what stays his
The owner is the only user and the only recipient. These stay his under every design below: authorship and the argument; venue, submission, publishing; sending anything to anyone but himself; spending; deleting; sign-off at every point he names; ticking a to-do (KH-19); the label on a calibration pair (KH-04); accepting or rejecting each rewrite (KH-09). The harness flags, measures, proposes and records.

### 1.2 Freestanding, with imports
The harness is an application anyone can install (KH-60). It needs none of the owner's existing setup to run: no existing project tree, no separate project set-up, no existing tool, no Claude Code skill or connector. What the owner's setup holds today (to-do lists, project records and register, the source holdings and their page-text sidecars, the OCR queue, rulings in decision files) is imported once, at installation, by importers that report what they took and what they could not parse (increment 9). After import the harness's own records are the ones it uses.

Optional modules are switched on or off per installation (KH-61). Mail triage is one; it is off in the owner's build. Expansion adapters (other reference managers, other note stores) are modules of the same kind.

### 1.3 Shape in one paragraph
The harness is a Python library with a command line (`kh`) and its own append-only record store, run by its user or by its own scheduler. Model work goes through one gateway, smallest adequate local model first (D33). Everything it reads from an account passes one function (the Unified Reader); everything it writes anywhere outside its own data folder passes one function (the Write Gate). The checks at its core (citations, rewrites, claims) are deterministic first, use a model only as a chooser among candidates, and abstain when they cannot decide. Research, reading, writing, review and project functions are built in; they are not calls to outside skills.

## 2 Containers

| Container | What it is | Where | Talks to |
| :-- | :-- | :-- | :-- |
| `kh` core | Python 3.12 package `knowledgeharness` (ASSUMED toolchain, charter s7) with the components of section 3 | Code repo outside synced folders | Everything below |
| Harness data root | Record stores (hash-chained JSONL), run folders, blob cache, outbox, project files | ASSUMED: one folder outside any synced tree, refused by a path guard if it is not (KH-40). Exact path is D14 | `kh` only |
| Importers | One-time readers of the owner's existing records (to-do files, project records, holdings, sidecars) | `kh` | The data root, once per import |
| Account adapters | Calendar, reference manager, note store; mail only when the mail module is on. Each with its own credential in the OS credential store, scopes read back at start | Adapter code in `kh` | Their services; never any other component |
| Model back ends | Local model server; logged-in Claude CLI | Host | Model Gateway only |
| Scholarly indexes | Crossref, OpenAlex (read-only HTTP) | Outside | Citation Checker only |


## 3 Components

The task brief listed ten components. Three are added, each with its reason: a **Model Gateway** (KH-36 is only testable if no model call can bypass one gate: test plan s9), a **Rulings and Gate Register** (KH-48 and the amended gate rule have no other home), and the **Fixture Suite** as a component in its own right (KH-44 blocks release).

### 3.1 Record Store (RS)
- Responsibility: every fact the harness must not change later. Append-only, hash-chained JSONL, binary append, read-back, torn-tail refusal, OS lock, refusal of synced paths.
- In: a record (kind, payload). Out: sequence number and line hash; `verify` report naming the first break.
- Satisfies: KH-40, KH-38 (chain), KH-17, KH-39 (run id on every record).
- Existing tools: none inside a synced folder is reused for the store itself. The design is lab-harness ADR 0001; see `23-shared-core.md` for how the code is obtained.
- New code: a head-hash anchor file per store written at each run end (ADR 0001 says truncation at a line boundary is invisible without one), and a derived SQLite index, rebuilt on demand, never authoritative.

### 3.2 Run Supervisor and Scheduler (RUN)
- Responsibility: start unattended steps detached; progress file, heartbeat, run-id-named DONE / FAILED / STOP markers; a reader that age-checks the heartbeat from files, never from a process query; a job table with next-run times; on start, run each missed job once if inside its cutoff, otherwise record it SKIPPED with the count and times missed.
- In: job definitions (id, schedule, command, cutoff, declared writes). Out: run records, stand-down records.
- Satisfies: KH-33, KH-34, KH-35 (produces the stand-down record), KH-39.
- Trigger: the operating system's scheduler (Task Scheduler on Windows, cron or a user service elsewhere), registered by `kh schedule install`; the harness's own job table decides what runs.
- New code: the job table, catch-up rule, heartbeat reader. From the openworker study (ideas only): one catch-up run with the skipped occurrences counted; a stale-run repair at start; a declared-writes list approved once per job and bound to exact targets.
- Numbers the SRS lacks (test plan s9): heartbeat cycle and cutoff. ASSUMED defaults: heartbeat every 60 s, stale at 5 minutes; cutoff 24 h for daily jobs, 2 h for jobs tied to a clock time (D15).

### 3.3 Model Gateway and Spend Ledger (GW)
- Responsibility: the only way any component calls a model. Applies the per-task routing table (local model, logged-in CLI, or refuse), the per-call output limit, the run cap; writes one ledger row per call, probes included, before returning.
- Satisfies: KH-36 (as corrected: no API spend permission exists, so the API route is absent, not disabled), KH-43, KH-18 (reports how many model families answered).
- New code: all of it. A task type with no quality record in the store is not routed to a local model by default (KH-43); cost for the logged-in CLI is written as "unknown", never empty.
- Routing order (D33): for each task type, the smallest local model whose quality record is adequate; then the next larger local model; the logged-in CLI only when no local model qualifies and D7 lets the text leave the machine. Each step up is recorded with the reason.

### 3.4 Unified Reader (UR)
- Responsibility: one function, `read(sources, window)`, returning calendar events, to-dos, wiki pages and, when the mail module is on, mail, in one normalised item shape (`22-data-model.md` s2), plus a source report in which every source ends READ-WITH-ITEMS, READ-EMPTY, PARTIAL or NOT-READ. A source that was not read is listed, never left out.
- Sub-parts: (a) source adapters; (b) known-positive probe per source: a canary the user creates once, asked for through the same route and kind of query as the real read; no canary seen means NOT-READ whatever else came back; (c) completeness checks (continuation token, calendar metadata with no event list, body at the length cap, count mismatch); (d) for mail only: sanitiser (HTML to text, hidden elements and invisible code points removed and kept in a side field, delimiter neutralised) and zoner (author's new text, quoted, forwarded, signature).
- Adapters: the harness's own to-do store; the calendar port's adapters; the Memory Store port's adapters; the mail module's adapter (a dedicated read-only client; scopes read back at start and refused if wider). Fixtures use file-export adapters.
- Satisfies: KH-45, KH-26, KH-22, KH-47, KH-25, KH-53 in part.

### 3.5 Write Gate (WG)
- Responsibility: the only path for any write outside the harness data root. An allowlist by exact operation name, from the installation profile; anything else, including a name the gate has never heard of, is refused and logged. Every attempt, allowed or refused, is one append-only record with the item id and the approval source. A write happens only with a one-time plan token, and is read back.
- The allowlist for the owner's build:

| Operation | Pre-check in the gate |
| :-- | :-- |
| `cal.create_event`, `cal.update_event` | No attendee, invitation or response field; update refused if the event has attendees or another organiser (D16); event text cites a source |
| `cal.delete_own_event` | Event id in the owned-events ledger with a verified CREATED record and no later DELETED; ledger chain verifies |
| `ref.create_item`, `ref.attach_linked_file`, `ref.add_to_collection`, `ref.trash_item` | Item passed IN's gates; trash only, never a hard delete; read back as a receipt and listed in the next ingestion report (D34) |
| `memory.write_page` | Path inside the harness's own vault (D31) |
| `files.shelve` | Destination inside the sources tree named in the profile; never overwrites; source and destination hashes equal |
| `outbox.file` | Local file into the outbox; no network code |

- With the mail module on, its own rows are added: `mail.label_add`, `mail.label_remove`, `mail.mark_read`, `mail.mark_unread`, `mail.archive`, each on a target that came from a Reader item.
- With the mail module on and the user's choice set, one more row: `mail.send_report_to_self`, sending a harness report to the user's own address and no other.
- Never on any list: mail to anyone but the user, draft, reply, forward, delete, filters; calendar respond or attendees; a hard delete anywhere; publish, submit, spend.
- One barrier is structural: no adapter exposes an operation that is not on some allowlist, so a forbidden call has no code path.
- Backstop: a read-only reconciliation job compares the write log with what the account shows and reports any change with no matching write attempt. A per-run cap on account writes (D15) limits a wrong mass action.
- Satisfies: KH-23 as amended, KH-37, KH-41 as amended, KH-38, KH-62.

### 3.6 Obligation Extractor (OX), mail module only
- Responsibility: turn Reader items into obligation proposals. Order: rule pre-filter (bulk and list mail gets "no obligation" with no model call); deterministic date candidates from the author zone with the reference moment set to the message's send time; then a model used only as a chooser over numbered candidates with a fixed schema (owed: yes / no / unsure; which candidate, or none; the exact sentence relied on); code validates that the sentence is verbatim in the author zone; thread reconciliation produces "date changed" and "withdrawn" proposals that link both message ids and never edit the older one. It abstains (a dateless proposal marked "needs the owner", with the reason) when the date came only from quoted text, two candidates tie, the body was truncated, or hidden content was stripped from the sentence relied on.
- Also here: reply accounting (KH-54): a message from the owner is itemised (numbered lines, links, highlighted spans) and each item ends ADDRESSED, CAPTURED or DEFERRED; an unaccounted item fails the run.
- Out: proposals. They reach the to-do module only through its own rules, which refuse a duplicate source (so one message cannot become two tasks).
- Satisfies: KH-21, KH-22 (instruction-like text reported as content, nothing else happens), KH-54 (for mail and chat; chat replies are outside the harness, see section 5).
- Existing practice: a to-do review skill does this as model work today; the extractor replaces the extraction step, not the review.
- New code: all of it. With no model quality record the model step is skipped and every dated candidate becomes "needs the owner" (KH-43, KH-05).

### 3.7 Claim Ledger and Citation Checker (CL)
- Responsibility, in four stages that write to one per-piece ledger:
  1. **Ledger build** (KH-01): one row per claim with text, location, source id, locator, status, checker, date. Rows are never deleted; a superseding row invalidates an older one. A claim about a primary work (film, text) is typed as such and needs a locator in that work (KH-49).
  2. **Existence and metadata** (KH-02, KH-05, KH-06): no model. Entries come from the reference manager's structured record. DOI lookup, else title search, in two indexes; field-by-field reason codes; verdicts CONFIRMED, CONFIRMED WITH DIFFERENCES, SINGLE INDEX ONLY, NOT FOUND, UNCHECKED. A failed lookup is UNCHECKED with the cause. Retraction fields are read from the same responses. Before any NOT FOUND the owner's own holdings index is searched (KH-47).
  3. **Locator and passage** (KH-03): resolve the source to its sidecar text; printed-page map; quotation search on the cited page, then one page either side, then the whole document; outcomes QUOTE ON PAGE, NEARBY, ELSEWHERE, NOT FOUND, PAGE OUT OF RANGE, LOCATOR NOT CHECKABLE.
  4. **Support judgement** (KH-04): deterministic pre-checks (numbers, names, strength and scope words) that stand whatever the model says; then one model question per pair returning SUPPORTS / DOES NOT / CANNOT TELL plus the sentence relied on, voided if that sentence is not verbatim in the passage. Calibration rates for the exact configuration are printed at the top of every run; below the owner's threshold, or with no calibration for the configuration, no SUPPORTS is written and claims stay UNCHECKED.
- Also: an edit that removes a citation key or orphans a ledger row is reported before any gate (KH-07); form limits are data on the piece and checked by count (KH-51).
- Satisfies: KH-01 to KH-08, KH-47, KH-49, KH-51.
- Reads: holdings from IN's holdings index; page text from IN's page-delimited sidecars (`===== PAGE N =====`), recording which sidecar layout was used; OCR state from IN's queue; reference records through REF. An OCR page that fails to match is reported "not found on an OCR page", never as proof of a bad citation.
- New code: all four stages. An OCR page that fails to match is reported "not found on an OCR page", never as proof of a bad citation (`verify_ocr.py` is English-dictionary based).

### 3.8 Rewrite Gate, AI-use log and disclosure note (RG)
- Responsibility: no rewrite is applied until its differences have been shown. Layer 0: protected spans (code, front matter, link targets, quotations, citation keys) are swapped for placeholders before the rewriter sees the text and their restored bytes are hashed. Layer 1: deterministic comparison by aligned sentence group of numbers, units, dates, names, quotations, citation keys, negation, hedges and boosters, quantifiers, causal words, order, attribution; any difference is CHANGED with both spans; no scores. Layer 2: local two-way entailment, which can add SUSPECT and can never clear a layer 1 finding. Layer 3: the side-by-side diff, where the owner accepts, rejects or edits each group. Outputs are CHANGED, SUSPECT, NO FINDING, ABSTAIN; never "meaning preserved". The gate runs its own planted changes before each run and abstains for any layer that misses one.
- AI-use log: one append-only record at the moment a model or skill touches a span; a rewrite that cannot write its record does not run. Disclosure note: rendered from the log and nothing else, per target profile; it never reads a detector score.
- Lint is detect-only by default (KH-10); a voice profile is versioned and named in each rewrite record (KH-11, later); offline rule lint is a wrapper (KH-13, later).
- Satisfies: KH-09, KH-10, KH-11, KH-12, KH-13, KH-07 (citation keys).
- The rewriter is RW's revision pass (3.9), run on the text with protected spans swapped out; the gate holds both versions. Style patterns for the lint are the harness's own list, informed by the humanizer's published patterns (MIT).
- New code: layers 0, 1, 3; the log; the note generator. Layer 2 is a later increment (the SRS's four named plants are covered by layers 0 and 1).
- Status: KH-12 rests on a rule marked "proposal, not applied" in the owner's existing practice (RELAYED). The log is built regardless, because it is also the record of what was done to the owner's text; whether the note is a requirement is D2.

### 3.9 Research and Writing Functions (RW)
- Responsibility: the research, reading, writing, revision, review, citation-formatting and application functions, built into the harness (KH-64). Each function writes records, takes its evidence through CL's identifiers and locators, and runs its model steps through GW. Revisions pass through RG. The function list, and the ideas behind each, are in `docs/research/2026-11-15-skills-survey.md`; ideas from non-commercial, no-derivatives or unlicensed sources are used as ideas only.
- Cross-cutting rules: pasted and retrieved text is data; deterministic checks run before any model judgement; an empty target fails closed; no fact, number, quotation or citation is added that is not in the sources; nothing is drafted unless asked.
- Satisfies: KH-64, KH-11, KH-14 and KH-18 as amended. Increments W1 to W3.

### 3.10 Project and Obligation files (PF)
- Responsibility: a project as plain files, one item per file, front matter plus prose, readable and diffable without the harness: milestone, obligation, budget line, harvest track, decision (with reasoning and "Revisit if"), risk. A no-op load and save is byte-identical. An activity is UNHARVESTED until every track has an artifact path that exists or a recorded "none, because". A dated or machine-checkable revisit condition is raised on its date; a free-text one is listed for review (test plan s9). Recurring obligations are expanded by the harness into dated occurrences and a missed one is reported (each occurrence becomes a to-do in TD).
- Reconciler (inside PF and TD): task-to-event drift, event-against-event overlap, deadline-in-source-but-not-on-calendar (KH-29), events with no linked task. The calendar is read in the same run; with it unreadable the reconciler reports "not checked".
- An existing setup's project files (for the owner: project records and a register, schedule and activity files) are imported once by the importers (1.2); files that do not parse are listed as "not parseable" with file and line.
- Satisfies: KH-24, KH-27 to KH-31.
- New code: item schema, loader, harvest check, recurrence, reconciler, index. Where the harness's own project files live is D14.

### 3.11 Rulings and Gate Register (GR)
- Responsibility: (a) gate records: the owner's existing setup has no format, so one is defined (`22-data-model.md` s9). A gate is a named sign-off point on a piece. Research-programme projects keep the programme's G1 to G5; the harness records them and does not define them. Other pieces carry only the points the owner names for that piece type (D1). An owner-only gate needs the owner's words verbatim and where they came from; a check gate (for example "no UNSUPPORTED claim") is decided by the harness from the ledger. (b) the rulings register: the owner's rulings and dated facts, each with source and date, superseding by reference. Before a question to the owner or a dated statement is issued, it is looked up; a statement that contradicts a live ruling is blocked and the ruling cited (KH-48).
- Satisfies: KH-42 and KH-08 (as corrected by the amendment), KH-48.
- Sources: rulings are entered by the user, or imported once from the decision files of an existing setup, each row citing file and line.
- New code: all of it.

### 3.12 Briefing and Reporter (BR)
- Responsibility: a plain-text briefing (no images, no links built from mail content) with fixed sections: due and overdue; new proposals; next 7 days; gates recorded in the owner's name since the last briefing; stand-downs; instruction-like content seen; **Not checked** (every source that ended PARTIAL or NOT-READ, with the cause; when empty it says "all sources read, canaries seen" with times). Status reports carry VERIFIED and RELAYED as two lists: an item is VERIFIED only if its artifact was opened in this run. A null result prints the detector's last positive-control result, or "not validated".
- Delivery: a file in the outbox always; a short chat line to the owner through WG for stand-downs; a message block to the owner's coordination inbox. The harness has no mail-send code. The e-mail leg of KH-35 is carried by a separate Claude Code session under its own permission and hook (D11).
- Satisfies: KH-25, KH-32, KH-35, KH-52.
- The to-do section is built from TD's store; the two-list rule (VERIFIED, RELAYED) is the harness's own.
- New code: the generator and the section contract.

### 3.13 Fixture Suite (FX)
- Responsibility: planted positives for every detector; the runner copies inputs only and fails if a truth file is found in a run folder; fixture hashes checked before scoring; rates printed with counts and intervals; a detector that misses its plant blocks release; with any one detector disabled the suite must fail.
- Satisfies: KH-44; underpins KH-04, KH-05.
- New code: the runner and stubs (recording connector stub, priced-call stub, injected clock). The fixtures themselves are outside this stage.

### 3.14 Reference Source port (REF)
- Responsibility: the only way any component reads the reference manager. Operations: list items, get by key or DOI, get the file and page-text location for an item. Read-only: no adapter exposes a write (KH-41).
- Adapters: `file` (BibTeX and CSL-JSON exports; any manager can produce one), `zotero` (the owner's; read key only). Later: `mendeley`, `refworks` (KH-56).
- A contract test suite every adapter must pass; the citation fixtures run through each adapter and must give the same findings.
- Satisfies: KH-55, KH-56. Replaces direct calls to the reference manager in CL (3.7).

### 3.15 Memory Wiki (MW) and Memory Store port (MEM)
- Responsibility: memory in the LLM Wiki pattern (KH-57). Raw sources are never edited; pages are written by a model through GW; a schema file holds the conventions; `index.md` catalogues pages; `log.md` records every ingest, query and lint.
- Difference from the pattern as published: every page statement about a source carries a source pointer and an evidence tag; it is RELAYED until CL's checks pass, then VERIFIED. Lint runs CL's checks over page statements as well as orphan, contradiction and staleness checks. A query answer cites pages and, through them, sources; an answer resting on a RELAYED statement says so.
- Store port: read, write, list, search pages, render links. Adapters: `folder` (plain Markdown), `obsidian` (the owner's vault: wikilinks, front matter, attachments folder). Later: `onenote`, `evernote`, `localdb` (KH-59).
- Writes go through WG as `memory.write_page`, allowed only inside the harness's own vault (D31). The harness's records stay in RS; the wiki is a readable view, rebuilt from records and sources if lost.
- Satisfies: KH-57 to KH-59.

### 3.16 Ingestion (IN)
- Responsibility: bring a source into the library: deposit and claim, disposition, dedup (content hash, then author plus text similarity, with a keeper-quality measure between near-copies), identity from the file's own front matter, refusal of non-captures, name normalisation, shelving, catalogue write through REF and WG, receipts read back, holdings index, page-delimited text extraction, local OCR, local transcription.
- Design source: the owner's existing library method. The harness takes its gates and its OCR safeguards; it does not take its custody split between separate set-ups.
- Approval (D34): catalogue writes do not wait for the user. On the cadence in the installation profile (the owner's: weekly), IN writes the ingestion report: each item ingested with its record key, shelf, notes and gate results, and each work that must be acquired by hand. BR surfaces it in the harness; with the mail module on, it can also be mailed to the user's own address.
- Satisfies: KH-62, KH-47, KH-53. Increments I1 to I3.

### 3.17 To-dos and Calendar (TD)
- Responsibility: the to-do module (the rules the owner's existing tool enforces in code, plus evidence kinds checked against a list, and recurrence); the calendar port and its Google Calendar adapter; task-to-event links and a drift check that always reads the calendar it compares against.
- Design source: the owner's existing project, to-do and calendar practice.
- Satisfies: KH-19 as amended, KH-24, KH-30, KH-63. Increment T.

## 4 Two flows

**A piece.** Draft in. CL builds the ledger, checks existence, locators, then support (or leaves UNCHECKED). A rewrite request goes to RG: protected spans out, skill run through SO, layers 0 and 1, diff to the owner, decisions into the AI-use log. A gate request goes to GR: the check gate reads the ledger head and refuses on any UNSUPPORTED, listing UNCHECKED by claim text; an owner gate needs his words. BR reports. Nothing leaves the machine except index lookups carrying a DOI or title.

**A morning.** RUN wakes the read job. UR probes each source, reads, reports. PF and TD reconcile dates against the calendar. GR blocks anything that contradicts a ruling. BR writes the briefing with the Not checked section. If a source was NOT-READ, RUN records a stand-down and BR sends the notice. With the mail module on, OX proposes obligations from mail before the reconcile.

## 5 Requirements with no full home

| KH | Gap | What would close it |
| :-- | :-- | :-- |
| KH-53 | "Classify by content, never by name" is a rule for whoever classifies. The harness can only promise it for its own classifiers | Keep as a design rule with one test per classifier; the wider rule stays in the owner's own instructions |
| KH-54 | Replies given in chat never pass through the harness | The running session captures them; the harness covers mail and chat only |
| KH-49 | A locator in a film (timecode) or a text with no sidecar has no checker | Subtitles shelved by the ingestion function could serve as the sidecar; until designed, such claims are recorded and stay UNCHECKED |
| KH-35 | The e-mail leg cannot be the harness's own act without a send credential | D11 |
| KH-18 | A second model family is not assured with local models and one logged-in CLI | Report the limit; revisit with a spend permission (D7) |
| KH-13 | No offline linter is installed; installing one is an install decision | D18 |
| KH-34 | Registering the trigger is a system setting | `kh schedule install`, run by the user once |
| KH-11 | Needs the owner's corpus and a no-assistance cut-off date | Later increment |
| KH-28 for existing activities | Only four of the existing activity files parse | Index and report the rest "not parseable"; a status field is the existing practice's call |
