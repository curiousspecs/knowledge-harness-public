# One shared core with lab-harness, or two independent repos? (Stage 4, DRAFT)

Written 2026-11-06. The charter (section 7) set the test: generic lab-harness parts "become a shared core only if Stage 4 shows the fit; otherwise copy by design, not by import". This file applies that test with what is on disk today.

## 1 What I looked at

VERIFIED this session (opened or listed):
- lab-harness `docs/10-srs.md` (REQ-001 to REQ-038, QR-01 to QR-12), `docs/adr/0001-record-store.md`, `docs/re/openworker/FINDINGS.md` (sections 1 to 6 and Lessons).
- lab-harness source tree by listing: one package, `labharness.records` (six files, 895 lines by line count: `store.py`, `locking.py`, `pathguard.py`, `errors.py`, `__init__.py`, `__main__.py`), seven test files, `dependencies = []` in `pyproject.toml`. The last five commits by `git log` (read only): the newest code commit is "M0 skeleton and M1 append-only record store"; the rest are documents.
- ADR 0001's status line: "proposed (implemented in M1; awaits the owner's acceptance)".
- The knowledge-harness code folder exists with a `pyproject.toml`, `src/knowledgeharness/`, `tests/` (top-level listing only; three prototype builders are working there and I did not read their code).

Not looked at: the lab-harness record-store code itself (line counts only), its tests, its build plan, its risk register. So "the module works" is RELAYED from the ADR, which says each detection has a positive-control test.

The fact that decides most of this: **lab-harness has built exactly one generic component.** Everything else on the "common" list below exists as requirements on both sides and as code on neither.

## 2 Component by component

### 2.1 Genuinely common (same job, same rules, same failure it prevents)

| Part | lab-harness | knowledge harness | Built? | Common at what level |
| :-- | :-- | :-- | :-- | :-- |
| Record store: append-only, hash-chained, byte-exact, read-back, torn-tail refusal, refuses synced paths, one lock | REQ-007, 018, 019, 020; ADR 0001 | KH-40, KH-38, KH-17; RS in `21-architecture.md` | lab: yes. KH: no | Code and file format. The KH requirements add nothing the ADR lacks except an anchor for end-truncation, which the ADR itself names as a known gap |
| Spend ledger: one row per model call, probes included, cap named first, cap stops the run, cost "unknown" never empty | REQ-013, 014, 036; QR-08, QR-09 | KH-36, KH-43 | neither | Record shape and gateway rule. Caps differ: lab reads a grant and a per-spec cap; KH has no API spend permission, so its API cap is zero |
| Detached runs: progress file, heartbeat, run-id-named DONE / FAILED / STOP, status from files not process queries, stale detection | REQ-008, 009, 010, 029, 035 | KH-33, KH-39 | neither | Behaviour and marker format |
| Readiness and stand-down: probe each login, record every stand-down with cause, tell the owner the same day | REQ-011, 012, 025, 026 | KH-35, KH-26 (probe idea) | neither | The stand-down record and the notice rule. The six-link readiness chain is lab-specific |
| Owner's words as data: stored verbatim with date; a precondition decided by lookup with the query shown | REQ-006, 031 | KH-42, KH-48; GR | neither | The "owner record" type and the lookup-with-scope rule |
| Fixture discipline: a detector's null counts only after it caught a plant; calibration on the real path; suite fails with a detector off | REQ-004, 028; the PC column | KH-44, KH-04, KH-05 | neither | The runner: copy inputs only, hash fixtures, score, print rates. The fixtures share nothing |
| Pinned third-party copies: hash, refuse on change | REQ-017 | KH-15 | neither | A small hash-check function and registry row |
| Reporter tags: every statement VERIFIED / RELAYED / NOT ESTABLISHED with the time observed; nothing omitted | REQ-034, QR-03 | KH-32, KH-25 | neither | The statement record and the two-list rule |
| Census: counts come from one tested function | REQ-023 | implied by test plan section 5 | neither | A small function |

### 2.2 Only looks common

| Part | Why it is not the same thing |
| :-- | :-- |
| Gates | lab-harness gates guard a frozen spec: freeze hash, numbered amendments, repair versus redesign, "at most two redesigns", exploratory labels (REQ-001, 002, 032). The knowledge harness has no freeze; its gates are sign-off points on a draft, some decided by a check over a claim ledger, and the SRS amendment says ordinary writing has no gate format at all. Only the owner-words record is shared (listed above). Sharing gate logic would force one side's concepts on the other |
| Scheduling | lab-harness wakes to a queue of frozen experiments and must either start one or name what blocks each (REQ-026, 027: same-fault relaunch block). The knowledge harness runs recurring clock-time jobs with a missed-run cutoff (KH-34). A queue drainer and a cron-like table share a trigger and nothing else |
| "Every claim resolves to an artifact" | REQ-005 checks result claims against stored run artifacts and data splits. KH-01 to KH-04 check prose claims against page locators in library sources, with a calibrated judge. Same sentence, different machines |
| Isolation | lab-harness builds kits so a test subject cannot see the operator (REQ-003, 015, 016). The knowledge harness isolates a mail-reading stage from write tools and outward channels. Different threat, different mechanism |
| Notices | lab-harness assumption A2: notices are files, delivery is outside. The knowledge harness may send a chat message to the owner, with a write gate around it. The record is common; delivery is not |
| Location rule | lab-harness refuses synced folders for everything it touches. The knowledge harness keeps its own records outside synced folders but works on files inside the owner's tree through the owner's existing tools. The path guard applies to its stores only |
| Model gateway routing | Shared ledger row, but lab-harness pins a model hash per frozen spec (REQ-022) while the knowledge harness routes by a per-task quality record (KH-43) |

