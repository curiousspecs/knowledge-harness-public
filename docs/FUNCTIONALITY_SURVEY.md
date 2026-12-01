# Knowledge-work harness: functionality survey (compiled 2026-11-06)

What this is: the list of functions a knowledge-work harness would need, built from six parallel web surveys (about 135 entries, roughly 120 distinct projects; files `SURVEY_1` to `SURVEY_6` in this folder) plus the owner's existing tools. It is the input to Stage 2 requirements, not the requirements.

## How far to trust it
- Six research subagents read project pages through a summarising fetch tool. Nothing was installed or run. "Read" means a summary of the page, not source code. I have not re-read any entry myself.
- Calibration check I ran: one claim, that ARS is CC BY-NC 4.0, matches the LICENSE file in the ARS plugin as installed when the survey was made (VERIFIED locally; installed version 3.23.0, the agent's README reading was 3.24.2). One check does not validate the rest.
- Most release dates are missing (GitHub pages showed none; some API calls were rate-limited). "Pushed" dates are a weak proxy for being maintained.
- A "none found" below is a weak null from searches and README summaries. The agents did not run a positive control on their search method, so none of these nulls is established.
- Tags in the register: S1..S6 = which survey; est = already in the owner's existing setup (listed, not run); R = reuse, A = adapt, B = build.

## Function register
Part 1. Runtime (unattended operation)
| ID | Function | Seen elsewhere | Existing | Verdict |
| :-- | :-- | :-- | :-- | :-- |
| F01 | Scheduler that persists across restarts and runs missed jobs within a cutoff | APScheduler 3.x (S6), Cline `schedule create` (S1), Goose recipes (S1), OpenWorker automations (S1); Cowork missed-run behaviour undocumented (S1) | a scheduler and watcher (est) | A: APScheduler or Task Scheduler; copy the missed-run cutoff idea |
| F02 | Durable multi-step runs that resume at the last completed step | DBOS, Temporal, Restate, Hatchet (S6, none verified on Windows; DBOS needs Postgres) | resumable experiment drivers (est) | B thin: step files + status; DBOS undecided |
| F03 | Detached launch, progress file, DONE/STOP markers, heartbeat that readers age-check | none seen as a feature | lab-harness charter goal 2, its heartbeat rule (est) | B (shared with lab-harness) |
| F04 | Inbox/queue as plain files, append-only, marked on drain | none seen | file-based request channels (est) | R (est) |
| F05 | Same-day surfacing of a stand-down (login expired, watcher paused) | none seen | R5 in lab-harness risk register | B |
| F06 | Cost caps, spend ledger incl. probes, hard stop | **0 of 18 harnesses** (S1); Claude Agent SDK has only max_turns | an existing spend ledger (est) | B |
| F07 | Local-model support (Ollama / OpenAI-compatible) | OpenWork, OpenWorker, Goose, Khoj, Open Cowork, others (S1); Graphiti, mem0 (S6); PaperQA2 warns 7B models perform poorly (S2); RefChecker deep check needs a web-search cloud LLM (S2) | Ollama on the owner's machines | R, but test quality per task |
Part 2. Safety, gates and containment

| ID | Function | Seen elsewhere | Existing | Verdict |
| :-- | :-- | :-- | :-- | :-- |
| F08 | Approval gate that pauses a run without holding a worker; auto-approve only through a reviewer with a circuit breaker; some actions always human | OpenWorker (V), Windmill waitForApproval (V), Cline Act mode, Magentic-UI (S1, S6) | G1/G4 gates, sign-off rule | A: copy OpenWorker's pattern |
| F09 | Server-side read-only mode for mail/calendar | workspace-mcp `--read-only`, Softeria `--read-only` (S3) | per-set-up mail-read permissions (read-only for headless) | R, after reading what the flag blocks (agent could not tell) |
| F10 | Tool allow/deny lists, destructive tools disabled by default | workspace-mcp `--disabled-tools`; Vikunja fork delete off; mcp-obsidian exposes delete_file (S3, S5) | stated rules, hooks | A: wrap every MCP server; disable delete |
| F11 | Permission hook that can deny a tool call | Claude Agent SDK PreToolUse (S1) | permission and git-scope hooks (est) | R (est) |
| F12 | Treat inbound mail as untrusted: strip hidden HTML/Unicode, warn on network-capable tools | imap-mcp (bcrisp4), workspace-mcp docs, OpenClaw (S3) | none known | B (sanitiser) |
| F13 | Secrets in the OS credential store | keyring (S6), Softeria AES-256-GCM cache (S3) | key files under ~/.config (est) | A |
| F14 | Path confinement / sandbox on Windows | Open Cowork Path Guard + WSL2 sandbox, OpenWorker hidden local account (S1); Windows Sandbox unavailable on Home (S6) | a kit builder (lab-harness plan) | A; the owner's machine is Windows Home |
| F15 | Skill/plugin supply-chain controls: pin to commit SHA in a local reviewed store, read every bundled script, scanner as first pass only, disableSkillShellExecution, review allowed-tools | S5 (ClawHub malicious skills; Snyk 13.4% critical issues; Datadog dynamic-context finding; all vendor/secondary figures) | skills installed from marketplaces (est) | B: a vetting + pinning step; no off-the-shelf harness feature seen |
| F16 | Zotero writes only by one custodian; library custody by the ingestion function | zotero-mcp write authorisation step; llm-for-zotero confirm + undo (S2) | an existing write permission (est) | R (est) |
Part 3. Provenance and audit

| ID | Function | Seen elsewhere | Existing | Verdict |
| :-- | :-- | :-- | :-- | :-- |
| F17 | Append-only audit log of every tool call with its approval source (auto / user / denied) | OpenWorker (V) | request files and a census (est) | A |
| F18 | Provenance file linking each artifact to the run that made it | Open Science Desktop `.openscience/provenance.jsonl`; headless mode writes none (S1) | evidence tags, lab-repo runs (est) | A |
| F19 | Hash-chained / tamper-evident log | none found (S6 did not search) | freeze hashes (est) | B thin |
| F20 | Export of a run's provenance to a standard | `prov` (W3C PROV), `rocrate` (S6) | none | R as one-way exporter, later |
| F21 | Environment/search log kept append-only | academic-writing-skill sweep log, ASReview labels, ARS repro lock (documentation not replay) (S2) | a request log (est) | A |
| F22 | AI-use log + disclosure statement generator | **none found** (S2, S5); ICMJE rules read only secondarily | ARS disclosure mode (est, unopened) | B, check ARS first |
Part 4. Research and review

| ID | Function | Seen elsewhere | Existing | Verdict |
| :-- | :-- | :-- | :-- | :-- |
| F23 | Literature search over scholarly APIs (OpenAlex, Semantic Scholar, Crossref, arXiv, PubMed) | ARS, PaperQA2, LDR, academic-writing-skill, llm-for-zotero, arxiv-mcp (S2, S5) | ARS, deep-research skills (est) | R |
| F24 | Screening with PRISMA counts, human decides | ASReview; ARS SR-Screener (S2) | sr-screener (est) | R |
| F25 | Source-grounded Q&A, answers only from retrieved passages | PaperQA2 (V), Open Notebook, llm-for-zotero (S2) | second-brain-lookup (est) | R / A |
| F26 | Deep-research report generation | GPT-Researcher, LDR, ARS; STORM stale; Open Deep Research archived (S2) | deep-research skills (est) | R; none claims verified citations |
| F27 | Simulated peer review, rebuttal audit | ARS 7-agent panel; ai-peer-review-skill (single model family, uncalibrated) (S2) | academic-paper-reviewer (est) | R; add cross-model diversity (B) |
| F28 | Retraction check | PaperQA2, zotero-mcp via Scite (S2) | none | A |
| F29 | Snowballing citation graph | academic-writing-skill, arxiv-mcp-server (S2, S5) | none | A |
Part 5. Citation and claim integrity

| ID | Function | Seen elsewhere | Existing | Verdict |
| :-- | :-- | :-- | :-- | :-- |
| F30 | Citation existence + metadata check against several indexes, metadata from APIs not the LLM | RefChecker, CiteScan, ARS four-index gate, academic-writing-skill (S2) | ARS citation-check mode (est) | R; only function with documented checkable mechanisms |
| F31 | Abstain-and-flag instead of guess ([VERIFY], Unverified tiers) | RefChecker, academic-writing-skill, ARS (S2) | evidence tags VERIFIED/RELAYED (est) | R |
| F32 | **Page/passage-level check that a cited source supports the claim, calibrated against known positives** | **none calibrated.** ARS claim audit is opt-in and its own README says uncalibrated; PaperQA2 and llm-for-zotero do passage grounding only (S2) | none | **B (core value)**; requires a positive control (planted bad citations) per lab-harness R7 |
| F33 | Claim ledger: every claim resolves to a source, quote or computation, or is marked unsupported | none as a product | a "result-laundering" guard in prose (est) | **B** |
| F34 | Locator anchors per citation | ARS (S2) | none | A |
| F35 | Refuse edits that drop a citation | llm-for-zotero (S2) | none | A |
Part 6. Writing

| ID | Function | Seen elsewhere | Existing | Verdict |
| :-- | :-- | :-- | :-- | :-- |
| F36 | Drafting / revision / abstract / format-convert pipeline | ARS (12 agents), claude-scholar, scientific-writer (S2) | ARS (est) | R; ARS licence is non-commercial (see flags) |
| F37 | AI-tell pattern linter, detect-only and rewrite modes, protected code/frontmatter/URLs | humanizer (26 patterns), avoid-ai-writing (deterministic 0-100 score, CI gate), stop-slop (S5) | humanizer skill (est) | R |
| F38 | Voice profile from the author's own corpus | stylometry blog method, voice-writer (interview), voice-calibrator (S5) | an existing style guide (est) | A: the owner's own corpus exists |
| F39 | Offline rule linting for style/grammar | Vale, proselint, textlint, LanguageTool (S5) | none | R |
| F40 | **Meaning-preservation gate for rewrites (claims, numbers, entities unchanged)** | **none anywhere**; avoid-ai-writing checks only that protected structure survives (S5) | none | **B**: claim extraction + number/entity diff + human diff |
| F41 | Tracked changes / comments in docx | Anthropic docx skill (claimed by a third-party list, licence source-available) (S5) | docx skill (est) | A |
| F42 | Ethics rule: rewriting must never be used to evade disclosure rules | humanizer, avoid-ai-writing say so; anti-ai-slop-writing frames around detector flags (S5) | humanizer skill; an owner rule on disclosure | R: enforce in the harness, tie to F22 |
Part 7. Personal-information management

| ID | Function | Seen elsewhere | Existing | Verdict |
| :-- | :-- | :-- | :-- | :-- |
| F43 | Read mail (search, thread, attachments) | workspace-mcp, Softeria, IMAP servers (S3) | Gmail MCP (est) | R, read-only |
| F44 | Classify / triage mail, awaiting-reply tracking, bulk archive | Inbox Zero ("Reply Zero") (S3) | none | A: classify and propose only; no write |
| F45 | **Extract deadlines and obligations from mail into tasks with evidence** | **rare / not found** (S3) | an existing to-do tool with close-with-evidence (est) | **B**, on top of that tool |
| F46 | To-do lists with evidence-based closing, duplicate refusal by source | none seen | the existing to-do tool (est) | R (est) |
| F47 | Date-drift detection between tasks and calendar events | **none found** (S3) | the existing tool's calendar sweep (est) | R (est): we are ahead here |
| F48 | Conflict detection across calendar and obligations | none found (S3) | none | B |
| F49 | Calendar read; write only through the owner | workspace-mcp, Softeria, caldav servers (S3) | Calendar MCP (est) | R, read-only by default |
| F50 | Daily briefing / digest | claude-chief-of-staff `/gm`, Huginn digests, OpenWorker morning brief (S1, S3) | standup and to-do review skills (est) | A |
| F51 | Outbound mail: nothing sent, no drafts in a real account | several tools auto-send (n8n 9157) or draft (imap-mcp) (S3) | an owner rule on outbound mail | enforce: **B** guard; drafts as files only |
Part 8. Project and obligation management

| ID | Function | Seen elsewhere | Existing | Verdict |
| :-- | :-- | :-- | :-- | :-- |
| F52 | Task/milestone/dependency items as one diffable file each, with MCP/JSON access | Backlog.md (V), CCPM, Task Master (S4) | worklists and request files (est) | A |
| F53 | Recurring items | Vikunja, Taskwarrior, Obsidian Tasks (S4); absent from file-based agent tools | the existing tool has none seen | A |
| F54 | Status / standup / blocked reports | CCPM (S4) | a standup skill (est) | R (est) |
| F55 | Decision records with revisit conditions | ADR family, MADR, log4brains stale (S4) | DECISIONS.md with "Revisit if" (est) | R (est) |
| F56 | Budget lines and cost tracking | OpenProject only, database-backed (S4) | an existing budget file (est) | A: files |
| F57 | Travel, conference and funder-deadline logistics, grant ceilings | **none found** (S4) | existing trackers (est) | R (est) |
| F58 | "Harvest" obligations: an activity is incomplete until its outputs exist on defined tracks | **none found** (S4) | existing activity files, three tracks (est) | R (est): the pattern is ours; generalise |
| F59 | Risk register | none found (S4) | lab-harness risk register (est) | A |
| F60 | Calendar sync for tasks | Vikunja CalDAV only (S4) | `@cal:<eventId>` links in the existing tool (est) | R (est) |
| F61 | Project scaffolding with reproducibility standards | Cookiecutter DS, TIER (CC BY-NC text), Quarto freeze, DVC (S4) | none | A |
Part 9. Memory, library and interfaces

| ID | Function | Seen elsewhere | Existing | Verdict |
| :-- | :-- | :-- | :-- | :-- |
| F62 | Library custody: ingest, OCR, dedup, catalogue, relink | none matches | existing ingestion skills (est) | R (est) |
| F63 | Memory with invalidation instead of deletion and provenance to source | Graphiti (design reference; needs graph DB + LLM per ingest) (S6) | file-based records | design reference only |
| F64 | Expose harness tools as an MCP server | MCP Python SDK (S6) | none | R |
| F65 | Live trace of agent actions and evidence | Open Cowork trace panel, OpenResearch (S1) | none | later |
| F66 | Chat-channel remote control | OpenWorker, OpenClaw, Cline (S1) | an existing chat poll (est, not read) | not wanted unless the owner says so |
| F67 | Evaluation of the harness itself: planted-positive fixtures, calibration of judges | **0 seen outside Dify monitoring**; Inspect AI is an eval framework (S1, S6) | lab-harness plan (R7, fixtures) | B (shared with lab-harness) |

## Findings that change the design
1. **The core value is in three gaps nobody fills:** F32 (calibrated page-level claim support), F33 (claim ledger), F40 (meaning-preservation gate). They share one need: a positive control, since a check that cannot find a planted error proves nothing. That is the same rule as the lab-harness.
2. **The owner's existing tools are already ahead on PIM and obligations:** the to-do tool has evidence-based closing, source-based duplicate refusal and calendar drift detection (F45-F47), which the survey did not find elsewhere; the existing project organiser's harvest and tracker pattern (F57-F58) has no equivalent found. The harness should reuse and generalise these, not replace them.
3. **Closest external match is OpenWorker (beta):** scheduled automations, approval gates with reviewer-model auto-approve and circuit breaker, per-call audit log with approval source, Gmail connector, local models, Windows account sandbox. Windows support and memory are unchecked. Worth studying for design, not adopting as a dependency yet.
4. **Cost caps appear in no harness read (0 of 18).** F06 is to be built here.
5. **Windows Home** (the owner's edition) rules out Windows Sandbox; containment must come from path confinement, WSL2 or a restricted account.

## Licence and rules flags (for the owner)
- ARS is CC BY-NC 4.0 (checked locally). Fine for non-commercial use; it forbids commercial use, so the harness cannot bundle it into anything commercial. TIER Protocol text is also CC BY-NC.
- AGPL-3.0: Khoj, Inbox Zero (plus extra terms), Plane, Vikunja, llm-for-zotero. Fine to read for ideas; do not copy code (clean-room rule). Task Master is MIT + Commons Clause.
- Tools that can send mail or delete files conflict with the harness's no-send and no-delete rules unless wrapped (workspace-mcp send, mcp-obsidian delete_file, n8n auto-reply).
- Skill marketplaces carry real malware risk (S5, vendor and secondary figures). Anything installed needs the vetting step in F15.

## Contradictions and unknowns
- Claude Cowork scheduling: the current help article says remote runs even with the computer asleep; an older snippet says the machine must be awake. Unresolved (S1).
- Todoist MCP repo: archived or not, sources disagree (S3). Anthropic docx skill licence: README says source-available, API says null (S5).
- Not opened by any agent: Airflow, MLflow, Task Scheduler wrappers, hash-chained log tools, Home Assistant, Microsoft first-party MCP servers, several primary repos named in the survey files.
- The search method of every agent was unvalidated; treat each "none found" as a lead to test, e.g. a GitHub topic search for grant-management, an Awesome-list scan for obligation extraction.

## Next
Stage 2 would turn the F-rows marked B and A into requirements, each with a test and a positive control. Open for the owner: the charter questions in `00-charter.md` section 9, and whether the harness should aim at one real piece of work first (suggested success test: the fixture piece with planted bad citations and planted bad rewrites).
