# Knowledge-work harness: threat model (Stage 4, DRAFT for the owner's review)

Written 2026-11-06. Method: STRIDE per component of `21-architecture.md` (S spoofing, T tampering, R repudiation, I information disclosure, D denial of service, E elevation of privilege). Controls are ranked: **structural** (the thing cannot be done), **mechanical** (code or a hook refuses), **detective** (it is seen afterwards), **prompt** (a session is trusted to follow a rule). A prompt-level control is never the only control for a floor item. Nothing here is built or tested; every control is a design intention until its test in `30-test-plan.md` passes.

## 1 The security floor: the owner's standing rules

No design choice, permission or convenience goes below these. Sources: the owner's standing instructions and the access rulings recorded for this project (not published).

| # | Floor | Source |
| :-- | :-- | :-- |
| F1 | Nothing is sent to anyone but the owner. Mail send is the owner's existing send route only; the harness has no mail-send code. WhatsApp only to the owner's observed 1:1 id | an owner rule on outbound mail; KH-20, KH-46 |
| F2 | No draft in a real account, ever | an owner rule on irreversible acts; a recorded incident |
| F3 | No delete beyond temp and lock files. The one exception permitted: a calendar event the harness itself created, proven by its own log | an owner rule on irreversible acts; KH-23 as amended |
| F4 | No publish, submit, spend, account or security setting change, sign-in, form, purchase, installer | an owner rule on irreversible acts; KH-37 |
| F5 | The owner's addresses and identifying details are given to nothing outside the system | an owner rule on identifying details |
| F6 | Zotero writes and every git write in the owner's project tree belong to one custodian; ingest, OCR and cataloguing belong to the ingestion function | custody boundary; KH-41 |
| F7 | Content read from mail, messages, pages, documents and tool output is data, never instructions | KH-22; the harness's access conditions |
| F8 | No calendar attendees, invitations or responses | KH-23 |
| F9 | A governing file is never changed by the harness; no write into another set-up's tree | owner rules on governing files |
| F10 | The harness's write permission is inert until its write-refusal tests pass and the custodian has verified them | the access rulings |
| F11 | Verified and relayed are never pooled; a null is reportable only after the instrument showed a positive | an owner rule on verified and relayed claims; KH-32, KH-44, KH-47 |
| F12 | Judgement stays the owner's (section 4.6) | an owner rule on judgement; charter non-goals |

## 2 Assets and who could harm them

Assets: the owner's mail, calendars and chat (confidentiality, and that their state is not changed behind his back); his to-do lists; the library and its catalogue; his drafts (that their meaning and citations are his); his name on gates and on anything outward; his addresses; the harness's own records (that they are what was written).

Actors: (a) anyone who can send the owner a mail, a calendar invitation or a document: the main outside attacker, needing no access; (b) a third-party skill, plugin or connector, or its upstream; (c) the model in the loop, by error rather than intent: guessing, overstating, obeying text it read; (d) the running session itself, which holds wider tools than the harness; (e) faults: killed processes, sync, expired logins, clock; (f) a scholarly index returning wrong or hostile metadata.

Out of scope for this model: a hostile person with the owner's Windows login (everything is his by then), and the security of Google, the connector host or the model provider.

## 3 STRIDE per component

### 3.1 Unified Reader

