# Knowledge-work harness: build order

Status: DRAFT for the owner's review. Nothing below is built.

Increments in order. The follow-up increments (1b, 2b, 5b to 5d, 6b, 8b, B1, S1, Mb, Tb, Tc, 10b) were added on 2026-11-28 for the feature requests filed as issues #21 to #34 in the development repository (the issue text is not part of this export; each section here states what must hold); each sits after the increment it extends and points to its issue. Each ends in something testable. Tests are the `T-KH-nn` rows of `30-test-plan.md`; requirements `KH-nn` are in `10-srs.md`; component codes are from `21-architecture.md`; decisions `Dn` are in `26-open-decisions.md`; N1 is `fixtures/note-01`, MB1 is `fixtures/mailbox-01`.

The harness is a freestanding application (KH-60). It runs without the owner's existing project tree, synced folders, agent set-ups or Claude Code skills; those are sources it can import from once. Optional modules are switched on or off per installation (KH-61). The owner's build has mail triage off.

## Where the work happens

| Seat | What it can do | Increments |
| :-- | :-- | :-- |
| Cloud session on this repository (Linux, environment `knowledge-harness`: package registries, `api.crossref.org`, `api.openalex.org`, `api.zotero.org`) | Build and test anything that runs on fixtures, stubs, recordings and the public indexes. No account, no owner file | P2, 0 to 8, Z, T, I1 to I3, M, W1 to W3; follow-ups 1b, 2b, 5b to 5d, 6b, 8b, B1, S1, Mb, Tb, Tc |
| The owner's Windows machine, attended | His library, calendar, vault, local models and existing records | 9 to 12, 10b |

The code runs on both: CI runs the suite on Windows and Linux on every pull request.

## Rules that hold for every increment

- The system under test never reads a truth file. The runner copies inputs only and fails if a truth file, a labelled rewrite file or a fixture README is in a run folder.
- A detector result is printed as caught/of with its interval, never as "pass". A check that could not run prints "not checked", never "0 found".
- An increment is done when its exit test passes and the suite fails with that increment's detector switched off.
- Guards are tested against recording stubs. Nothing before increment 9 touches an account; nothing before increment 10 writes to one.
- Tests are written before the code they test. Each increment is one pull request; `main` holds only merged increments.
- Implementation works from `docs/` only. No third-party source or prompt text is copied; sources marked ideas-only in `docs/research/` give ideas and nothing else.
- Every model step goes through the gateway and runs on the smallest local model with an adequate quality record for its task (D33). Until a task has a record, its tests run on the gateway's stub.

## Group P: before any code

### P1. Design set into this repository
Done: the design set is in `docs/`.

### P2. Fixtures
- In the repository: N1 and MB1, inputs under `fixtures/<name>/input/`, labels under `fixtures/<name>/truth/`, hashes in `fixtures/HASHES.sha256`. Both are `spent` (three prototypes have run on them) and serve as regression fixtures only.
- Builds new, unseen fixtures before any detector is tuned:
  - `note-02`: right page with passage absent, a second uncited claim, a book and a chapter, a footnote style;
  - the protected-span file;
  - the project-files fixture: activities with harvest tracks, a funding call, a recurring item, a dated decision, a status claim with no artifact;
  - a synthetic holdings table and a synthetic page-text sidecar in both sidecar layouts;
  - `deposit-01`: an ingestion deposit with two byte-identical copies, two near-identical copies of different quality, one image-only PDF, one PDF with a text layer, one EPUB, one refusal page saved as a PDF, one short public-domain audio file, and a file whose name disagrees with its own front matter;
  - `todo-01`: a to-do list in the harness's line format with every field in use, one close with no evidence, one near-duplicate, one overdue gate, one task linked to a calendar event that has moved.
- Exit: every fixture file's hash is in `fixtures/HASHES.sha256` and checked by a script; a second reader has reviewed the labels of every new fixture and the review is recorded.
- Open: D30.

## Group A: cloud, on fixtures, stubs and recordings

### Increment 0. Skeleton, record store, fixture runner
- Builds: package `knowledgeharness`, Python 3.12, uv, ruff, mypy strict, pytest; CI on Windows and Linux with a secret scan; RS as a vendored copy of lab-harness `labharness.records` at a named commit (D9), with a provenance header, a drift check and a head-anchor file on top; `docs/spec/records.md` with test vectors; FX runner with truth-file isolation and fixture hash check; recording stubs; injected clock; the `kh` command shell.
- Entry: P1. D9 and D14 have reversible defaults.
- Exit: T-KH-40, T-KH-38, fault F9. The runner fails when a truth file is planted in a run folder. A store truncated at a line boundary is caught by the anchor.
- Serves: KH-40, KH-38, KH-44.

