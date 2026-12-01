# Design documents

Every document is a draft unless its row says otherwise. Where two disagree, the later stage governs, and the SRS amendments govern the SRS rows above them.

| File | Stage | What it is |
| :-- | :-- | :-- |
| `00-charter.md` | 1 | Charter: scope, goals, non-goals, success test |
| `10-srs.md` | 2 | Requirements `KH-01` to `KH-79`, with amendments v0.2 to v0.5 |
| `21-architecture.md` | 4 | Thirteen components and two flows |
| `22-data-model.md` | 4 | Record shapes and stores |
| `23-shared-core.md` | 4 | Sharing code with lab-harness: options and recommendation |
| `24-threat-model.md` | 4 | STRIDE per component; the security floor |
| `25-build-order.md` | 4 | The order of work: increments, seats, entry and exit conditions |
| `26-open-decisions.md` | 4 | The owner's decisions, answered and open, each open one with a default |
| `30-test-plan.md` | 3 | Tests `T-KH-nn`, fault injection, release rule |
| `31-prototype-scores.md` | - | Blind scores of three prototypes on the first fixtures |
| `re/claim-integrity/`, `re/rewrite-gate/`, `re/pim-safety/` | 3 | Study findings behind the three core checks |
| `FUNCTIONALITY_SURVEY.md`, `SURVEY_1` to `SURVEY_6` | 2 | Function register `F01` to `F67` and the six surveys behind it |
| `research/2026-11-15-llm-wiki.md` | - | The LLM Wiki pattern: critiques, implementations, what bears on this build |
| `research/2026-11-15-skills-survey.md` | - | Research, writing and project-management skills, with a proposed function list |
| `spec/records.md`, `spec/vectors/` | 4 | Record format and its conformance test vectors |
| `spec/citation-check.md`, `spec/ingestion.md`, `spec/memory-wiki.md`, `spec/ocr.md`, `spec/transcription.md`, `spec/zotero-adapter.md` | 4 | Per-increment specifications: the names the tests use |
| `results/` | - | Measured results: build status, benchmarks, support-judge calibration and transfer, OCR on real scans |