### 2.3 Not common at all
Kits and egress monitoring; freeze and amendment; scorers and blinding; benchmark splits (lab only). Unified Reader, Write Gate, owned-events ledger, obligation extraction, claim ledger, citation checks, rewrite gate, AI-use log, skill orchestration, project files (knowledge harness only).

By count of components in `21-architecture.md`: 3 of 13 (Record Store, Run Supervisor, Model Gateway and Ledger) are common in substance, parts of 4 more (the gate register's owner-words record, the reporter's statement tags, the fixture runner, the skill orchestrator's pin check) are common in shape, and 6 are not common.

## 3 Options

### A. One shared package
A third package (or `labharness` itself as a dependency) holding the record store first, then ledger, run supervisor, notices, fixture runner. Both harnesses import it.

- For: one fix lands once. One file format by construction. The owner reads one design.
- Costs for one person: a third thing to version and release, or a dependency from one private repo on another. Every change to the core must be tested against both consumers before either can move. Today that means freezing an interface from one implementation with one consumer and an ADR the owner has not yet accepted.
- Risks: (1) the core's shape is set by whichever harness built first, and the second bends to it (the gate and scheduler rows in 2.2 are where that would hurt); (2) a break in the core stops both harnesses at once, and the knowledge harness is meant to keep watch on dated obligations every day; (3) a third remote needs the owner to create it and a new push permission for it; (4) lab-harness works clean-room from its own `docs/` (C4); a shared package pulls knowledge-harness requirements into lab-harness's traceability matrix (QR-10) or leaves core code with no requirement behind it.

### B. Vendored copy
Copy the built module into `knowledgeharness` as its own subpackage, with a provenance header naming the lab-harness commit, and a small check that reports when the two copies differ.

- For: no new repo, no new permission, no coupling at run time; available today for the one module that exists; each harness can release alone. This is the charter's "copy by design, not by import".
- Costs: a fix must be applied twice. The copies will drift unless something watches.
- Risks: silent divergence of the file format, which matters because the format is evidence. Mitigated by the shared test vectors in option C.
- Licence: both are the owner's private code, so copying between them raises no licence question (the lab-harness licence file was not opened; [U] if it says otherwise).

### C. Two repos, one common spec
No shared code. A short common specification (the record envelope and chain, marker file names, the ledger row, the stand-down record, the owner-words record, the statement tags) plus conformance test vectors: fixed files with known hashes, a torn tail, a CRLF conversion, an edited line, that any implementation must accept or reject identically.

- For: full independence; the contract is explicit and testable; either side can be rewritten.
- Costs: everything common is written twice. For one person that is the most labour of the three.
- Risks: two implementations of canonical JSON disagreeing on an edge (the ADR already warns that the seal depends on the language's float formatting); double the bugs in the part that is supposed to be boring.

## 4 Recommendation (OPINION)

**Two repos now. Vendor the record store (option B) and write the common spec with test vectors for the formats (the cheap half of option C). Do not create a shared package yet.**

Reasons, from the evidence above:
1. The fit is shown for one built component. The charter's test asks for the fit to be shown, and for eight of the nine common parts there is no code on either side to show it with. Extracting a core from one implementation and one consumer is a guess about the second consumer.
2. The record store is small (under 900 lines), has no dependencies and is the part least likely to change. Vendoring it costs almost nothing and removes the only reason to couple the repos today.
3. What must never diverge is the file format, because records are evidence that either tool, or a person years later, must be able to verify. A spec with test vectors protects the format directly; a shared import protects it only while both sides stay on the same version.
4. The parts that only look common (gates, scheduling, claims) are exactly where a premature core would do harm.
5. A shared package needs a remote and a permission that do not exist; the vendored copy needs neither.
6. For the next common part to be built (run supervisor or ledger), build it once in whichever harness needs it first, against the common spec, then vendor it to the other. When two vendored modules are in both repos and have each been stable through one release of each harness, extraction into a package becomes a mechanical move with two real consumers to test against.

What I hold loosely: the 13-component count is my own decomposition, and "stable" in reason 6 has no number. I did not read the record-store code, so I am trusting the ADR's account of it.

### What would change this recommendation
- **Toward a shared package:** the same fix has had to be made in both copies twice; or three or more common modules exist in both repos; or the owner wants a third harness; or the owner is creating a remote for the knowledge harness anyway and prefers one for a core at the same time.
- **Toward no sharing at all (pure option C):** the owner does not accept ADR 0001, or lab-harness changes its record format; or the prototype builders have already written a record store in the knowledge-harness folder that passes the same test vectors (not checked: I did not read their code).
- **Toward import now:** the owner rules that lab-harness is the senior project and the knowledge harness may depend on it, accepting that a lab-harness break stops the daily obligation watch.

## 5 If accepted, what gets done
1. Write `docs/spec/records.md` in the knowledge-harness repo from ADR 0001 (cite it, do not fork its decisions), with the test vectors.
2. Copy `labharness.records` at a named commit into `knowledgeharness.records`, header naming the commit; add the head-anchor file (ADR's known gap); add the drift check to the fixture suite.
3. Offer the test vectors and the anchor back to lab-harness as a proposal in its own docs, for the owner's yes.
4. Record this as an ADR in the knowledge-harness repo with the revisit conditions above.

None of this is done. Steps 2 to 4 write in code folders this stage was told not to touch.