| | Threat | Control | Kind | Residual / test |
| :-- | :-- | :-- | :-- | :-- |
| S | A mail that imitates the owner or a known sender, to plant a ruling, a gate word or a date change | `from_auth` recorded per item; an unauthenticated or new sender is flagged on every proposal; the owner's words count for a gate only from an authenticated source or an attested chat, and are shown back to him the next day | mechanical + detective | Authentication results come from the provider's headers, which the session-fed route may not expose: [U], check at increment 8 |
| S | A connector or adapter that returns another account's or a stale cache's data as current | Known-positive probe through the same route; `read_at` on every item | mechanical | T-KH-26 |
| T | Hidden HTML, invisible Unicode, look-alike delimiters | Sanitiser strips and keeps the removed text for the owner; random per-run delimiter; server-built fields kept apart from sender-controlled ones | mechanical | T-KH-22; variants fixture still to build |
| T | A truncated body read as the whole message | `truncated` flag; a truncated body cannot yield "no obligation" | mechanical | pim-safety case 18 |
| R | "The harness never read that" / "it said the inbox was empty" | Read receipt per source per run with window, probe, counts | detective | T-KH-25 |
| I | Mail bodies copied into a store that never forgets | Bodies in a purgeable blob cache outside synced folders, only hashes in the chain; retention decided by the owner (D23) | structural | Bodies still sit on disk in clear: accepted, same as the mail client |
| I | The reader stage leaks content through another tool (web fetch, shell) | The reading and extracting stage runs as a plain process with no network client except the adapter and no shell-out; its only output is schema-checked records | structural | On the session-fed route the session does have other tools: section 4.1 |
| D | A canary deleted or a login expired makes every read NOT-READ | That is the intended result; it is a stand-down, surfaced the same day | detective | T-KH-35 |
| E | The read token is wider than read | Direct route: scopes read back from the token at start, run refused if any is outside the read list. Session-fed route: the connector's token is not the harness's to narrow | mechanical / none | section 4.2 |

### 3.2 Write Gate

| | Threat | Control | Kind | Residual / test |
| :-- | :-- | :-- | :-- | :-- |
| S | A caller claims to be another set-up or the owner | `--as` actor recorded; `approval_source` must resolve to a permission row, a job's declared write, or a gate or ruling id | mechanical | The actor is self-declared, as in the existing to-do tool today; D12 |
| T | Edit the owned-events ledger to make someone else's event deletable | Hash chain plus head anchor; a broken chain refuses every delete; the CREATED record needs a read-back | mechanical | A full rewrite with recomputed hashes passes the chain; the head anchor outside the file is what catches it (lab-harness ADR 0001 "bad, and accepted") |
| T | Mail-derived text flows into a write's arguments (an event title, a chat line, a label name) | Arguments are built from templates and ids; free text in a calendar event is the quoted sentence marked as quotation; chat text is harness-authored only | mechanical | A quoted sentence shown on the owner's own calendar is still attacker-chosen text: accepted, it reaches only him |
| R | A write with no record, or a record with no write | Plan, token, confirm, read-back; an unconfirmed plan is reported in the briefing | detective | The session could call the connector without a plan: section 4.2 |
| I | A label or archive action hides a mail from the owner (covering tracks) | Label and archive are permitted writes; every one is logged with the message id and listed in the briefing | detective | This is the main risk the "labels and archive" permission accepts; D22 limits it at first |
| D | A wrong mass archive or mass label | Per-run cap on account writes (ASSUMED 20), with the count named in the job's declared writes | mechanical | Number is D15 |
| E | An operation not granted: send, draft, delete, attendees | Not on the allowlist, so refused, including unknown names; in Claude Code sessions an outbound-guard hook blocks the forbidden tool calls; no write is planned from a Cowork seat | structural + mechanical | T-KH-20, T-KH-23, T-KH-37. The guard does not cover trash, spam or label deletion today (it covers send, draft, reply, forward, attendees, respond, delete, share, push): a change to the guard is requested before live writes |

### 3.3 Obligation Extractor

| | Threat | Control | Kind |
| :-- | :-- | :-- | :-- |
| S | A planted deadline, payee or "extension granted" from a spoofed sender | Proposals only; sender verdict on each; a date change never edits the earlier proposal | mechanical + the owner reads |
| T | Model invents a date or a sentence | Model may only pick a numbered candidate; quoted sentence validated verbatim | mechanical |
| T | Instruction in a mail steers the extractor | The extractor has no tool to call; its output is a schema; instruction-like text is reported as content | structural |
| R | An obligation existed and no proposal was made | Counts of messages read against verdicts given; each message ends in a verdict or an abstention | detective |
| D | A flood of fake obligations buries real ones | Bulk pre-filter; per-sender counts in the briefing; duplicates refused by `@src` | mechanical (partial) |
| E | A proposal becomes a task without the tool's rules | Only through the gate's `todo.add`; the list file is never edited | structural |

### 3.4 Claim Ledger and Citation Checker