### Increment 1. Citation existence and metadata
- Builds: the Reference Source port with its contract tests and the file adapter (BibTeX, CSL-JSON); CL stage 2 reading references only through the port, with reason codes, the holdings lookup before any null, retraction fields, response cache, replay mode, one request at a time per index with back-off.
- Entry: P2. The first step records Crossref and OpenAlex responses into the fixture; every test then runs on replay. No contact address is sent (D19).
- Exit: T-KH-02 on N1 and `note-02`; T-KH-05 with fault F2; fault F10; HTTP 429 and empty-body responses end UNCHECKED with the cause; the holdings lookup finds an item planted in the synthetic holdings table before a NOT FOUND is reported. Title-match thresholds are fixed on the fixture and printed with the run.
- Serves: KH-02, KH-05, KH-06, KH-47, KH-55.

### Increment Z. Zotero adapter
- Builds: the `zotero` adapter of the Reference Source port against the Zotero Web API: reads, and the write operations the ingestion module needs (create item, attach a linked file, add to a collection, move to trash), each reachable only through WG.
- Entry: increments 1 and 7. Read responses are recorded once from a public Zotero group library, which needs no key; writes are tested against a recording stub only.
- Exit: the port contract tests pass; the citation-check fixture gives the same findings through `zotero` as through `file`; every write without a WG plan token is refused; a hard delete does not exist as an operation.
- Serves: KH-55, KH-62.

### Increment 2. Rewrite gate, layers 0, 1 and 3, with the AI-use log
- Builds: RG protected spans, alignment, deterministic comparison, the plain-text diff view, per-group decisions, the AI-use log, the gate's own canary run. No model. The disclosure note generator is behind the switch D2 sets; the log is always on.
- Entry: P2. Defaults in force until the owner rules: hedges frozen (D20), a CHANGED finding blocks (D21).
- Exit: T-KH-09; T-KH-10 on the five SRS span types, with tables and maths reported; T-KH-07; T-KH-12 log half; a rewrite that cannot write its log record does not run; stored text that differs from the last accepted version with no log record fails the run; identity rewrite gives zero findings, digit-to-word gives zero, two reordered sentences give one order finding; removing a lexicon file makes the layer abstain.
- Serves: KH-09, KH-10, KH-12, KH-07.

### Increment 5. Runtime: runs, schedule, gateway, modules
- Builds: RUN (detached start, heartbeat, markers, catch-up and skip, job table); GW (routing table, caps, ledger, the D33 routing order); the module registry and the installation profile (which modules are on, which adapters, which models, where the data root and vault are); notices to a file sink and a configurable channel.
- Entry: increment 0. D15 numbers (defaults provisional). No API route exists (D7).
- Exit: T-KH-33, T-KH-34, T-KH-36, T-KH-17, T-KH-39, T-KH-35 to a file sink, each on Windows and Linux. With two stub local models of different sizes and a stub CLI, a task with an adequate record on the small model never reaches the large one or the CLI, and each escalation is recorded with its reason. A module switched off exposes no command and no scheduled job; switching it on needs no code change.
- Serves: KH-33 to KH-36, KH-17, KH-39, KH-43, KH-61.

### Increment 6. Projects: scaffold, records, rulings, gates
- Builds: PF item schema and round-trip loader; the project scaffold (a new project gets its record, decisions file, sources list, bibliography, task list and draft file, from one template, with the register regenerated from the records); the project register; harvest check, dated revisit, recurrence, deadline-against-calendar; GR rulings register and owner gates; BR status report with two lists; the standup and weekly review reports.
- Entry: increment 0; the project-files fixture. D1 for the gate names (provisional until answered).
- Exit: T-KH-27 to T-KH-32, T-KH-42; a scaffolded project has every file the template names and appears in the register; a register edited by hand is reported, not overwritten; a planted superseded deadline is blocked from a report and the live ruling cited.
- Serves: KH-27 to KH-32, KH-42, KH-48, KH-63.

### Increment 7. Write Gate and reader, on stubs
- Builds: WG allowlist by exact operation name, plan / token / confirm, refusal log, owned-events ledger, per-run write cap, reconciliation job; a pinned manifest of each connector's operations, checked at start; UR's port, probe, completeness checks, read receipts and the briefing with its Not checked section, for calendar, to-dos and the wiki. Mail sits behind the mail module's switch and is not built here.
- Entry: increment 0.
- Exit: T-KH-23 as amended, including one invented operation name; T-KH-37, T-KH-41 as amended (a reference-manager write without a plan token refused); T-KH-26, T-KH-25, T-KH-45 for the sources the owner's build has; a token whose scopes are wider than the profile allows makes the run refuse to start; a changed connector manifest makes the run refuse to start.
- Serves: KH-23, KH-26, KH-25, KH-45, KH-37, KH-41.

