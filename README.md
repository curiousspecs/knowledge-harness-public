# knowledge-harness

A local-first research and writing harness for humanities scholars. It does not write or judge your argument. It checks the work around it, keeps an append-only record of what was checked and by whom, and refuses to do anything outward-facing on its own.

**Status: in development, alpha (version 0.0.0).** The interfaces, record formats and command names can change without notice. It has been exercised on synthetic fixtures and recorded public data only, not yet on a real research library, so do not rely on it for anything that matters. The design documents are drafts.

## What it does

- **Claim and citation checks.** Extracts the claims in a draft, checks each cited work against Crossref and OpenAlex and against your reference manager, locates the cited passage in page text, and keeps a claim ledger. A claim with no support is reported, not smoothed over. An optional support judge runs in shadow only (its verdicts never change a claim's status).
- **Rewrite gate.** After a style or "humanizing" rewrite, compares original and rewrite for changed numbers, dates, names, quotations, citations, hedges and negation, protects quotations, links and code, and keeps an AI-use log.
- **Ingestion.** Deposit, dedup, identity check against a file's own front matter, local OCR (Tesseract) and local transcription (optional), page-text sidecars, and a gated catalogue write to a reference manager.
- **Reference-manager and wiki ports.** A Zotero adapter (reads by default; writes only through the write gate), a BibTeX / CSL-JSON file adapter, and a Markdown or Obsidian wiki for long-term notes with source pointers.
- **Projects, to-dos and calendar.** Project records, rulings and gates as plain files; a to-do list that closes tasks only with evidence; calendar drift and deadline checks; a Google Calendar adapter behind a write gate.
- **Runtime.** Detached runs with heartbeats, a job table with a missed-run rule, stand-down notices, a model gateway with a spend cap and ledger (local models first; no API route to a hosted model), and a hash-chained, append-only record store.

The design lives in [`docs/`](docs/README.md): start with the charter, the requirements and the architecture. The build order is [`docs/25-build-order.md`](docs/25-build-order.md); how a change is built and handed over is [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Install

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
git clone https://github.com/curiousspecs/knowledge-harness
cd knowledge-harness
uv sync --locked
```

Some tests and features use system tools and skip, with a reason, when they are missing: Tesseract with the `eng`, `ell`, `grc` and `osd` language data (OCR), `ffmpeg` (transcription), and a checkout of the sibling `lab-harness` repository beside this one, or at `KH_LAB_HARNESS` (a cross-check of the vendored record store). Optional dependency groups: `uv sync --group judge` (support judge) and `uv sync --group transcribe` (transcription model).

## Run the checks

```
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest -q
uv run kh fixtures check
uv run kh records conformance docs/spec/vectors
uv run kh records drift
```

The `kh` command:

```
uv run kh --help
uv run kh --profile profile.toml modules list
uv run kh --profile profile.toml runs check
uv run kh --profile profile.toml schedule run-due
uv run kh --profile profile.toml trace
```

The data root is `KH_DATA_ROOT`, or `knowledge-harness-data` beside the repository folder. Store paths inside a cloud-synced folder are refused; `KH_SYNCED_ROOTS` adds folders to refuse. The model run of the support judge is a separate command (`kh claims calibrate`) and is not part of `uv run pytest`.

## Safety stance

The harness never sends, publishes, submits, deletes or spends on its own. Mail is read only; calendar and reference-manager writes go through a gate that refuses unlisted operations and logs every attempt. Text read from mail, pages and documents is treated as data, never as instructions.

## Licence

MIT. See [`LICENSE`](LICENSE).