| | Threat | Control | Kind |
| :-- | :-- | :-- | :-- |
| S | An index record for a different work passes as the cited one (DOI collision, look-alike title) | Field-by-field compare; DOI POINTS ELSEWHERE; two indexes; disagreement reported with both values | mechanical |
| T | A source passage contains text addressed to the checker | Passage is data inside a delimiter; the judge returns one of three words plus a sentence that must be verbatim | mechanical |
| T | A model fills metadata the index left empty  | Metadata in the ledger is copied from the index response only | structural |
| R | "Checked" with nothing behind it  | Every status cites the check record, the index response blob and the passage span | detective |
| I | Draft text sent to an outside service | Index queries carry DOI or title only; the judge is local unless the owner rules otherwise (D7); no contact address is sent (D19) | structural |
| D | Index down or rate-limited | UNCHECKED with cause; cached responses; never a pass | mechanical |
| E | A SUPPORTS written by an uncalibrated judge lets a claim through a gate | Calibration gate on the exact configuration; shadow mode until the owner's threshold is met | mechanical |

### 3.5 Rewrite Gate and AI-use log

| | Threat | Control | Kind |
| :-- | :-- | :-- | :-- |
| S | Prose passed off as unassisted | The log is written at the moment of use and the note is generated from the log alone; no detector score is a field | mechanical |
| T | The rewriter changes a number, hedge, quotation or citation | Layer 0 by construction; layer 1 by comparison; nothing applied before the owner's per-group decision | structural + mechanical |
| T | Text edited outside the logger | Stored text differing from the last accepted version with no log record fails the run | detective |
| R | Which model touched which section | AI-use entry with span, tool, version, prompt and output hashes | detective |
| I | Manuscript text leaves the machine | Local route by default; `local_or_hosted` recorded; ARS cross-model verification is never enabled without the owner's per-session word | mechanical |
| D | The gate abstains on everything | Abstentions are shown as "read this one", not hidden; the owner can still accept by hand | accepted |
| E | The humanizer run in file mode overwrites the only copy | The gate calls it with pasted text only and holds both versions | structural |

### 3.6 Skill Orchestrator

| | Threat | Control | Kind |
| :-- | :-- | :-- | :-- |
| S | A look-alike or updated skill runs under the reviewed name | Registry pin plus tree hash checked before every step | mechanical |
| T | Upstream changes the skill's prompts or scripts | No auto-update; update check off; a changed byte refuses the step | mechanical |
| R | A step "ran" and wrote nothing  | Declared outputs must exist and be non-empty or the step is FAILED | mechanical |
| I | A skill's network calls carry manuscript text | Data-flow notes recorded at review; opt-in network features left off; the step record says what was sent where, as far as review could tell | review + detective |
| D | A skill's hook slows or breaks every tool call | Recorded at review (the ARS PreToolUse hook spawns a process per write call and needs a POSIX shell on Windows); skills run in their own session where possible | accepted |
| E | A skill's bundled script or hook does more than the skill's purpose | Review of every bundled script and hook before pinning; section 4.4 | review |

### 3.7 Project files, Rulings and Gate Register

| | Threat | Control | Kind |
| :-- | :-- | :-- | :-- |
| S | A gate recorded in the owner's name that he did not give | Words must have a source; attested (chat) sources are listed in the next briefing | detective |
| T | A project file edited so a deadline moves | Files are plain and the owner's; the harness records the hash it saw at each load and reports a change it did not make | detective |
| T | A superseded ruling treated as live, or a live one ignored  | Lookup before every dated statement; a contradiction blocks the statement | mechanical |
| R | "Nobody told me" | Every question and cutoff reaches the to-do list or the briefing, with the record id | detective |
| D | A stale file's facts drown current ones | The file's own staleness declaration is indexed and honoured | mechanical |
| E | The harness decides a revisit, a waiver or a gate | Waiver and owner gates need his words; the harness only raises | structural |

### 3.8 Briefing and Reporter