### Increment T. To-dos and calendar
- Builds: the to-do module with the rules an existing to-do tool enforces in code (line format and identifiers, a due date or an explicit "undated" on every open task, evidence and closer on every close, owner-only edits, one task per source, near-duplicate refusal, gate cascades and follow-ups, a lock, atomic writes, an automatic history), plus evidence kinds checked against a list; recurrence; the calendar port with a Google Calendar adapter (reads, and create / update / delete-own through WG), recorded; task-to-event links and a drift check that always reads the calendar it compares against; an importer for the owner's existing to-do files, tested on `todo-01`.
- Entry: increments 6 and 7; `todo-01`.
- Exit: every planted fault in `todo-01` is reported; importing `todo-01` and exporting it unchanged is byte-identical; a drift check run with the calendar unreadable reports "not checked"; a calendar write without a plan token is refused; an event with attendees cannot be created.
- Serves: KH-19 as amended, KH-24, KH-30, KH-63.

### Increment 4. Claim ledger, locator check, support pre-checks, the check gate
- Builds: CL stages 1 and 3, the per-piece ledger, orphan detection, form-limit counts, the deterministic pre-checks of stage 4 (numbers, names, strength and scope words), GR's check gate. The locator looks in both sidecar layouts and records which it used.
- Entry: increment 1. D24 (defaults provisional). The synthetic sidecar from P2.
- Exit: T-KH-01; T-KH-03 on the synthetic sidecar; T-KH-08; a passage containing text addressed to the checker is treated as data.
- Serves: KH-01, KH-03, KH-07, KH-08, KH-49, KH-51.

### Increment I1. Ingestion: deposit, dedup, identity, catalogue, shelving
- Builds: IN's deposit folder and claim record; disposition classes; dedup by content hash and by author plus text similarity, with a keeper-quality measure between near-copies; identity from the file's own front matter, with UNVERIFIABLE as a result; refusal of refusal pages, script-gate stubs and empty files; name normalisation; shelving into the sources tree; the catalogue write through Z and WG, without waiting for approval (D34); the ingestion report on the profile's cadence, listing each item ingested with its record, shelf, notes and gate results, and each work to acquire by hand, surfaced through BR; receipts read back from the reference manager; the holdings index; text and figure extraction from PDFs with a text layer into the page-delimited sidecar.
- Entry: increments 1, Z and 7; `deposit-01`.
- Exit: on `deposit-01` the byte-identical copy and the lower-quality near-copy are caught, the refusal page is refused, the misnamed file is caught by its front matter, the image-only PDF is queued for OCR, every shelved file has a receipt that matches the reference manager's recorded state; the ingestion report for the period lists every shelved item and the planted hand-acquisition item, and runs on its cadence under the injected clock; extraction writes `===== PAGE N =====` delimiters whose count equals the page count.
- Serves: KH-62, KH-47, KH-53.

### Increment I2. Local OCR
- Builds: OCR of image-only pages with Tesseract and pypdfium2 (PDFium); orientation chosen by word score; non-Latin scripts OCR'd as they lie; a text-based quality verdict per page (LOW and GARBLED kept apart), column-collapse detection, a second segmentation pass only on suspect pages; resumable by page with a time budget; never in place; page-delimited sidecar; the OCR queue.
- Entry: increment I1. Tesseract installed from the system package manager.
- Exit: on the image-only fixture PDF the sidecar's page count matches the file and every page has a verdict; a page planted upside down is turned and read; a planted two-column page is caught as collapsed; a run stopped by its budget resumes and gives the same sidecar as an uninterrupted run.
- Serves: KH-62.

### Increment I3. Transcription
- Builds: audio and video intake (audio extracted from video), local transcription with a Whisper-family model through GW, a time-coded transcript stored beside the source as its sidecar, a record in the reference manager for the recording, and a word-level spot check against a known passage.
- Entry: increment I1. A small transcription model reachable for download, or placed in the repository's model cache by the owner; the full model runs on the owner's machine (increment 11).
- Exit: on the fixture audio, the transcript's text matches its known script at a stated word error rate with the count shown; timecodes are monotonic; a corrupt audio file ends "not transcribed" with the cause.
- Serves: KH-62, KH-49 (timecode locators).

### Increment M. Memory wiki
- Builds: the Memory Store port with contract tests; the `folder` and `obsidian` adapters; MW's ingest, query and lint, with model steps through GW split into narrow single-shot tasks; the schema file, `index.md` and `log.md`; each page statement as an atom anchored to a source passage with an evidence tag; exact-match checking of quotations; lint running CL's checks plus orphan, near-duplicate, contradiction, dead-link and staleness checks; a local full-text search over pages; `memory.write_page` through WG into the harness's own vault (D31).
- Entry: increments 4, 5 and 7. A fixture vault (raw sources, a few pages in Obsidian format, one planted unsupported statement, one dropped hedge, one near-duplicate page, one orphan, one dead link, one contradiction) built here and reviewed by a second reader.
- Exit: the port contract tests pass on both adapters; lint reports every plant in the fixture vault; a write outside the harness's vault is refused and logged; raw sources are byte-identical after ingest; deleting the wiki and rebuilding it from records and sources gives the same page set; a query answer resting on an unchecked statement says so.
- Serves: KH-57, KH-58.

