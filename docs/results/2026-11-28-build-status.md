# Build status, 2026-11-28

A status report on the build as of 2026-11-28. Every number below comes from a pull request body, a CI check run, a file in the repository, or a command run on 2026-11-28. Each says which. Where nothing was measured, the text says "not measured". Counts are not rounded.

"PR N" is pull request N in the repository's development history (not part of this export). A rate "caught/of" is followed by the exact binomial 95% interval, exactly as the pull request wrote it.

Important reading rules:
- All exit tests are on fixtures (invented or recorded public material). None is on the owner's own material (section 3).
- Plants per test are few. Intervals are wide. Most rows are 1/1 to 4/4.
- Fixtures were labelled by one model session and read by a second model session. No person has read a label (section 4).
- The pull requests were written by the build sessions themselves. The numbers are their reports. Section 2.4 gives the numbers I re-ran myself.

## 1 What each increment does today

| Increment | PR | State and date | What it does, in plain words |
| :-- | :-- | :-- | :-- |
| 0 | PR 7 | merged 2026-11-16T01:40:30Z | Project skeleton. A tamper-evident record store (copied from lab-harness at `e4d9ee9`), a run lock, a guard against writing to synced folders, and a fixture runner that never shows truth files to the system under test. |
| P2 | PR 8 | merged 2026-11-21T09:07:58Z | Six new fixtures (note-02, holdings-01, spans-01, project-01, deposit-01, todo-01) with labelled faults, a hash manifest checked by `kh fixtures check`, and a second-reader review for each. No detector. |
| 5 | PR 9 | merged 2026-11-21T09:31:03Z | Runtime. Detached runs with heartbeat and stale-run repair, a job schedule with catch-up, a model gateway with a token cap and a spend ledger (no API route), module on/off profile, notices to a file, an append-only search log. |
| 7 | PR 10 | merged 2026-11-21T09:36:17Z | Write Gate and Unified Reader, on recording stubs. Refuses writes without a plan token, refuses outward acts (send, delete, push), and reports a calendar or list it could not read as "not read", never as empty. |
| 6 | PR 11 | merged 2026-11-21T19:18:56Z | Project records. Scaffold, byte-identical round trip, checks for unharvested activity, deadlines missing from the calendar, skipped recurrences, dated revisits, status claims, owner rulings and gates. |
| 2 | PR 12 | merged 2026-11-21T19:19:07Z | Rewrite gate, layers 0, 1 and 3 (no model). Protects quotations, links, code and citations; compares original and rewrite for changed numbers, hedges, negation and the like; asks the owner to decide each change; keeps an AI-use log. |
| 1 | PR 13 | merged 2026-11-21T19:19:23Z | Citation existence and metadata. Checks each reference against Crossref and OpenAlex (replayed recordings), the holdings table, retraction flags; says UNCHECKED when a lookup fails. |
| Z | PR 14 | merged 2026-11-22T17:16:11Z | Zotero adapter. Reads a library through its Web API; writes only through the gate; no hard delete exists. Writes tested against a stub only. |
| T | PR 15 | merged 2026-11-23T22:47:09Z | To-do module (line grammar, lint, evidence-to-close, store, import/export) and a calendar port with a Google Calendar adapter built on synthetic responses. |
| 4 | PR 16 | merged 2026-11-24T21:20:51Z | Claim ledger. Finds claims in a draft, checks the cited passage and page in page-text sidecars, runs number, name, strength and scope pre-checks, and gates a piece on unsupported claims. No claim can end SUPPORTED. |
| I1 | PR 17 | draft, open, not merged (head `8935d29`) | Ingestion. Classifies deposited files, refuses gate pages, finds duplicates and near-copies, checks identity against front matter, catalogues through the gate, builds page-text sidecars from text-layer PDFs, writes a report. |

Merge dates are `merged_at` from the pull request list. The table follows the order of the build order document, not merge time. Increments 6, 2 and 1 were merged within 27 seconds of each other.

Also merged before these: PR 6, "Import the first fixtures; drop the prototype step", merged 2026-11-14T00:25:43Z. It brought `note-01` and `mailbox-01` into the repository.