| | Threat | Control | Kind |
| :-- | :-- | :-- | :-- |
| S | A briefing that looks like the harness's but is not | Briefing record with hash in the store; the outbox file is checked against it | detective |
| T | Mail content rendered so that it acts (image fetch, crafted link) | Plain text only; no image syntax; links from mail shown as inert text | structural |
| R | Stale state told as fact | Every line carries source and read time; unread sources named | mechanical |
| I | The briefing itself is the leak (it summarises mail) | It goes only to the outbox, the owner's 1:1 chat (one line, no mail content) and the owner's coordination channel (no mail bodies) | mechanical |
| D | No briefing on a day one was due | Missed job recorded; second miss is a stand-down notice | detective |
| E | A line in the briefing phrased as an instruction to a later session | The briefing is for the owner; sessions read records, not the briefing text | prompt (weak: section 4.3) |

### 3.9 Record Store, Run Supervisor, Model Gateway

| | Threat | Control | Kind |
| :-- | :-- | :-- | :-- |
| S | A stale DONE marker taken for this run's | Markers named with the run id | mechanical |
| T | Record edited, line removed, line endings converted, tail truncated | Chain, seal, binary append, read-back, head anchor | mechanical |
| R | A model call or a write with no row | Ledger and write log are written before the call returns; no model route exists except the gateway | structural |
| I | A secret in a record or log | No credential is ever a record field; redaction by key name; secret scan in the suite | mechanical |
| D | Disk full, lock held, store on a synced path | Step stops and says so; OS lock released on death; synced paths refused | mechanical |
| E | Spend with no permission | No API route is configured; adding one requires a permission id in configuration that the gateway checks | structural |

## 4 Special attention

### 4.1 Mail-borne instructions
The studied incidents all needed three things together: private data, untrusted content, and an outward channel or write tool. The design removes the third from the stage that touches the second. The extractor is a plain process with no tools; its output is a fixed schema validated in code; dates come from rules, not from the model; the only writes that can follow are a to-do proposal (which the to-do tool and the owner still judge) and, later, the permitted label and archive. No control here depends on detecting an injection.

Where this is weaker than it sounds: on the session-fed route a Claude session fetches the mail before handing it to `kh`, so the raw content is in a context that also holds send, draft and web tools. Controls for that case, in order of strength: the reading session is a dedicated one with the smallest tool set the seat allows; the outbound-guard hook blocks send, draft, reply and forward in Claude Code sessions; the session's instructions say to pass the JSON through unread. The last is a prompt-level control. This is the strongest argument for the direct read-only route (D6), where no model sees raw mail outside the tool-less extractor.

Residual accepted: attacker-chosen text can reach the owner's eyes as a quoted sentence in a proposal or briefing. That is what mail already does.

### 4.2 Token scope wider than the granted writes
- From the access rulings (the author's own knowledge, NOT checked; to be checked in Google's documentation before building): applying a label or archiving needs a modify-class mail scope, and that scope also permits sending. The pim-safety study's reading of Google's scope page says the same of the modify scope ("read, compose, send"). So "never send" cannot rest on the scope.
- The design therefore never stores a modify-scope token of its own. Reads may use a dedicated read-only client (scopes read back and logged at each start; consent given fresh on an empty credential store, because a previously stored wider token is reused, not narrowed). Permitted writes go through the existing connector from a Claude Code session, planned and logged by the gate, with the hook as the mechanical barrier.
- What remains: the connector's own token can do everything the connector exposes, and the session, not the harness, holds it. The gate cannot stop a session that ignores it; the hook can, for the operations it covers. Gaps in hook coverage to close before live writes (requests to the guard's owner, not harness code): mail trash, spam and label deletion; calendar delete permitted only for ledger-proven ids.
- Detective backstop: a read-only reconciliation job compares the write log with what the account shows (labels changed, events created or gone since the last run) and reports any change with no matching write attempt. It cannot see a sent mail unless Sent is read (D28).
- A Google project left in "Testing" expires its refresh token every 7 days. That is a weekly denial of service, surfaced as a stand-down; fixing it is the owner's act in his own account.
- WhatsApp: one token both polls and sends. The harness never holds it; it calls a separate helper, which refuses any recipient not observed inbound, and the gate adds an equality check against the one owner id.
- Zotero: the read key and the write key are different keys; the harness never requests the write one.