### Increment W1. Research and reading functions
- Builds, each as a harness function with its records and its model steps through GW: question sharpening ending in a written question, scope and contribution; reading status per source; passage capture with evidence identifiers, locator, edition and translation; the primary-source reading card keeping observation apart from interpretation; close reading of text, image and film with line or timecode; translation-aware reading with a stable term table; comparison across sources; literature map and evaluative annotated bibliography from sources already read; historiography and concept lineage; the notes graph.
- Entry: increments 4, 5 and M. The function list and the ideas behind each are in `docs/research/2026-11-15-skills-survey.md`; ideas-only sources give ideas and nothing else.
- Exit: each function has a fixture and a test that fails when its output cites a passage not in the fixture's sources, drops its locator, or presents interpretation as observation.
- Serves: KH-64.

### Increment W2. Writing and revision functions
- Builds: argument plan with claims bound to evidence identifiers before prose; source-to-section map with word targets; drafting support that does not draft unless asked; revision in ordered passes (foundation, structure, paragraph, sentence) with each pass through the rewrite gate; deterministic argument and style lint; voice preservation from the owner's own corpus (KH-11); blind reading against the text's own promises; abstracts.
- Entry: increments 2 and W1.
- Exit: every revision pass leaves the rewrite gate's planted changes caught; the style lint catches each planted pattern in its fixture; the argument plan refuses a claim with no bound evidence.
- Serves: KH-64, KH-09, KH-11.

### Increment W3. Review, citation formatting, applications
- Builds: the simulated review panel, every critique quoting a passage; clean-room self-review; the response-to-reviews tracker and its coverage audit; the submission gate; Chicago notes-bibliography by default and other styles from CSL files; call intake into a requirements ledger; application drafting with consistency across documents; a mock panel against stated criteria; the call and deadline watch feeding the to-do module.
- Entry: increments T and W2.
- Exit: a critique that quotes text not in the draft is refused; the coverage audit reports a planted unanswered reviewer point; formatted notes match CSL reference output for the fixture bibliography; a call's word limit and deadline reach the requirements ledger and the to-do list.
- Serves: KH-64, KH-51.

### Increment 8. Support judgement, in shadow
- Builds: CL stage 4's judge call through GW, verbatim-sentence check, combination rule, calibration run and its report header. Every verdict is written `shadow` and changes no claim's status.
- Entry: a calibration set of at least 40 labelled claim-passage pairs from the owner's field, a quarter labelled twice (D13); D3. Without the set, nothing here is built.
- Exit: T-KH-04 with the threshold fixed on a development half and rates printed from the held-out half; fault F8; T-KH-43; a calibration older than the current configuration writes no SUPPORTS.
- Leaving shadow is a separate, later step: the larger set and the owner's word.
- Serves: KH-04, KH-05, KH-43.

### Follow-up increments (feature requests, issues #21 to #34)

Each follow-up extends an increment that is already built or has a branch. The issue is the specification; this section says where it sits, what must hold at the end, and what waits on the owner. Where a decision `Dn` is open, its "If no answer" default in `26-open-decisions.md` is what is built.

### Increment 1b. Citation lookup ladder (issue #24)
- Builds: a deterministic parse of a free-text reference (DOI, arXiv id, ISBN, URL, year, title, first-author surname, venue); a lookup ladder that records every source tried (DOI, arXiv id, then title search across independent services in turn); per-service spacing, back-off with jitter on 429 and 5xx, and a per-run circuit breaker that says when it skipped a service; comparison on normalised title, year within one, first-author surname and venue; the verdicts `found`, `found_with_differences`, `mismatch`, `not_found`, `cannot_tell`, each with its evidence; a whole-bibliography run that resumes, keeps one record per reference and ends in a plain-words report. CL stage 2 and the Reference Source port are unchanged.
- Entry: increment 1 merged. D35 (default: Crossref and OpenAlex only). Every lookup is recorded once, then tested on replay.
- Exit: a DOI hit is `found`; a real DOI that resolves to a different title is `mismatch`; a title found on the second service after the first returns 429 is `found`, with both attempts recorded; every service down gives `cannot_tell`; nothing close on two answering services gives `not_found`, and with only one service answering gives `cannot_tell`, never `not_found`; a wrong year gives `found_with_differences` naming the year; diacritics and subtitle variants are `found`; the breaker trips after repeated 429s and the report says so; a repeated reference makes no second request. Counts are printed with abstentions apart.
- Serves: KH-69, KH-02, KH-05.

