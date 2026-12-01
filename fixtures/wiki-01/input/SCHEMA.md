# Schema

This vault is the harness's own wiki. Raw sources are in `raw/` and are never edited. Pages are
in `wiki/`, one Markdown file each, written by the harness and read by people.

## Page format
- Front matter: `title`, `type`, `sources` (each `source-id@hash`, the first 12 hex digits of the
  source file's SHA-256) and `updated` (a date).
- One heading with the title, then statements, then one line `See also: [[Page]], [[Page]]`.
- A statement is one list item ending with its anchor: `^[source-id p.N | tag]`. `p.N` names the
  page of the source (a `===== PAGE N =====` line starts each page); a source with no page marks
  is anchored with `^[source-id | tag]`.
- Tags: `quote` (the statement quotes the source; each quotation of three words or more must be
  on the cited page exactly), `paraphrase` (the statement restates the source), `inferred` (the
  page's own inference; it has no source to check).
- A page enters as RELAYED. A statement is VERIFIED only when the harness's own checks pass.
- Images and other attachments are in `attachments/` and are embedded with `![[name]]`.

## Files
- `index.md` lists every page with a one-line summary.
- `log.md` is append-only: one `## [date] operation | subject` entry per ingest, query and lint.