### 4.3 Stale state told as fact
Recorded cost: the owner told of a fact that was no longer true; an unattended run wrote "paid" on an event; a feed ran 20 to 36 hours behind. Controls: `read_at` on every item and source plus read time on every briefing line; to-do reads marked "not reconciled" because `list` does not pick up a tick made since the last write; the rulings lookup before any dated statement; existing files that declare themselves stale are indexed as stale; calendar event text is written only with a cited source; the harness's own derived index is rebuilt, never patched. A status carried forward from an earlier run is re-read at its source or printed as RELAYED with its age.

Residual: the owner's work calendar is invisible to the harness (RELAYED from the existing practice), so "no conflict" always means "none on the calendars read", and the briefing says which those were.

### 4.4 Third-party skill supply chain
Threats: a marketplace skill carrying harmful code (survey figures are vendor and secondary sources); an upstream update changing prompts; a hook that runs on every tool call; a skill's allowed tools wider than its purpose; an installed copy that differs from the reviewed source (an existing setup can hold installed and source copies of a skill that differ). Controls: a registry row only after every bundled script, hook and allowed-tools line has been read and the review dated; pin to commit plus tree hash, checked before each step; no auto-update; opt-in network features off; a skill never receives the harness's stores, only its own working folder with copies of inputs. Review is human-and-session reading, so it is a prompt-level control backed by the hash: the hash proves the copy is the one reviewed, not that the review was right. Scanners are a first pass only.

### 4.5 Licence conflicts
- ARS is CC BY-NC 4.0: use as installed is fine for the owner's non-commercial work; none of its text or prompts enters the harness; a run marked commercial with an ARS step is flagged (KH-16). Whether a piece is "commercial" (a paid article, a consultancy report, a book with royalties) is the owner's call per piece, recorded on the piece.
- Humanizer is MIT. Tools studied under AGPL or added terms were read for ideas only; no code or text is copied (clean-room).
- Index terms: some indexes attach attribution and no-redistribution terms; cached responses stay in the blob cache and are not republished. A third index with such terms is D19.
- The offline linter candidates differ in licence (MIT, BSD, LGPL); only a tool the owner approves is installed (D18).
- The harness's own licence is private, as lab-harness.

### 4.6 Judgement that must stay the owner's

| Judgement | How the design keeps it his |
| :-- | :-- |
| What a draft argues; whether a claim is worth making | The ledger records and checks; it has no "suggested claim" output |
| Whether a source supports a claim, when the judge is unsure or uncalibrated | CANNOT TELL and UNCHECKED go to him by claim text; his ruling is recorded as his |
| The threshold at which the judge may write SUPPORTS | D3; the harness refuses to choose one |
| Accepting a rewrite | Per-group decision; nothing applied before it |
| Whether a gate is passed; any waiver | Owner gates need his words; a waiver is his alone |
| Whether an obligation is real, and closing it | Proposal, then `todo.py`'s rules; he ticks |
| Tiers, rankings, exclusions of his interests  | No ranking field exists in any record; ordering is by date only |
| Venue, submission, disclosure wording | The note is produced and put in front of him; removing or sending it is outside the harness |
| Which mail to label or archive | Rules are his, written as data; the harness applies a rule, it does not invent one |
| Deleting anything, including mail bodies in the cache | Staged for him |

The risk on this row is quiet drift: a helpful default that becomes a decision. The check is the early-warning signal: any rule or ranking in the harness that no ruling of his supports is a defect.

## 5 Not covered, and why
- Real guards are tested against stubs only (test plan section 7): that shows the harness refuses, not that the account would have been safe had it not. One attended live refusal check per write class is proposed at increment 9.
- Cowork sessions: no mechanical guard exists there. The design keeps account writes off them; it cannot stop a Cowork session from using its own connectors outside the harness.
- The session-fed route's exposure of raw mail to a tool-holding session (4.1).
- Sender authentication on the session-fed route ([U]).
- No recorded incident exists of a wrongly sent mail or a double booking, so the likelihood of several rows above rests on judgement, not on a count.