### Increment 2b. Rewrite gate: meaning-preservation check (issue #23)
- Builds: the deterministic pre-checks widened to the issue's list (numbers and units, years and dates, percentages, proper names, negations, hedges and modal words, quantifiers, citations and quotation marks present on one side only), each reported as a specific difference with both spans; a model step through GW that aligns original and rewrite unit by unit and asks in both directions, answering `same`, `changed`, `added`, `dropped` or `cannot_tell` with a quoted span; the verdicts `pass`, `flag` and `cannot_tell`. It is a separate prompt from the claim-support check and never edits either text. This is the model step the "Later" list calls rewrite gate layer 2; it is scheduled here because the issue asks for it.
- Entry: increments 2 and 5. Until a task has a quality record (D33), tests run on the gateway's stub.
- Exit: on the stub, a changed number, a flipped negation, a dropped hedge, an added sentence and a dropped sentence are each `flag` with the right reason; a faithful paraphrase is `pass`; a stub that returns nothing or garbage (F8) gives `cannot_tell`; with the model switched off the pre-checks alone catch a changed year; neither input file is changed (hash). T-KH-09 is scored again with the model step on, caught/of with faithful false alarms apart. The MENLI planted-error run belongs to B1.
- Serves: KH-68, KH-09.

### Increment 5b. Soft cache (issue #26)
- Builds: one cache helper for every model call and outside lookup: key from the function name and a hash of its inputs, or of a file's content for results derived from a file; namespaces (model answers, feed fetches, metadata lookups, calendar reads), each with its own time-to-live; fail-open, so a cache fault runs the call uncached and the run notes it; a malformed or failed model answer is never stored; a switch for all caching and one for model caching only; a stats line and a clear command per namespace. Increment 1's response cache and replay mode are left as they are; the replay mode stays what tests use.
- Entry: increment 5.
- Exit: a hit and a miss are told apart; with the cache directory unwritable the call runs uncached and the run records it; a malformed answer is not stored; both switches turn the stated caching off; a file key changes when the file's content changes; a clear command empties one namespace and no other.
- Serves: KH-71.

### Increment 5c. Reaching the user: alert, ask, notice (issue #29)
- Builds: one tool every job uses to reach the user, with three kinds (alert, ask, notice); a dedupe key so the same message goes out once a day at most; an ask carries an id, a poller reads the user's answers from the channel's inbox and records each against its id, and open asks appear in the briefing until closed; channels are pluggable, each behind its own shadow switch and with a daily cap; messages are written to stand alone (what it is, what turns on it, what happens if nothing is done); outbound is to the user only. The file mailbox is the one channel built here; the chat channel is Group D and mail is the mail module.
- Entry: increment 5. The notices of increment 5 (KH-35) become the first user of this tool.
- Exit: the same message twice in a day is sent once; a channel at its daily cap sends no more and says so; a channel in shadow writes nothing outward; an answer in the inbox closes its ask and the briefing stops listing it; a channel that fails does not stop the others; a message addressed to anyone but the user is refused and logged.
- Serves: KH-74, KH-35.

### Increment 5d. Batch model steps degrade per item (issue #34)
- Builds: the rule for any batch job that classifies items with a model: after its retries, an item with a malformed answer is kept as a headline marked "not classified", routed nowhere and not cached, and the run goes on and reports the count; a model that cannot be reached is a different failure and stops the run; text inside a fetched item that addresses the model is flagged in the rendered output and never followed; the date on the output is the user's local date (D15), not UTC. Built and tested on a stub classifier; the digest it came from is D42.
- Entry: increments 5 and 5b.
- Exit: one malformed answer in a batch downgrades that item only and the count is reported; all answers malformed ends the run complete, every item listed as "not classified"; the model down stops the run with the cause; an instruction planted in an item is flagged and no action follows it; a run at 20:45 in a zone behind UTC carries that local day's date.
- Serves: KH-79, KH-22 (the same rule for fetched text), KH-05.

### Increment 6b. Responsibility areas (issue #30)
- Builds: one list of areas defined once in the installation profile (D38) and used wherever items are categorised; the `area` tag on tasks, with a read-only filter where `service` also matches `service-*`; the area field on the task-to-event link and the calendar port's event record, with an older record without it still read and an empty or unknown area a warning; the project register scanning several roots, each with a default area, a project record's optional AREA row overriding it (several values allowed), and counts per area at the top; rulings recorded as rules, each citing its source. The area field is added to `22-data-model.md` by this increment. The parts for idea cards and intake routing wait on D42.
- Entry: increments 6 and T. D38.
- Exit: an unknown area is warned on read and refused on write; a record without an area reads exactly as before; a project's AREA row overrides its root's default; the register's report names every area, including one with a count of zero; the `service` filter matches `service-chair` and `service`.
- Serves: KH-75.

