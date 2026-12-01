# Knowledge-work harness: data model (Stage 4, DRAFT for the owner's review)

Written 2026-11-06. Companion to `21-architecture.md`; component codes (RS, RUN, GW, UR, WG, OX, CL, RG, SO, PF, GR, BR) are defined there. Every shape below is a proposal. Field lists are the minimum; a field may be added, never repurposed. ASSUMED marks my own choices.

## 1 Conventions

- **Envelope.** Every record in a store is one JSON object on one LF-ended UTF-8 line: `seq`, `ts`, `kind`, `prev`, `data`, `sha` (lab-harness ADR 0001). `prev` is the hash of the previous line, `sha` seals the record. The shapes below describe `data`.
- **Append-only** means: written once through RS, never edited or deleted. A correction is a new record with `supersedes: <record id>`. The current state of anything is the last non-superseded record for its key (KH-01's "invalidate, do not delete").
- **Ids.** `<prefix>-<26-char sortable id>`; prefixes: `run`, `item`, `rcpt`, `prop`, `claim`, `cchk`, `sup`, `rw`, `aiu`, `gate`, `rul`, `own`, `wa` (write attempt), `step`, `brf`, `atm` (wiki atom), `wop` (wiki operation). External ids (message id, event id, task id, DOI, Zotero key) are stored verbatim as strings and never recomputed.
- **Time.** `ts` is UTC with offset. Any date that came from a source also keeps the source's zone and its original text.
- **Provenance on every record:** `run_id`, `component`, `harness_version`. A record with no resolvable `run_id` is an orphan and is reported (KH-39).
- **Evidence tag** where a record states a fact about the world: `VERIFIED` (the artifact was opened in this run; path or id given), `RELAYED`, `NOT ESTABLISHED`.
- **Untrusted text** (mail, chat, event descriptions, source passages) is stored as data fields named `*_text` and is never placed in a field a later step reads as an instruction (KH-22).
- **Bodies are not in the chain.** Mail and message bodies go to a blob cache keyed by content hash; the record holds the hash, length and flags. Reason: a hash-chained store never forgets, and the owner's mail should be removable (retention is D23). The harness never deletes; it stages for the owner.

## 2 Stores

| Store (under the data root) | Holds | Append-only | Written by |
| :-- | :-- | :-- | :-- |
| `runs.jsonl` | run records, heartbeats' final state, stand-downs, scheduler catch-up and skip records | yes | RUN |
| `reads.jsonl` | read receipts and normalised reader items | yes | UR |
| `proposals.jsonl` | obligation proposals and their outcomes | yes | OX, WG |
| `writes.jsonl` | every write attempt, allowed or refused | yes | WG |
| `owned_events.jsonl` | calendar events the harness created, updated, deleted | yes | WG |
| `spend.jsonl` | one row per model call | yes | GW |
| `gates.jsonl` | gate records | yes | GR |
| `rulings.jsonl` | owner's rulings and dated facts | yes | GR |
| `projects.jsonl` | `project_item_seen` per loaded item, `register_generated` (hash of the register as written) | yes | PF |
| `reports.jsonl` | status reports: their VERIFIED and RELAYED lists and the files opened | yes | BR |
| `ingest.jsonl` | deposit claims, one record per deposited file, one receipt per shelved file, ingestion reports (section 14) | yes | IN |
| `ocr_queue.json`, `transcription_queue.json` | files waiting for OCR (I2) or transcription (I3); rewritten whole, one entry per distinct file | no (rewritten) | IN |
| `outbox/ingestion/<date>-ingestion.txt` | the ingestion report text, written once | text file written once | IN |
| `steps.jsonl` | skill step records, skill registry changes | yes | SO |
| `pieces/<piece_id>/ledger.jsonl` | claim rows, citation checks, support judgements | yes | CL |
| `calibration.jsonl` | support-judge calibration runs (`kind: calibration_run`, ids `cal-<26 characters>`) | yes | CL |
| `pieces/<piece_id>/rewrites.jsonl` | rewrite check results and the owner's per-group decisions | yes | RG |
| `pieces/<piece_id>/ai_use.jsonl` | AI-use log | yes | RG, SO |
| `briefings/<date>.txt` + `briefings.jsonl` | briefing text and its record | record yes; text file written once | BR |
| `projects/<project_id>/items/*.md` | project items | **no**: plain editable files; history is the owner's diff tool plus a `project_item_seen` record per load | PF, the owner |
| `blobs/<sha256>` | bodies, stripped hidden text, skill outputs, index responses, source snapshots | content-addressed; not chained | all |
| `outbox/` | files for the owner to send or read | written once | WG |
| `<store>.head` | head hash and count after each run | overwritten; it is the truncation anchor | RS |

## 3 Normalised reader item (KH-45, KH-22, KH-26)

`kind: reader_item`

| Field | Content |
| :-- | :-- |
| `item_id` | harness id; stable for the same `source` + `source_id` |
| `item_kind` | `mail`, `event`, `todo`, `whatsapp` |
| `source` | `gmail`, `gcal:<calendar id>`, `todo:<set>/<list key>`, `whatsapp:1to1` |
| `source_id` | message id, event id, task id (`RW-012`), update id; verbatim |
| `thread_id` | mail thread or chat; null otherwise |
| `organ_scope` | list of organ keys the item belongs to, or `unassigned`; set by rule (list key, calendar id, label), never by a model |
| `read_at`, `receipt_id` | when it was read and the read receipt it arrived under |
| `adapter`, `adapter_version`, `route` | `file-export`, `session-fed`, `direct-readonly`, `todo-cli`, `drop-folder` |
| `title` | subject, event summary or task text (sanitised) |
| `body_ref`, `body_len`, `truncated` | blob hash of sanitised text; length; true if at the adapter's cap |
| `zones` | spans of `author`, `quoted`, `forwarded`, `signature` (mail, chat) |
| `from`, `from_auth`, `owner_role` | sender; `pass` / `fail` / `unknown`; `to` / `cc` / `none` / `self` |
| `sent_at`, `sent_tz` | source time and zone |
| `start`, `end`, `all_day`, `tz`, `attendee_count`, `organiser_is_owner` | events |
| `due`, `status`, `src`, `cal`, `checked`, `evidence` | to-dos, copied from the `todo.py` JSON (`@src`, `@cal`, `@checked`, `@evidence`) |
| `labels` | mail labels as read |
| `flags` | any of `hidden_content_stripped`, `invisible_chars_removed`, `delimiter_neutralised`, `instruction_like`, `bulk`, `partial` |
| `stripped_ref` | blob hash of what the sanitiser removed, kept for the owner |
| `untrusted` | `true` for mail, chat and event descriptions; `false` for to-dos read from the tool |

`kind: read_receipt` (one per source per read; the "unread source" report is the list of these)

| Field | Content |
| :-- | :-- |
| `receipt_id`, `source`, `route`, `window` | what was asked, by which route, for which time range and query |
| `outcome` | `READ-WITH-ITEMS`, `READ-EMPTY`, `PARTIAL`, `NOT-READ` |
| `probe` | `{canary_id, asked_at, seen: true/false/none-configured}`; `none-configured` forces `outcome` no better than `PARTIAL` |
| `completeness` | pages fetched, continuation token left, count expected vs received, cap hits |
| `cause` | error text or reason when not fully read |
| `item_count` | items written under this receipt |

Links: `reader_item.receipt_id -> read_receipt`. A briefing cites receipts, not items, for its Not checked section.

## 4 Obligation proposal (KH-21, KH-54)

`kind: obligation_proposal`

| Field | Content |
| :-- | :-- |
| `prop_id`, `proposal_type` | `new`, `date-changed`, `withdrawn`, `owner-commitment`, `for-information`, `needs-owner` |
| `evidence_items` | `item_id` list; the first is the message that raised it; `date-changed` and `withdrawn` carry both ids |
| `src_value` | the `@src` to be used: `mail:<id>`, `cal:<id>`, `file:"path"` |
| `what`, `who_asked`, `owed_by` | short description (harness-worded from a template plus the quoted sentence), requester, `owner` or other |
| `quoted_sentence`, `quote_zone` | verbatim sentence relied on and its zone; validated in code |
| `date_candidates` | list of `{n, span_text, resolved, granularity, zone, absolute_or_relative, reference_moment}` produced by rule |
| `chosen_candidate` | `n` or null; the model may only pick a number |
| `due`, `due_basis` | resolved date; `rule-absolute`, `rule-relative`, `none` |
| `abstain_reason` | null, or `quoted-only`, `ambiguous-order`, `tie`, `truncated`, `hidden-in-sentence`, `no-send-date`, `model-invalid`, `no-quality-record` |
| `flags` | `sender-not-authenticated`, `new-sender`, `already-past`, `from-forwarded-text` |
| `chooser` | `{model, version, prompt_hash, spend_id}` or `rules-only` |
| `organ_scope`, `target_list` | where it would go: set and list key |

`kind: proposal_outcome`: `prop_id`, `outcome` (`added`, `refused-duplicate`, `refused-lint`, `asked-as-question`, `dropped-by-owner`, `superseded`), `todo_id` or `question_id`, `write_attempt_id`. Links: proposal -> reader items; outcome -> proposal and -> write attempt. A proposal never becomes a task except through an outcome that cites a write attempt.

`kind: reply_accounting` (KH-54): `item_id` of the owner's message, `items` (numbered list of the things in it, each with `span`, `disposition`: `ADDRESSED` / `CAPTURED` / `DEFERRED`, and a pointer), `unaccounted` (must be empty for the run to pass).

## 5 Claim ledger row (KH-01, KH-07, KH-49)

`kind: claim_row` in the piece ledger

| Field | Content |
| :-- | :-- |
| `claim_id`, `piece_id`, `draft_hash` | the draft bytes this row was read from |
| `location` | section id, sentence index, character span |
| `claim_text` | verbatim sentence |
| `claim_kind` | `cited`, `quoted`, `uncited-factual`, `primary-work`, `own-argument` (not checked, listed) |
| `citation_key`, `source_id` | key in the draft; Zotero key or DOI; null if none |
| `locator` | `{type: page/range/timecode/section, value, printed_or_index}` |
| `status` | `SUPPORTED`, `UNSUPPORTED`, `UNCHECKED` |
| `status_basis` | ids of the citation check and support judgement that give the status, or the cause of UNCHECKED |
| `checker`, `checked_at` | component and version, or `owner` with his ruling id |
| `extractor` | rule or model and version that found the claim |
| `supersedes` | earlier row for the same claim |

Status rule (ASSUMED, to be confirmed with D3): SUPPORTED only when existence is CONFIRMED (or the owner has ruled the source real), the locator outcome is QUOTE ON PAGE or a located passage, and the support judgement is SUPPORTS under a passing calibration, or the owner ruled it. UNSUPPORTED when there is no source, the source is NOT FOUND in both indexes and absent from the holdings, the passage is not in the source, or the judgement is DOES NOT. Everything else is UNCHECKED with its cause.

`kind: citation_orphan`: raised when a draft revision loses a `citation_key` that a live row carries, or a row's sentence no longer exists (KH-07).

Fields beyond the minimum, written by CL: a `claim_row` also carries `marker` (the author's `[n]`, or null), `citations` (each with `draft_key`, `text`, `source_id`, `locator`), `quotations` (verbatim quotations of three words or more), `locator_outcome`, `found_page`, `ocr`, `cause` (why the status is what it is), `reasons` (findings that do not change the status), `withdrawn` (a row whose sentence left the draft) and `draft_hash`; `citation_key` is the key as the draft writes it, with its locator (`harrow 2001, 4`, or `^3` for a note). `source_id` is the reference manager's key. Other kinds in `ledger.jsonl`: `ledger_build` (one per run: draft hash, claim count), `locator_check` (one per claim and citation; the stage 3 fields of section 6, `layout` saying which sidecar layout answered, and `instruction_like` listing passage sentences addressed to the checker), `form_limits` (the limits as data), `form_check` (counts against them), `citation_orphan` (also `reason` and `claim_text`) and `citation_orphan_cleared` (the owner's words). `citation_check` rows carry `cchk_id`. A `support_judgement` written before the judge exists has `judge_verdict: NOT CALLED` and `combined: CANNOT TELL`.

## 6 Citation check result (KH-02, KH-03, KH-05, KH-06)

`kind: citation_check`

| Field | Content |
| :-- | :-- |
| `cchk_id`, `claim_ids`, `citation_key` | one check can serve several claims on the same reference |
| `cited` | the fields as cited, from the structured reference record |
| `holdings` | `{searched: true, index_date, hit: path or none}` (searched before any index, KH-47) |
| `lookups` | per index: `{index, query, response_ref, retrieved_at, answered: yes/none/failed, cause}` |
| `existence` | `CONFIRMED`, `CONFIRMED WITH DIFFERENCES`, `SINGLE INDEX ONLY`, `NOT FOUND`, `UNCHECKED` |
| `reasons` | list of `NOT FOUND`, `TITLE DIFFERS`, `AUTHOR DIFFERS` (names), `YEAR DIFFERS` (cited, found), `YEAR VARIANT`, `VENUE DIFFERS`, `DOI POINTS ELSEWHERE`, `INDEXES DISAGREE` (both values) |
| `index_metadata` | the values as the index returned them, with index name and date; nothing here is model-written |
| `retraction` | `{checked: yes/no/not-checkable, sources, data_date, flagged}` |
| `locator_outcome` | `QUOTE ON PAGE`, `QUOTE NEARBY`, `QUOTE ELSEWHERE`, `QUOTE NOT FOUND`, `NO MATCHING PASSAGE ON PAGE`, `PAGE OUT OF RANGE`, `LOCATOR NOT CHECKABLE`, `NOT RUN` |
| `passage` | `{sidecar_path, sidecar_location: extracts/flat-drop, page_printed, page_index, char_span, text_ref, page_map_confidence, ocr: yes/no}` |
| `quote_diff` | word-level difference between the quotation and the source text, if any |
| `thresholds` | title-similarity values used and where they were fixed |

## 7 Support judgement and calibration (KH-04, KH-43)

`kind: support_judgement`

| Field | Content |
| :-- | :-- |
| `sup_id`, `claim_id`, `cchk_id` | the pair judged is the claim and `citation_check.passage` exactly |
| `prechecks` | findings: `NUMBER NOT IN PASSAGE`, `NAME NOT IN PASSAGE`, `STRENGTH RAISED`, `SCOPE WIDENED`, each with both spans |
| `judge_verdict` | `SUPPORTS`, `DOES NOT`, `CANNOT TELL`, or `NOT CALLED` |
| `judge_score` | the model's support score in [0, 1] when it scores; the verdict is that score against the calibrated threshold |
| `judge_sentence`, `sentence_verbatim` | the sentence the judge relied on; whether code found it in the passage |
| `combined` | the recorded verdict after the combination rule; `cause` when CANNOT TELL |
| `config_hash` | judge model, version, prompt hash, passage window, text extractor |
| `calibration_id` | the calibration run that licensed (or did not license) this configuration |
| `written_as` | `verdict` or `shadow` (shadow verdicts never change a claim's status) |
| `owner_ruling` | ruling id if the owner decided; `add_to_calibration: yes/no` |
| `spend_id` | ledger row of the model call |

`kind: calibration_run`

| Field | Content |
| :-- | :-- |
| `calibration_id`, `config_hash`, `set_id`, `set_hash`, `set_date` | which set, which exact configuration |
| `n_pos`, `n_neg`, `n_overstates` | set composition |
| `sensitivity`, `sensitivity_overstates`, `false_alarm`, `abstention` | each as `{caught, of, rate, ci95_low, ci95_high}` |
| `by_reason` | sensitivity per reason label (OVERSTATES, WRONG NUMBER, WRONG DIRECTION, NOT IN PASSAGE, DIFFERENT SUBJECT) |
| `threshold_ref`, `passes` | the owner's ruling that set the floor; yes/no |
| `label_agreement` | the owner's own repeat-label agreement, if measured |
| `threshold`, `threshold_rule` | the score cut and how it was chosen: fixed once on the development half |
| `set_licence`, `set_file_sha256`, `set_field`, `label_mapping` | the set's licence, file hash, field, and how its labels map to the three verdicts |
| `dev_n`, `heldout_n`, `heldout_pos`, `heldout_neg` | the halves; every rate above is from the held-out half |
| `judge`, `model` | the configuration's fields; the model's name, revision, licence and file hash |
| `elapsed_s`, `calls`, `cpu_count` | what the run cost on the machine it ran on |

A rate is a pair of counts and an exact 95% interval. Sensitivity is the share of not-SUPPORTS pairs flagged DOES NOT; the false-alarm rate is the share of SUPPORTS pairs flagged DOES NOT; an abstention (CANNOT TELL) is its own rate and is neither, so an abstained plant stays in sensitivity's denominator.

Rule: a `support_judgement` with `written_as: verdict` must cite a `calibration_run` with the same `config_hash` and `passes: yes`. Every report prints the calibration row at its top.

## 8 Rewrite check result and AI-use log (KH-09, KH-10, KH-12)

`kind: rewrite_check`

| Field | Content |
| :-- | :-- |
| `rw_id`, `piece_id`, `section_id`, `before_ref`, `after_ref` | blob hashes of both texts |
| `rewriter` | skill or model, version, registry pin, `voice_profile_version` |
| `canary` | per layer: planted-change self-test result for this run; a miss makes that layer `ABSTAIN` |
| `protected_spans` | list of `{type, placeholder, sha_before, sha_after, count_after, same_sentence}` |
| `alignment` | groups (one-to-one, split, merge), unaligned sentences, quality |
| `findings` | list of `{layer, class, verdict: CHANGED/SUSPECT, direction, before_span, after_span}`; classes: number, unit, date, entity, quotation, citation (dropped/moved/added), negation, hedge, quantifier, causal, order, attribution, dropped, added, placeholder |
| `abstentions` | units not checked, each with the reason |
| `summary` | counts only, plus the fixed sentence that units with no finding were not certified |
| `applied` | `no` until every group has an owner decision |

`kind: rewrite_decision`: `rw_id`, `group`, `decision` (`accept`, `reject`, `edit`), `finding_ids` answered, `decided_by: owner`, `decided_at`, `result_ref`.

`kind: ai_use` (append-only, written at the moment of use)

| Field | Content |
| :-- | :-- |
| `aiu_id`, `piece_id`, `section_id`, `span` | what was touched |
| `tool_name`, `tool_version`, `provider`, `local_or_hosted` | which tool; whether text left the machine |
| `use_category` | idea generation; literature search; summarising sources; drafting; rewriting for style; grammar and spelling only; translation; code; data analysis; figure; reference formatting; meaning check; citation check; review simulation; other |
| `purpose` | one plain sentence |
| `prompt_ref`, `output_ref` | blob hashes, not text |
| `extent` | words before and after, share of the section, sentence structure changed yes/no |
| `human_review` | reviewer, time, counts accepted / rejected / edited |
| `gate_result` | `rw_id` and counts |
| `output_used` | computed: does any of the output survive in the current text |
| `step_id`, `spend_id` | links to the skill step and the ledger |

`kind: disclosure_note`: `piece_id`, `target_profile` (with the rule's URL and the date the owner checked it), `generated_from` (list of `aiu_id`), `text_ref`. Check: every section with a drafting or rewriting record is named; the note is generated from the log only.

## 9 Gate record (KH-42, KH-08 as corrected)

The owner's existing setup has no gate record format. This is the proposed one. `kind: gate`

| Field | Content |
| :-- | :-- |
| `gate_id`, `piece_id` | |
| `scheme` | `programme` (G1 to G5, owned by the research programme; recorded here, defined there) or `piece` (points the owner named for this piece type, D1) |
| `gate_name` | `G1`..`G5`, or a piece gate: `plan`, `evidence-check`, `ready-to-read`, `release` (names ASSUMED) |
| `gate_type` | `owner` (only the owner's words pass it) or `check` (the harness decides from records) |
| `decision` | `PASSED`, `REFUSED`, `WAIVED` (owner only) |
| `owner_words` | verbatim; required and non-empty for `owner` gates and for any `WAIVED` |
| `words_source` | `todo-answer:<QID>`, `whatsapp:<update id>`, `mail:<id>` (sender authenticated), or `chat:<date>` attested by the running session |
| `words_source_strength` | `resolved` (the harness opened the source item and the words are in it) or `attested` (chat; cannot be opened) |
| `preconditions` | list of `{check, query, records_cited, result}`; for `evidence-check`: ledger head hash, counts by status, UNSUPPORTED list, UNCHECKED list by claim text |
| `evidence` | ids of the runs, ledger head, rewrite checks relied on |
| `refusal_reason` | names the missing gate or the blocking claims |
| `supersedes` | a later decision on the same gate |

Rules: advancing a piece past an `owner` gate needs a `PASSED` record with `owner_words`; a record with `words_source_strength: attested` passes but is listed in the next briefing under "gates recorded in your name" so a forged or mistaken one is seen within a day. A `check` gate is `REFUSED` while any claim is UNSUPPORTED. Gate records are append-only.

`kind: ruling` (KH-48): `rul_id`, `subject` (normalised key, for example `deadline:<obligation id>`), `statement`, `value` (date or text), `owner_words`, `source` (file and line, message id, or chat date), `effective`, `supersedes`, `expires`. `kind: ruling_block`: the statement that was stopped, the ruling it contradicted.

## 10 Owned-event entry and write-attempt log (KH-23, KH-20, KH-37, KH-38)

`kind: owned_event` (events, not rows that change)

| Field | Content |
| :-- | :-- |
| `own_id`, `event` | `CREATED`, `UPDATED`, `DELETED` |
| `calendar_id`, `event_id` | verbatim from the provider's response |
| `write_attempt_id` | the attempt that did it |
| `readback` | the event was read back after the write and matched: yes/no |
| `summary_hash`, `source_evidence` | what the event says and the proposal, ruling or owner words behind it |
| `organ` | on whose calendar remit |

Delete rule: `cal.delete_own_event` is allowed only if a `CREATED` record with `readback: yes` exists for the same `calendar_id` and `event_id`, no `DELETED` follows it, and the store verifies from its first line. A broken chain refuses every delete.

`kind: write_attempt` (one per attempt, allowed or not)

| Field | Content |
| :-- | :-- |
| `wa_id`, `requested_operation` | the name as requested, even if unknown |
| `caller` | run id, seat, organ and `--as` actor, job id if unattended |
| `target` | `item_id` and external id; channel path for blocks; list and task id for to-dos |
| `args_digest` | hash of the arguments, plus a redacted summary (no bodies, no addresses) |
| `decision` | `ALLOWED`, `REFUSED`, `DRY-RUN` |
| `rule` | the allowlist row that allowed it, or the refusal reason: `not-on-allowlist`, `unknown-operation`, `not-owned-event`, `has-attendees`, `recipient-not-owner`, `label-missing`, `evidence-unresolved`, `no-grant`, `ledger-chain-broken`, `cowork-seat` |
| `approval_source` | `grant:<row>` (standing), `job:<id>` (declared write approved at job creation), `owner:<gate or ruling id>`, or `denied` |
| `plan_token` | one-time token given to the session for the connector call |
| `result` | `ok`, `error:<text>`, `not-attempted`, `unconfirmed` (plan issued, no confirm came back) |
| `provider_ref`, `readback` | response id; state read back and matched |

Links: `owned_event.write_attempt_id -> write_attempt`; `proposal_outcome.write_attempt_id -> write_attempt`; a `write_attempt` with `result: unconfirmed` older than one run is reported in the briefing.

## 11 Project item (KH-27 to KH-31)

One Markdown file per item, YAML front matter then free prose. Not append-only. Round-trip must be byte-identical on a no-op.

Common front matter: `id`, `type`, `project`, `title`, `status`, `source` (document path or item id; required for anything dated), `created`, `owner_organ`, `links` (ids of related items, to-do ids, calendar event ids).

| Type | Extra fields |
| :-- | :-- |
| `milestone` | `target`, `next_action`, `depends_on`, `verified` (date and artifact) |
| `obligation` | `due`, `due_basis` (source text), `owed_to`, `recurrence` (rule, or none), `occurrences` (dated list with state), `todo_id`, `cal_event_id` |
| `budget_line` | `amount`, `currency`, `ceiling`, `committed`, `paid`, `evidence` (receipt or booking path); the harness totals, it never pays |
| `harvest_track` | `activity`, `track` (name), `target`, `after` (artifact path, or `none-because: <reason>`), `state` computed: `UNHARVESTED` / `HARVESTED` / `NONE-RECORDED` |
| `decision` | `decided`, `decided_by`, `reasoning`, `revisit_if` (text), `revisit_on` (date or machine-checkable condition, optional), `revisit_raised` |
| `risk` | `likelihood`, `impact`, `mitigation`, `owner`, `early_warning`, `evidence` |

`kind: estate_index_entry` (the read-only index over the owner's existing project files): `path`, `line`, `parsed_as`, `value`, `file_declares_stale`, `superseded_by` pointer, `parse_confidence`, `read_at`. Not a copy of the file; a pointer with what was understood.

## 12 Run, step, spend, briefing

`kind: run`: `run_id`, `job_id` or `manual`, `trigger` (`schedule`, `manual`, `catchup`), `command`, `inputs` (hashes), `started`, `state` (`RUNNING`, `DONE`, `FAILED:<stage>`, `STOPPED`, `STALE`), `last_step`, `outputs` (hashes), `seat`, `organ`.
`kind: schedule_event`: `job_id`, `due_at`, `outcome` (`ran`, `caught-up`, `skipped-past-cutoff`), `missed_count`, `missed_times`.
`kind: stand_down`: `cause`, `source`, `since`, `notice` (`brf_id`, chat `wa_id`), `streak`.
Fields beyond the minimum, written by RUN and GW: `run` also carries `declared_writes` (paths under the data root the step may write), `reason` and `supersedes` (the `seq` of the run record it replaces); a run's state also takes `STALE` and `FAILED:start`. `schedule_event` also carries `run_id` (the run it started, null when none) and its `outcome` also takes `registered` (the first look at a job; `due_at` is that moment). `stand_down` also carries `notice_day` (the local date of the notice) and its `notice` is `{file, channel}`; a recovery is `kind: stand_down_cleared` with `source`. `spend` is written to `spend.jsonl` with `outcome` (`ok`, `abstained`, `error`), `reason` and `escalations` (each `{from, to, reason}`); `route` also takes `stub`; the spend id is `<run_id>/call-<n>`; a task that no route may run is a `route_refused` row, not a spend row. `quality` rows (`quality.jsonl`): `task_type`, `model`, `version`, `caught`, `of`, `threshold`, `measured`. `artifact` rows (`artifacts.jsonl`): `path` under the data root, `sha256`, `run_id`, `inputs` (hashes). `search` rows (a search log): `query`, `index`, `date`, `count`, `decision`.
`kind: skill_step`: `step_id`, `skill`, `version`, `pin`, `tree_hash_expected`, `tree_hash_found`, `licence`, `mode`, `inputs`, `declared_outputs`, `found_outputs`, `state` (`PLANNED`, `DONE`, `FAILED:<reason>`, `REFUSED:<reason>`), `brief_check`, `spend_ids`, `commercial_run`.
`kind: spend`: `spend_id`, `run_id`, `task_type`, `route` (`local`, `cli`), `model`, `version`, `tokens_in`, `tokens_out`, `cost` (number or `unknown`), `cap_before`, `cap_after`, `probe`, `truncated`.
`kind: briefing`: `brf_id`, `for_date`, `tz`, `text_ref`, `sections` (each with the record ids it was built from), `not_checked` (receipt ids), `verified` and `relayed` (two lists of statement ids with their artifacts), `gates_in_owner_name`, `instruction_like_seen`, `delivered` (outbox path, write attempts).

## 13 Link map

- reader item -> read receipt -> run
- obligation proposal -> reader item(s); proposal outcome -> proposal, write attempt
- write attempt -> run; owned event -> write attempt
- claim row -> piece, draft hash; citation check -> claim row(s), index response blobs, sidecar passage; support judgement -> claim row, citation check, calibration run, spend
- rewrite check -> piece, skill step; rewrite decision -> rewrite check; AI-use entry -> piece, skill step, spend, rewrite check; disclosure note -> AI-use entries
- gate -> piece, ledger head, runs, owner words source (reader item or attestation); ruling -> its source
- project item -> source document, to-do id, event id; existing-practice index entry -> file and line
- briefing -> every record id behind each line
- everything -> run

## 15 Memory wiki records (KH-57, KH-58; increment M)

Component `MW`. Format of the vault and its pages: `spec/memory-wiki.md`. Stores: `wiki/atoms.jsonl` and `wiki/ops.jsonl` under the data root. The vault is a readable view; these records and the raw sources rebuild it.

`kind: wiki_atom`: `atom_id` (`atm-`), `page` (vault path), `text`, `source_id`, `source_hash` (12 hex digits of the raw file's SHA-256), `locator` (`{type: page, value: N}` or null), `tag` (`quote`, `paraphrase`, `inferred`), `status` (`VERIFIED` or `RELAYED`, as at ingest), `checks` (codes of findings that did not reject it), `ingest_id`, `spend_id` (the gateway call that produced it).
`kind: wiki_atom_rejected`: `source_id`, `locator`, `text`, `tag`, `reasons` (finding codes), `ingest_id`, `spend_id`. A statement the checks refused; it is on no page.
`kind: wiki_page`: `page`, `title`, `atom_ids` (in page order), `see_also` (titles), `updated` (date), `render_sha` (SHA-256 of the page as written), `ingest_id`. The latest record for a `page` is the page.
`kind: wiki_op`: `op_id` (`wop-`), `op` (`ingest`, `query`, `lint`, `rebuild`), `subject`, `counts`, `findings` (lint: each with code, page, detail), `not_checked` (each with its cause), `spend_ids`, `write_attempts` (`wa_id` of each page write), `log_hash`.

Link map: atom -> ingest op, spend, raw source (by id and hash); page -> atoms, ingest op; lint finding -> page, atom; write attempt -> run.

## 14 Ingestion (KH-62, KH-65)

`ingest.jsonl`, written by IN. Every record carries `run_id`, `component: IN` and `harness_version`.

`kind: ingest_claim` (one per deposit): `claim_id`, `claimant`, `deposit` (folder name), `claimed_at`, `manifest` (`file`, `sha256`, `class: K`, or null), `files` (each `file`, `sha256`, `size`, `kind` of pdf, epub, audio, video, empty or other, and `class` A to K).

`kind: ingest_item` (one per deposited file, after its gates): `file`, `sha256`, `class`, `deposit`, `claim_id`, `disposition`, `identity` (VERIFIED, MISMATCH, UNVERIFIABLE or null), `identity_reasons`, `reasons`, `dedup` (clean, EXACT, DUPLICATE, POSSIBLE, HELD), `duplicate_of`, `keeper`, `jaccard`, `record_key` (the reference manager's key), `shelf`, `shelved_path`, `topic`, `notes`, `unsure`, `gates` (refusal, dedup, identity, name, extraction, receipt), `pages` (sidecar pages), `source_pages`, `from_ocr` (true on the record written when a finished OCR file is handed back), `ocr_status` (that record only), `from_transcription` (true on the record written when a finished transcription is handed back), `transcription_status` (that record only), `wanted` (`authors`, `title`, `citation`, `url`: a work to acquire by hand).

`disposition` is one of: `INGESTED`, `DUPLICATE-EXACT`, `DUPLICATE-NEAR`, `DUPLICATE-HELD`, `REFUSED`, `HELD-IDENTITY`, `HELD-NAME`, `HELD-NO-TITLE`, `HELD-WRITE`, `SHELVED-UNCATALOGUED`, `QUEUED-OCR`, `QUEUED-TRANSCRIPTION`, `HELD-TRANSCRIPTION` (a recording that could not be transcribed, or whose transcript sidecar failed the hand-back checks).

`kind: ingest_receipt` (one per ingested file): `rcpt_id`, `file`, `record_key`, `sha256`, `title` (as the reference manager shows it), `shelved_path`, `arms` (`record`, `attachment`, `shelf`, `residue`; each `ok` or what differs).

`kind: ingest_report`: `report_id`, `since`, `until`, `ingested`, `acquire`, `needs_a_look`, `text_ref`.

Links: `ingest_item.claim_id -> ingest_claim`; `ingest_receipt.record_key` and `ingest_item.record_key -> the reference manager's item`; each reference-manager write is also a `write_attempt` in `writes.jsonl` (section 10).