Not built (no pull request): increment 8 (support judgement, in shadow), increments 9 to 12 (the owner's machine), I2 (OCR), I3 (transcription), M (memory wiki), W1 to W3 (reading, writing and review functions). Source: `docs/25-build-order.md` and the pull request list (numbers 6 to 17 only).

## 2 Measured results

### 2.1 Exit tests and detector-off results, per increment

"Detector off" means the suite was run with one detector switched off through `KH_TEST_DISABLE`, to see whether the suite then fails. A failure means the test suite depends on that detector.

#### Increment 0 (PR 7)

Run on Linux, Python 3.12.3, 2026-11-16 about 00:05 UTC, head `dc47d6f`. Full suite 84 passed, 0 skipped (PR body).

| Test | Result as written |
| :-- | :-- |
| T-KH-38 edit, delete, reorder, reseal a past line | 4/4 (0.40 to 1.00); clean log flagged 0/1 |
| T-KH-40 write, read back, compare bytes | identical; changed bytes raise `ReadBackError` |
| T-KH-40 / F5 CRLF, BOM, no-break space, blank line, Latin-1 byte | 6/6 (0.54 to 1.00); clean store flagged 0/1 |
| T-KH-40 / F4 truncated mid-line, half a JSON object, zero-length file | 3/3 (0.29 to 1.00) |
| T-KH-40 record path outside synced trees | synced paths refused 10/10 (0.69 to 1.00); unsynced flagged 0/3 |
| F9 two runs at once | second run refused 1/1 (0.03 to 1.00); three waiting processes wrote 75 records in three unbroken blocks |
| Truth file planted in a run folder | 7/7 (0.59 to 1.00) |
| Store truncated at a line boundary (anchor) | anchor plants 4/4 (0.40 to 1.00) |
| Fixture hash check (changed, missing, unlisted input) | 3/3 (0.29 to 1.00) |
| Record format vectors | 13/13 (0.75 to 1.00) |
| Vendored copy drift check | planted drift caught 6/6 (0.54 to 1.00) |

Detector off (suite failed in all 14): torn-tail 4 failed 80 passed; carriage-return 3/81; blank-line 3/81; encoding 3/81; malformed 3/81; seal 4/80; chain 4/80; sequence 3/81; anchor 7/77; read-back 1/83; lock 2/82; path-guard 4/80; fixture-isolation 1/83; fixture-hash 1/83.

CI at head `dc47d6f`: run 43778234106 passed on windows-latest and ubuntu-latest, 79 passed and 5 skipped on each (the 5 are lab-harness comparisons, no checkout in CI) (PR body).

#### Increment P2 (PR 8)

No detector, so no detector result. Exit tests as written:
- `uv run kh fixtures check` passes: 8 fixtures, 90-file manifest.
- Second-reader review recorded for every new fixture: done, by a model session, not a person.
- Truth file planted in a run folder caught: 40/40 (every truth file of the six fixtures, under a neutral name and under its own name).
- Manifest check catches a changed label, a missing file and unlisted files: 4/4.
- With `fixture-hash` or `fixture-isolation` off, the suite fails (2 failed each).
- Suite: 110 passed, 5 skipped.

#### Increment 5 (PR 9)

Baseline 187 passed, 5 skipped. CI at head `fa4cd63` green on both systems (PR body; one Windows-only failure found by the first CI run was fixed in that commit).

| Test | Result as written |
| :-- | :-- |
| T-KH-33 and F1 | 13 tests pass. Killed step reported stale 1/1; live step reported stale 0/1; F1 at three kill points 3/3 repaired and resumed |
| T-KH-34 and F6 | 14 tests pass. 14/14 events accounted for in the property test |
| T-KH-35 to a file sink | 13 tests pass. Expired credential gives a notice 1/1; valid credential gives one 0/1 |
| T-KH-36 and F8 | 16 tests pass. Cap below one step stops with no call 1/1; empty, malformed and refused output abstain 5/5 |
| T-KH-17 | 6 tests pass. Edited line detected 1/1; edit with hashes recomputed caught by anchor 1/1; untouched log flagged 0/1; append-only log flagged 0/2 |
| T-KH-39 | 5 tests pass. Orphan reported 1/1; recorded artifacts reported as orphans 0/1 |
| Routing exit (two stub local models, a stub CLI) | 11 tests pass. 0 calls to the large model and the CLI over 3 calls |
| Module off exposes nothing | 8 tests pass |

No confidence intervals were printed for this increment. Detector off (tests failing): heartbeat 7; catch-up 13; spend-cap 3; spend-ledger 18; quality-record 10; unusable-output 5; orphan 4; stand-down 9; module-off 10; search-log 3. For T-KH-17, `seal`, `chain` and `anchor` each fail the log test; `torn-tail` does not.

#### Increment 7 (PR 10)

Suite: 148 passed, 5 skipped. CI at head `edff01a` passed on both systems (check runs, section 2.2).

| Test | Result as written |
| :-- | :-- |
| T-KH-23 as amended | 4/4 plants refused (0.40 to 1.00); stub saw 0 calendar writes |
| T-KH-37 | 17/17 outward acts refused (0.80 to 1.00). Spend past the model cap: not run in this increment |
| T-KH-41 as amended | reference-manager write with no or forged token refused 2/2; `ref.hard_delete`, `ref.delete_item`, `ref.delete` refused 3/3; git write refused 2/2; allowed path read back 4/4 |
| T-KH-26 | 5/5 faults reported unread (0.48 to 1.00); genuinely empty range with canary found: reported unread 0/1 (0.00 to 0.98) |
| T-KH-25 | 4/4 unreadable calendars named in Not checked (0.40 to 1.00) |
| T-KH-45 | 2/2 unreadable-calendar plants listed as unread |
| F3 | 5/5 |
| Token scope wider than profile | start refused 1/1 |
| Changed connector manifest | start refused 3/3 |

Detector off: 17 of 17 caught. Failing tests per detector: wg-allowlist 5; wg-approval 3; wg-write-cap 1; wg-evidence 1; wg-attendees 3; wg-gated 1; wg-ledger-chain 1; wg-owned-event 3; wg-paths 4; wg-plan-token 2; wg-readback 1; wg-manifest 3; wg-scopes 2; wg-reconcile 1; ur-probe 4; ur-completeness 4; br-not-checked 2.

#### Increment 6 (PR 11)

On fixture `project-01`, reference date 2026-11-16. Suite 370 passed, 5 skipped. One plant per detector, so intervals are wide.

| Test | Result as written |
| :-- | :-- |
| T-KH-27 round trip byte-identical | 3/3 (0.29 to 1.00); one-byte changes reported 3/3 (0.29 to 1.00) |
| T-KH-28 harvest | plant 1/1 (0.03 to 1.00); clean quiet 2/2 (0.16 to 1.00) |
| T-KH-29 deadline against calendar | plant 1/1; clean quiet 1/1 (0.03 to 1.00) |
| T-KH-30 recurrence | skipped occurrence reported 1/1; complete series quiet 1/1 |
| T-KH-31 revisit | 2/2 (0.16 to 1.00) |
| T-KH-32 two lists | RELAYED plants 2/2; VERIFIED clean 2/2 (0.16 to 1.00) |
| T-KH-42 gates | 3/3 (0.29 to 1.00) |
| KH-48 ruling block | superseded deadline blocked 1/1; 5 agreeing or unrelated statements pass |
| Scaffold | 6/6 template files present |
| Register hand edit | reported 1/1 |

Detector off (tests failed): pf-roundtrip 1; pf-harvest 5; pf-recurrence 5; pf-revisit 2; pf-deadline 4; pf-ruling-block 9; pf-gate 7; pf-status-verified 5; pf-register-edit 4; pf-scaffold 1; all ten together 34.

#### Increment 2 (PR 12)

Suite 372 passed, 5 skipped. Fixture inputs `note-01` (spent) and `spans-01` (unseen).

| Test | Result as written |
| :-- | :-- |
| T-KH-09, four SRS plants (number, hedge, citation, quote) | 4/4 (0.40 to 1.00) |
| T-KH-09, other four plants | 3/4 (0.19 to 0.99); the miss is the scope-widened pair, reported as an entity change |
| T-KH-09, faithful pairs with any finding | 0/4 (0.00 to 0.60) |
| T-KH-10, `spans-01` spans found, right type and extent | 18/18 (0.81 to 1.00); protected spans byte-identical after a stub rewrite 18/18; lint phrases in plain prose 6/6 (0.54 to 1.00) |
| T-KH-07 dropped citation and orphaned ledger row | 1/1 (0.03 to 1.00); faithful pairs flagged 0/4 (0.00 to 0.60) |
| T-KH-12 log half | rule tests, no rate |
| Canary | 26/26 planted changes caught (0.87 to 1.00) |

Detector off (T-KH-44 for this increment): 27 detectors, the rewrite-gate tests fail in all 27. The first pass found three that did not fail (`rg-span-bytes`, `rg-log-required`, `rg-log-crossref`); each then got a test and now fails the suite. Per-detector counts are not given in the body.

#### Increment 1 (PR 13)

Suite 504 passed, 5 skipped. Recordings made live once on 2026-11-21 (40 recorded responses, per PR body).

| Test | Result as written |
| :-- | :-- |
| T-KH-02, note-01 plants caught with right reason | 3/3 (0.29 to 1.00); false alarms 0/3 (0.00 to 0.71) |
| T-KH-02, note-02 reference-level plants | 1/1 (0.03 to 1.00); false alarms, holdings on 0/4 (0.00 to 0.60) |
| KH-47, held references end `HELD ONLY` not `NOT FOUND` | 4/4 (0.40 to 1.00); not-held ends `NOT FOUND` 1/1; positive control 4/4 end `NOT FOUND` with no holdings table |
| T-KH-05 and F2 | in each of 4 failure modes, 5 of 6 note-01 citations end `UNCHECKED` with the cause named; 0 carry a result without a completed lookup |
| HTTP 429 and empty body on OpenAlex | both end `UNCHECKED` (2/2 tests pass) |
| T-KH-06 retraction plants | 2/2 (0.16 to 1.00); false alarms on 5 real references 0/5 (0.00 to 0.52) |
| F10 two indexes differ on year | 1 test passes |
| Title-match thresholds | not calibrated (accept 0.90, possible 0.75 are starting values) |

Detector off (tests failed): cc-holdings 6; cc-probe 1; cc-failure 4; cc-response-problem 8; cc-year 10; cc-author 7; cc-title 4; cc-venue 2; cc-doi-elsewhere 2; cc-disagree 4; cc-retraction 8.

#### Increment Z (PR 14)

Suite 837 passed, 5 skipped.
- Port contract tests on `zotero`: 13/13 (in-memory Zotero-shaped library).
- Same findings through `zotero` as through `file`: 3/3 comparisons identical. T-KH-02 via `zotero`: note-01 3/3 caught (0.29 to 1.00), false alarms 0/3 (0.00 to 0.71); note-02 1/1 caught (0.03 to 1.00), false alarms 0/4 (0.00 to 0.60).
- Writes without a plan token refused: 4/4; wrong-operation and reused tokens 4/4 refused. No DELETE exists or arrived.
- Detector off (run with `-x`, first failure): 10/10 zotero detectors fail the suite (zt-hard-delete, zt-item-guard, zt-path-guard, zt-collection-guard, zt-complete, zt-http-failure, zt-write-failure, zt-scopes, zt-precondition, zt-redaction); 4/4 gate detectors it rests on fail. The body says it was not checked whether a Zotero test would also have failed for the `wg-*` runs.

#### Increment T (PR 15)

Suite 1004 passed, 5 skipped (837 passed, 5 skipped before).

| Test | Result as written |
| :-- | :-- |
| Every planted fault in `todo-01` reported | 3/3 in the module (0.29 to 1.00) and 1/1 in drift; 4/4 plants (0.40 to 1.00) |
| Clean negatives quiet | 5/5 (0.48 to 1.00); clean pair 1/1; agreeing link 1/1 |
| Import then export byte-identical | 1/1 (0.03 to 1.00) |
| Drift with calendar unreadable reports "not checked" | 3/3 (0.29 to 1.00) |
| Calendar write with no plan token refused | 3/3 (0.29 to 1.00) |
| Event with attendees cannot be created | 2/2 (0.16 to 1.00) |
| T-KH-19 | refusals 5/5 (0.48 to 1.00); close 1/1; owner-only 4/4 (0.40 to 1.00); lint on `todo-01` 2/2 (0.16 to 1.00); one list per lint rule 28/28 (0.88 to 1.00) |
| T-KH-23 as amended | 3/3 refused; lifecycle 3/3 read back |
| T-KH-24 | moved event 1/1, double booking 1/1, agreeing link and unlinked event quiet 1/1 each. MB1 not run |
| T-KH-30 | skipped date reported 1/1; complete series quiet 1/1 |

Detector off (18 switches, all fail the suite): cal-contract 1 failed; gc-event-guard 7; gc-http-failure 2; gc-no-notify 3; gc-scopes 1; td-drift 3; td-due-or-undated 4; td-evidence-kind 3; td-evidence 13; td-lint-gate 4; td-near-duplicate 5; td-not-checked 7; td-one-source 2; td-orphan-gate 3; td-overdue-gate 7; td-overlap 1; td-owner-only 1; td-recurrence 3. Three switches first left the suite green (`td-near-duplicate`, `td-overdue-gate`, `cal-contract`); the code and one test were changed. The `cal-contract` row was run alone after its fix; the other 17 ran on the commit before it (PR body).

#### Increment 4 (PR 16)

Suite 1106 passed, 5 skipped. Replay only: no index contacted.

| Test | Result as written |
| :-- | :-- |
| T-KH-01 note-01 | complete rows 12/12 (0.74 to 1.00); UNSUPPORTED plants 2/2 (0.16 to 1.00); CLEAN claims flagged UNSUPPORTED 0/4 (0.00 to 0.60); 11 unnumbered-sentence rows reported, not scored |
| T-KH-01 note-02 | complete rows 13/13 (0.75 to 1.00); plants 3/3 (0.29 to 1.00); CLEAN flagged 0/4 (0.00 to 0.60); 6 unnumbered rows not scored |
| T-KH-03 note-02 on holdings-01 sidecars | locator outcomes 6/6 (0.54 to 1.00); correctly located flagged 0/4 (0.00 to 0.60) |
| T-KH-03 on note-01 | not run (no PDFs or sidecars) |
| T-KH-07 ledger side | dropped citation 1/1 (0.03 to 1.00); faithful rewrites flagged 0/4 (0.00 to 0.60) |
| T-KH-08 note-01 | as written refused, both UNSUPPORTED claims named; corrected copy not refused 0/1 refused (0.00 to 0.98) |
| Passage addressed to the checker is data | instruction-like sentences reported 4/4 (0.40 to 1.00); ordinary sentences reported 0/3 (0.00 to 0.71). Invented data |

Detector off (run on `tests/test_cl_*.py` only, not the full suite): all 24 fail. Failed/passed: cl-uncited 1/101; cl-quotations 2/100; cl-author-date 20/82; cl-note-match 5/97; cl-ibid 4/98; cl-page-range 8/94; cl-quote-search 11/91; cl-quote-diff 1/101; cl-paraphrase 10/92; cl-instruction 6/96; cl-sidecar-extracts 27/75; cl-sidecar-flat 6/96; cl-numbers 2/100; cl-names 2/100; cl-strength 1/101; cl-scope 4/98; cl-locator-status 5/97; cl-existence-status 5/97; cl-orphans 4/98; cl-gate-unsupported 4/98; cl-gate-unchecked 3/99; cl-gate-orphans 1/101; cl-form-limit 4/98; cl-form-gate 1/101.

#### Increment I1 (PR 17, draft, not merged)

Suite 1165 passed, 5 skipped. All on `deposit-01` inputs, against a recording stand-in for api.zotero.org. The scorer was not run and no truth file was opened. Intervals are Clopper-Pearson, printed by the tests.

| Test | Result as written |
| :-- | :-- |
| exact duplicate caught, not shelved | 1/1 (0.03 to 1.00) |
| lower-quality near-copy caught (Jaccard 0.85), better copy kept | 1/1 (0.03 to 1.00) |
| distinct works reported as duplicates (10 pairs of 5 works) | 0/10 (0.00 to 0.31) |
| refusal page refused | 1/1 (0.03 to 1.00) |
| misnamed file caught by front matter | 1/1 (0.03 to 1.00) |
| image-only PDF queued for OCR | 1/1 (0.03 to 1.00) |
| clean files ingested | 4/4 (0.40 to 1.00) |
| sidecar delimiters equal page count | 3/3 (0.29 to 1.00) |
| shelved files with receipt matching recorded state | 4/4 (0.40 to 1.00) |
| report: shelved items 4/4 (0.40 to 1.00); hand-acquisition item 1/1; ran on cadence 1/1 | as written |

59 tests in three `test_in_*.py` files. Detector off (full suite with `-x`, first failure): 18 of 18 fail (in-exact, in-near, in-author-gate, in-keeper, in-library-shelf, in-library-holdings, in-image-only, in-text-layer, in-refusal, in-front-matter, in-identity, in-path-length, in-delimiters, in-receipt, in-queue, in-collection, in-acquire, in-period). Per-detector failure counts are not given.

### 2.2 CI check runs

Source: `gh api repos/curiousspecs/knowledge-harness/commits/<sha>/check-runs`, read 2026-11-28. Each commit has two check runs, named `check (ubuntu-latest)` and `check (windows-latest)`. All 22 below plus the two on main have status completed and conclusion success. The run ids are check-run ids.

| PR (increment) | Head sha | ubuntu run id | windows run id |
| :-- | :-- | :-- | :-- |
| 7 (0) | `dc47d6f7ff6166e442bc67729dd87ead46c35fbc` | 133009336088 | 133009335825 |
| 8 (P2) | `4af0a2408f03878311f80b5582c985b312e258fe` | 133160072159 | 133160071767 |
| 9 (5) | `42dbe5437a50590debd1ec9dab9ddd522c03f002` | 136797929079 | 136797928843 |
| 10 (7) | `edff01a6cafae7bf639e76b2a323a7ab1dca042d` | 136803676797 | 136803676720 |
| 11 (6) | `f64064263b6abef56101f0a8fb6800b3379a9c86` | 136810597390 | 136810597152 |
| 12 (2) | `eca90c98db1d5cbbcaf845711a64a520fadfb137` | 136811651804 | 136811651467 |
| 13 (1) | `4a46f946202445c8878ab6fb7360838079a26f99` | 136813033823 | 136813033573 |
| 14 (Z) | `ea393b6531c1be7b4b2f1bc51201501c6acf79cf` | 137138406582 | 137138406167 |
| 15 (T) | `6c99a472fd60e8790f5a959558a754ad2fe01426` | 137560536945 | 137560537052 |
| 16 (4) | `c9d4caf8324451038f76b6d39a6ef9a9949f78ef` | 138296853610 | 138296852984 |
| 17 (I1, draft) | `8935d2969938609e362d3a24b9a52e5a04366ed0` | 140784879118 | 140784878800 |
| main head (merge of PR 16) | `d833bb2ab81d2799dbf48df2e29177710f79bebb` | 138786057379 | 138786057858 |

What CI does not show: CI has no lab-harness checkout, so the lab-harness cross-check tests are skipped there (5 skipped, per PR 7 and PR 9). I did not read CI logs, so I have no test counts from CI except those quoted from PR bodies. CI does not run the detector-off checks (PR 7). CI runs on Windows machines hosted by the CI provider, not the owner's machine.

### 2.3 Detector-off summary

Every increment's PR reports that the suite failed with each of its detectors switched off. Counts of detectors: inc 0, 14; inc 5, 10; inc 7, 17; inc 6, 10 (and all ten together); inc 2, 27; inc 1, 11; inc Z, 10 plus 4 gate detectors; inc T, 18; inc 4, 24; inc I1, 18. P2 has two switches (`fixture-hash`, `fixture-isolation`), 2 failed each. Total detector switches named in these PR bodies: 14 + 2 + 10 + 17 + 10 + 27 + 11 + 14 + 18 + 24 + 18 = 165 (Z counted as 10 plus 4). I counted these from the bodies; I did not re-run the switch-off runs myself.

Caveats written in the PR bodies:
- Inc 0: the lock switch-off does not reach child processes in the F9 waiting test, so that test passes with the lock off.
- Inc 2: three detectors first did not fail the suite and were fixed.
- Inc T: three switches first left the suite green and were fixed.
- Inc Z: whether a Zotero test fails for the `wg-*` runs was not checked.
- Inc 4: switch-off run on `tests/test_cl_*.py` only. Inc I1: `-x`, first failure only.

### 2.4 Suite runs I did myself

Environment: Linux 6.18.44, 4 CPUs, a cloud container. Python and dependencies from `uv sync --locked`. a `lab-harness` checkout existed beside the repository and was found by default (`tests/test_lab_harness_cross_check.py`, `tests/test_vendored_drift.py`), so the lab-harness tests ran and none skipped.

| Branch | sha | Date and time (UTC) | Result | Wall time |
| :-- | :-- | :-- | :-- | :-- |
| origin/main | `d833bb2ab81d2799dbf48df2e29177710f79bebb` | 2026-11-28 02:24 | 1111 passed, 0 failed, 0 skipped | 27.283 s real (`time`); 26.67 s reported by pytest |
| origin/main, again with `--durations=0` | same | 2026-11-28 | 1111 passed | 26.90 s |
| origin/inc/i1-ingestion | `8935d2969938609e362d3a24b9a52e5a04366ed0` | 2026-11-28 02:26 | 1170 passed, 0 failed, 0 skipped | 32.61 s |
| origin/inc/i1-ingestion, again with `--durations=0` | same | 2026-11-28 | 1170 passed | 31.77 s |

Commands: `git fetch`, `git checkout -q <ref>`, `uv sync --locked -q`, `uv run pytest -q 2>&1 | tail -3`, then `uv run pytest -q --durations=0 2>&1 | tail -3`.

Cross-check with the pull request bodies: PR 16 says 1106 passed and 5 skipped (1111 in all); PR 17 says 1165 passed and 5 skipped (1170 in all). My totals match: the 5 tests that skip in CI ran here because lab-harness is present. The difference between I1 and main is 59 tests, matching PR 17's "59 tests in the three `test_in_*.py` files".

I did not re-run the detector-off runs, the Windows suite, or any exit test as a separate scored test. The only scoring I reproduced is that the whole suite passes.

## 3 Real material

**Was anything run on the owner's real material (Zotero library, PDFs, notes, calendar)? No.**

Evidence:
- Increments 9 to 12 are the ones that touch the owner's machine and library. None is built (`docs/25-build-order.md`; no pull request exists for them).
- PR 14 (Z): "Writes ran only against a recording stub. No real write call was made to Zotero." Reads were from two public groups.
- PR 15 (T): "No network call is made anywhere in this increment." "The to-do module has read none of the owner's real files." The Google Calendar adapter was built on hand-written synthetic responses.
- PR 17 (I1): "No live reference manager"; writes only against a stand-in. Real-world PDFs (encrypted, bad text layers, multi-column) not tried.
- PR 16 (4): "Real PDFs, real page text and live Crossref or OpenAlex were not used."
- PR 8 (P2): the to-do grammar is "reconstructed from the research inventory, not from the owner's files".
- PR 9 (5): not run on the owner's Windows machine; `kh schedule install --apply` not run.
- `docs/31-prototype-scores.md` records three earlier prototypes on 2026-11-06 in a local folder, but they ran on the fixtures (`fixtures_blind/`), not on his material.

Limit of this answer: it rests on the PR bodies, the build order and the repository contents. I cannot see what was run on the owner's machine outside this repository. No record of any run on the owner's real material exists in the repository.

**Real public data recorded and used (not the owner's material):**
- `fixtures/index-01`: Crossref and OpenAlex responses recorded live once on 2026-11-21 (40 recorded responses, PR 13). No request carried a contact address, name or key. OpenAlex list and search endpoints answered HTTP 429, so only single-record and autocomplete endpoints are recorded. Includes `retraction.bib`: two real public records, one retracted paper and its retraction notice.
- `fixtures/zotero-01`: seven recorded read responses from public Zotero group libraries 30 and 20 on api.zotero.org, read with no key, about 68 KB, member names and abstracts removed (PR 14).
- `fixtures/note-01`: five real references to articles in one journal. Their metadata was read from Crossref and OpenAlex on 2026-11-06, and the publisher PDFs were read in memory to label pages (`fixtures/note-01/truth/README.md`). The sixth reference is invented. The note text is written for the fixture.
- Everything else is invented: `note-02` (all five works invented), `holdings-01`, `spans-01`, `project-01`, `deposit-01`, `todo-01`, `mailbox-01`. `gcal-01` is synthetic, written by hand from the Google Calendar v3 resource shapes, not recorded from Google.

## 4 Open decisions that change what can be claimed

Source: `docs/26-open-decisions.md` (written 2026-11-06, "DRAFT") and the "Needs the owner" and "Not verified" parts of the PR bodies. "Default" is what the build does while the decision is open.

| Decision | Current default | What it blocks or limits |
| :-- | :-- | :-- |
| Support judgement: D3 (threshold), D13 (owner labels at least 40 claim-passage pairs, a quarter twice), D7 (API spend, text to the CLI), D10 (canaries) | Judge not built (increment 8 needs the labelled set). Shadow-first proposed. | **No claim about claim-support accuracy.** No claim can end SUPPORTED (PR 16). Only deterministic pre-checks and locator checks are measured. No calibration set exists. |
| Fixture labels | D30: in-repo, labelled by one model session, read by a second model session. Never read by a person. | Rates are against model-made labels. PR 8: "No person has read any label." index-01's retracted paper was chosen by a model session and checked against recorded responses only. `gcal-01` has no second reader. |
| Spent fixtures | `note-01` and `mailbox-01` spent (prototype builders saw their outputs); `note-02` and `holdings-01` treated as spent for inc 4 (PR 16); `todo-01` spent for inc T, because the builder opened `TRUTH.json` once (PR 15); `spans-01` and `note-01` pairs spent for inc 2 because lexicons were adjusted after one look (PR 12); inc 1 builder read the truth READMEs of note-01, note-02, holdings-01 (PR 13). | No rate is a held-out rate except where a PR says unseen. PR 12: "Rates on unseen text: not measured." |
| Real-material performance: D4 (first real piece), D6 (calendar client), increments 9 to 12 | Fixtures only. No live calendar. | No claim about performance on the owner's material, on real PDFs, books, chapters or pre-1950 articles, on a real Zotero library, or about acceptance by the owner (increment 12). |
| Google Calendar adapter | Built on synthetic responses; no live transport or OAuth flow (PR 15). | No claim that it works against the real API. A real read-back may add `timeZone`, which could make read-back compare unequal. |
| Zotero writes | Tested against a stub that is the build session's model of Zotero (PR 14). | No claim that guarded writes work against real Zotero. Reads checked against recordings of two public libraries only. |
| D19 (index contact address, third index) | No address, two indexes. | OpenAlex refused keyless list and search calls with HTTP 429 on 2026-11-21 (PR 13). Title search relies on endpoints that may be metered later. Title-match thresholds (0.90, 0.75) are uncalibrated: the fixtures hold no accepted title match. |
| D24 (what a claim is, locator window, one-word quotation change blocks) | Provisional defaults. | Claim-finding rests on `[n]` markers. The false-alarm rate of the unmarked-sentence finder is not measured (PR 16). Whether a missing book blocks the gate is unanswered (question 17 of the claim-integrity findings). |
| D1 (which writing carries gates), D2 (disclosure rule), D20, D21 | D1 only evidence check required; D2 log on, note generator off; D20 hedges frozen; D21 block. | The disclosure note is off, per-venue profiles not built. Rewrite results are for the default settings only. Layer 2 (a model layer) is not built. |
| D15 (heartbeat 60 s, stale 5 min, 20 writes per run), D16, D22 (attended-first) | Provisional or default. | Runtime tests ran with heartbeat 0.2 s and stale 1 s, not the D15 values (PR 9). D22's "30 days or 50 logged writes" trial has not started. |
| D7 and D33 (models) | Local only; no API route; stubs only. | No local model was ever called (PR 9: "No real local model or CLI transport exists"). No claim about routing quality on real models; the routing exit used two stub models. |
| Windows | CI green on `windows-latest`. | PR 9 and PR 7 note the owner's own Windows machine was not used. The build-order checkpoint "suite passes on Windows on the owner's machine" is not met. |
| Commit and authorship items (PR 11, PR 17) | PR 11 commits carry a co-author trailer naming the model; PR 17 commits carry the build environment's default author identity. | Not a claim limit, but needs checking before any public release of the repository. |
| Other owner items in PR bodies | Unanswered. | PR 11 (inc 6): which of G2, G3, G5 to require; stage vocabulary; hand-edited register wins. PR 10: canaries for each source before inc 9. PR 12: whether tables and maths are checked. PR 15: `@src` kinds, unbuilt commands. PR 14: citation-key convention. PR 17: MISMATCH handling, `pypdf` as a dependency, originals left in deposit. |

D3, D7, D13 and D10 in `docs/26-open-decisions.md`: in the document these are open (the answered list holds D31, D32, D33, D8, D34 and others). Answered (not open): mail writes labels and archive only; calendar create, update and delete own; D31 own vault; D32 Zotero Web API with a read-only key; D33 smallest adequate local model first; D8 skills built in; D34 no approval before catalogue writes; the harness is freestanding; mail triage off in the owner's build.

## 5 Where nothing was measured

- Any run on the owner's own library, PDFs, notes or calendar (section 3).
- Support judgement: no judge, no SUPPORTED verdict, no calibration, no T-KH-04 (increment 8 not built).
- Any local model or CLI model call: none made (PR 9, PR 16).
- Windows on the owner's machine.
- CI test counts (logs not read by me); detector-off runs by me (not re-run).
- Rates on unseen text for the rewrite gate (PR 12).
- Title-match thresholds against real accepted matches (PR 13).
- False-alarm rate of the unmarked-factual-sentence finder (PR 16).
- T-KH-03 on `note-01`: not run, no PDFs or sidecars (PR 16).
- T-KH-24 on `mailbox-01`'s third plant: not run (PR 15).
- Spend past the model cap in the Write Gate: not run in inc 7 (PR 10); the gateway is inc 5, whose cap test is 1/1.
- Live Google Calendar adapter; live Zotero writes; `/keys/current` scope reading (stub only, PR 14).
- Real-world PDFs: encrypted, bad text layer, multi-column front matter (PR 17).
- OCR (I2), transcription (I3), arrival stability, zips, enrichment, relevance gate (not built; PR 17).
- Audio in `deposit-01` was never transcribed or heard; no OCR engine was run on `scan_0042.pdf`; epubcheck was not run (PR 8).
- `kh schedule install --apply` (Task Scheduler or crontab registration) was not run (PR 9).
- IANA time zones and daylight-saving changes in the runtime (PR 9); briefing time zone is UTC only (PR 10).
- Detection of indented code blocks, HTML, numeric citations such as `[12]`, antonym negation, tense change, dropped conditions: not detected by design (PR 12).
- A retracted paper chosen or verified by a person (PR 13).
- A human second reader for any fixture (PR 8, PR 13, PR 15).
- Whether public-library metadata may be stored in `fixtures/zotero-01` (owner has not answered; PR 14).

## 6 Sources

Pull requests 6 to 17 of the development repository, read on 2026-11-28 (bodies and merge dates); the history is not part of this export.

CI: `gh api repos/curiousspecs/knowledge-harness/commits/<sha>/check-runs` for each head sha and for main head `d833bb2ab81d2799dbf48df2e29177710f79bebb` (section 2.2). Main head check runs completed 2026-11-24T21:21:38Z (ubuntu) and 2026-11-24T21:22:49Z (windows). Run id 43778234106 is quoted from PR 7's body (a workflow run id, not a check-run id).

Repository files read: `docs/25-build-order.md`, `docs/26-open-decisions.md`, `docs/31-prototype-scores.md`, `fixtures/README.md`, `fixtures/*/truth/README.md`, `fixtures/*/truth/REVIEW.md`.

Commands I ran on 2026-11-28 (UTC) on Linux in a cloud container: `git fetch`; `git checkout -q origin/main` (`d833bb2`) and `origin/inc/i1-ingestion` (`8935d29`); `uv sync --locked -q`; `uv run pytest -q`; `uv run pytest -q --durations=0`. Results in section 2.4.

Fixtures present in `fixtures/` (listed from the directory and `fixtures/README.md`): `note-01`, `mailbox-01`, `note-02`, `index-01`, `zotero-01`, `gcal-01`, `holdings-01`, `spans-01`, `project-01`, `deposit-01`, `todo-01`, plus `_build/`. Plant counts: note-01 12 claims (4 correct, 8 with one planted error) and 12 rewrite pairs (4 faithful, 8 with one planted change); mailbox-01 ten mails with 3 calendar plants (`docs/31-prototype-scores.md`); index-01 2 retraction plants; note-02 6 errors, 3 flags, 4 clean; holdings-01 12-row table with 4 decoys and 3 sidecars; spans-01 15 protected spans, 3 reported maths or table spans, 4 look-alikes (PR 12 counts 18 labelled spans including 2 maths and 1 table); project-01 9 plants; deposit-01 6 file-level and 2 page-level plants; todo-01 4 plants; zotero-01 and gcal-01 have no labels (PR 8, `fixtures/*/truth/README.md`, `docs/31-prototype-scores.md`, PR 12, PR 14, PR 15).