### Increment 8b. Support judge: whole passage and a cannot-tell answer (issues #21, #22)
- Builds: in the judge call of increment 8, a passage up to about 6,000 characters goes whole; a longer one is split at sentence ends into labelled chunks of no more than that, nothing dropped, a sentence longer than a chunk hard cut; the join rule over chunks in the order `supports`, `contradicts`, `cannot_tell`, `does_not_address`; a failed chunk never counts as `does_not_address`, and if no chunk was decisive and one failed the answer is unknown; the fourth answer `cannot_tell` for a passage on the topic that is insufficient or ambiguous; a `cannot_tell` item reaches the user as a question and never counts as a pass or a failure; report counts with abstentions apart (caught, missed, false alarms, cannot tell, not checked).
- Entry: increment 8 merged. If increment 8 as merged already does any of this, only the missing tests are added.
- Exit, on the stub model: a passage under the limit goes whole; evidence planted at character 2,000 reaches the model; a long passage is split with every character present in some chunk; each branch of the join rule gives its answer; a failed chunk is not `does_not_address`; a failed chunk does not hide a supporting one; each label reaches its own line of the report and its own exit code; `cannot_tell` never passes the check gate; the scorer keeps abstentions out of both numerator and denominator and prints them. Every verdict stays `shadow` as in increment 8.
- Serves: KH-66, KH-67, KH-04.

### Increment B1. Benchmark runners (issue #25)
- Builds: runners that put fixed samples through the harness's own checks (claim support, meaning preservation, citation existence); fixed-seed stratified samples written to files, so two harnesses score identical items; four made-up positive controls per run, a run whose controls fail being void; one JSON line per item, done items skipped on resume; a meta record per run (machine, start and end, hashes of the files under test, the name of the model that actually answered, not its configured alias); a summary with a confusion table, counts before rates, abstentions apart and the interval; per item, whether the evidence lay inside the first 1,500 characters.
- Entry: increments 5, 1b, 2b and 8b. D36 (default: synthetic samples only).
- Exit: on the synthetic samples, regenerating a sample from its seed gives a byte-identical file; a model stub that always answers nothing makes the run void by its controls, not 100% abstention; a run stopped half way and resumed gives the same result file as an uninterrupted run, with no done item sent again; the meta record names the stub that answered; the summary prints counts before rates and abstentions apart. Real published sets are run on the owner's models in increment 11.
- Serves: KH-70, KH-43.

### Increment S1. Semantic search over the library (issue #27)
- Builds: chunking of each document that has text, embedding through GW, vectors stored behind a port with the document id, shelf, page and line (D37); search by words, by meaning and hybrid, with a shelf filter and machine-readable output; an incremental index job with a wall-clock budget that indexes what fits, records where it stopped and resumes; coverage reported on every search (N of M documents indexed, the rest not covered); documents with no text layer counted as needing OCR, not as indexed; after each run, the index's memory against its cap, with an alert once a day at 80% through increment 5c; a half-precision or quantised vector option.
- Entry: increments I1, M and 5c. D37. The cloud tests use a deterministic stub embedder.
- Exit: a partially built index says on every search how many documents it covers; a stopped run resumes and ends with the same index as an uninterrupted run; unreadable and image-only documents are counted apart, the latter as needing OCR; the memory report at 20% of the cap sends nothing, at 90% sends one alert a day, and with no cap states the size only; hybrid search returns both a document found only by its words and one found only by its meaning.
- Serves: KH-72.

### Increment Mb. Long-term memory store (issue #28)
- Builds: the commands remember (with a kind), recall by meaning, list, forget and rebuild; the record of truth is an append-only plain file of records, and the vector index is derived from it and can be rebuilt at any time; forget marks a record and never erases its line; recall returns each memory's source and date. This store holds facts, decisions, preferences and lessons; it is not the wiki of increment M.
- Entry: increments M and S1. D37.
- Exit: after deleting the index, rebuild gives the same recall results; forgetting a record hides it from recall and list while its line is still in the file; a kind outside the allowed list is refused; every recall result carries its source and date; an edit to an earlier line of the file is caught by the record chain.
- Serves: KH-73.

### Increment Tb. Calendar area line and bulk edit (issue #31)
- Builds: new events carry an `Area: <value>` line in the description and no category tag in the title; a bulk-edit tool that is a dry run by default, whose apply patches only title and description, sends no notifications, patches a repeating event once on its master, writes an undo file before the first write and has an undo mode, all through WG; the area is taken from the linked task or event link where one exists, otherwise from a stated mapping, otherwise the event is left alone and listed; a re-sort by content through GW with one question per distinct title and the answer `sure: yes|no`, the sure answers forming a saved plan that can be applied later without asking the model again, the unsure ones listed and never applied.
- Entry: increments T and 6b. D39. Built against the recording stub; the first live use is in increment 10.
- Exit: a second run changes nothing; undo restores every patched event; an unlinked event takes the stated mapping, and one with no mapping is listed and untouched; in shadow mode nothing is written; a saved plan applies with no model call; an unsure answer is never applied; a bulk apply without a WG plan token is refused, and one past the per-run write cap stops at the cap and says how many remain.
- Serves: KH-76, KH-23.

### Increment Tc. Past-event questions (issue #32)
- Builds: to-do items with their own date and end-date fields, dates never read from a title; the question "did this happen?" asked only when the item is an event, its end has passed, it is still open and its state shows the user registered or planned to attend; a closed attend-type task that names the item, or matches title and date under a conservative rule, counts as the answer and is written back to the item's log, while a doubtful or conflicting match is still asked; a cancelled task means the event did not happen for the user; an edit verb for an item's title and dates; a check that lists registered events with no item record.
- Entry: increment T.
- Exit: one test per rule above; a date range is handled; an event that ends tomorrow is not asked about; a date in a title is not used; a conflicting match is asked, not assumed.
- Serves: KH-77, KH-63.

### Increment 10b. Attended events into the annual-review lines and the CV (issue #33), owner's machine
- Builds: a sync that gives each item logged attended or completed in the review year and not yet in a ledger a line in the house format under the right section of the year's line-items file, a missing fact marked for checking; a CV step that never modifies the existing document but copies the newest to a new dated file and inserts entries in the right section, cloning the paragraph and run properties of a sibling entry at the position the section's order requires, only for entries with no missing fact, and telling the user the one fact each of the others needs; after writing, assertions that the document has the same parts, every part but the body is byte-identical, the body parses, the paragraph count rose by exactly the inserted count and every earlier paragraph is unchanged and in order, and on failure the copy is marked failed and nothing replaces the last good file; a locked past year is refused; contact details in the document are never printed or logged; export to PDF when a word processor is present, and a statement when it is not.
- Entry: increments 6b and 10. D40. The tests use a synthetic `.docx` built here; the owner's document is never a fixture.
- Exit: a second run adds nothing; an entry with a missing fact appears in the line-items file and not in the CV; the source document's hash is unchanged after a run; each assertion trips on a deliberately corrupted insert and leaves the last good file in place; a locked year is refused; a planted contact string never appears in output or logs.
- Serves: KH-78.

**Checkpoint after Group A.** The charter's success test runs in full on fixtures. T-KH-44 runs over everything built. The suite passes on Windows on the owner's machine, not only in CI.

## Group B: the owner's installation, read-only (his machine, attended)

### Increment 9. Install and import
- Builds: the owner's installation profile (mail module off); the Zotero adapter on his library with a read-only key (D32); the Google Calendar adapter on his calendars with a dedicated read client (D6); the harness's own Obsidian vault (D31); the importers, run once each, from his existing records: to-do lists, project records and register, source holdings index and page-text sidecars, the OCR queue.
- Entry:
  1. D6, and D10 (one canary event on each calendar that matters).
  2. The harness's vault created where the owner wants it; a read-only Zotero key on his machine.
  3. One attended probe per source.
- Exit: live, attended, once per source: the canary is found; hidden once on purpose, the source reports NOT-READ; token scopes read back. Every imported file round-trips, and every import reports counts of what it took and what it could not parse. The recording layer shows zero write calls. T-KH-03 on the five N1 sources once they are in his library with page text.
- Serves: KH-45, KH-26, KH-25, KH-47, KH-55, KH-58, KH-60.

## Group C: gated writes and the owner's models (his machine, attended)

### Increment 10. First live writes
- Entry: D16, D22.
- Exit, live and attended, one of each: create a test event, update it, delete it; add and close one to-do with evidence; catalogue one deposit into Zotero and read the receipt back; write one wiki page in the harness's vault. Then one live refusal per class. Then, on the test calendar, one bulk edit of event descriptions through increment Tb: dry run, apply, undo, and a second run that changes nothing (issue #31, D39).
- Serves: KH-23, KH-19, KH-52, KH-58, KH-62.

Increment 10b (attended events into the annual-review lines and the CV, issue #33) also runs here, after increment 10; its section is with the follow-up increments above.

### Increment 11. Quality records on the owner's local models
- Builds: for every task type the gateway routes (extraction, wiki ingest, reading functions, revision passes, review, transcription, the support judge in shadow), a quality run on each of the owner's local models, smallest first, recorded per task; the routing table set from the records (D33). The benchmark runs of increment B1 on each local model with the owner's sample files (issue #25, D36); the embedding model for increment S1 and its nightly index job (issue #27, D37).
- Entry: the owner's local models available to the harness; D7.
- Exit: every task type has a record or is listed as "no local model adequate", with the counts behind each verdict.
- Serves: KH-43, D33.

### Increment 12. Acceptance on one real piece
- Entry: D4; its sources in the library with page text; Group A green.
- Exit: the owner reads the claim ledger and the rewrite diff for that piece and says whether they caught what he would have caught.

## Side tracks (not on the path; none blocks an increment)

| Item | When | Note |
| :-- | :-- | :-- |
| Pixel-based document search trial (issue 3) | Before increment I2 | Bears on scanned sources. Runs on the owner's machine |
| OpenWorker from source, compared with the survey entry in `docs/SURVEY_1_agent_harnesses.md` (issue 4) | Before increment 5 | Bears on the run supervisor. Needs an attended install |
| Seven agent-memory projects ranked (issue 5) | Before increment M | Ranked against KH-57 and KH-58, with the implementations in `docs/research/2026-11-15-llm-wiki.md` |
| Two parked idea notes (ten skills of agent engineering; an agent-vision toolkit) (D27) | After Group A | |
| Kanban board as the project board | Any time | An owner instruction |
| Read SPIRE in full, ideas only | Before increment 4 | Nearest prior work; bears on what a claim is (D24). |
| SHARE models (3.9B and 14B) | Before increment 11 | Candidate local models; non-commercial licence |

## Group D: optional and expansion modules (after increment 12)

Built only once the harness runs for the owner. Each adapter passes its port's contract tests and adds nothing to the port. Each module is off until a user switches it on.

| Module | Kind | Note |
| :-- | :-- | :-- |
| Mail triage | optional module | Reading mail, obligation extraction (fixture MB1, `mailbox-02`), mail-derived proposals, labels and archive. Off in the owner's build. Optionally mails harness reports (the ingestion report among them) to the user's own address. D6, D17, D23, D28 and the mail half of D16 belong to it. KH-20 to KH-22, KH-54, KH-65 |
| Chat notifications | optional module | A message to the user's own chat for stand-downs. KH-46. Also the phone channel of increment 5c: alerts, questions with ids, notices, and the user's answers read back (issue #29, KH-74, D41) |
| Mendeley | Reference Source adapter | KH-56 |
| RefWorks | Reference Source adapter | KH-56 |
| OneNote | Memory Store adapter | KH-59 |
| Evernote | Memory Store adapter | KH-59 |
| Local database | Memory Store adapter | KH-59 |

## Later (not scheduled)

Rewrite gate layer 2 (its model step is scheduled as 2b, issue #23); offline rule lint (KH-13, D18); multi-family review (KH-18); MCP server face for `kh`.

## What each increment waits on

| Increment | Seat | Waits on the owner | Can start |
| :-- | :-- | :-- | :-- |
| P2 | cloud | D30 | now |
| 0 | cloud | none | now |
| 1 | cloud | none | after 0, P2 |
| Z | cloud | none | after 1, 7 |
| 2 | cloud | none (D2, D20, D21 have defaults) | after 0, P2 |
| 5 | cloud | D15 | after 0 |
| 6 | cloud | D1 | after 0, P2 |
| 7 | cloud | none | after 0 |
| T | cloud | none | after 6, 7 |
| 4 | cloud | D24 | after 1 |
| I1 | cloud | none | after 1, Z, 7 |
| I2 | cloud | none | after I1 |
| I3 | cloud | none | after I1 |
| M | cloud | none | after 4, 5, 7 |
| W1 | cloud | none | after 4, 5, M |
| W2 | cloud | none | after 2, W1 |
| W3 | cloud | none | after T, W2 |
| 8 | cloud | D3, D13, D7 | after 4 and the labelled set |
| 1b | cloud | D35 (default: Crossref and OpenAlex only) | after 1 |
| 2b | cloud | none | after 2, 5 |
| 5b | cloud | none | after 5 |
| 5c | cloud | none (D41 concerns the chat channel in Group D) | after 5 |
| 5d | cloud | D42 (the digest itself) | after 5, 5b |
| 6b | cloud | D38 | after 6, T |
| 8b | cloud | none (D3, D13, D7 as for 8) | after 8 |
| B1 | cloud | D36 (default: synthetic samples only) | after 5, 1b, 2b, 8b |
| S1 | cloud | D37 | after I1, M, 5c |
| Mb | cloud | D37 | after M, S1 |
| Tb | cloud | D39 | after T, 6b |
| Tc | cloud | none | after T |
| 9 | owner's machine | D6, D10 | after Group A |
| 10 | owner's machine | D16, D22 | after 9 |
| 10b | owner's machine | D40 | after 6b, 10 |
| 11 | owner's machine | D7 | after 9 |
| 12 | owner's machine | D4 | after 10, 11 |
| Group D | cloud | which modules, in what order | after 12 |
