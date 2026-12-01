# Record format

The format of every append-only store the harness writes (`docs/22-data-model.md` section 2).

**It is lab-harness's format, from its ADR 0001 ("The Record Store is an append-only, hash-chained JSONL file"), plus one file the harness adds: the head anchor (section 4).** The store code is `labharness.records` copied byte for byte from `curiousspecs/lab-harness` at commit `e4d9ee96ffcbf5c8ed6e1da7187b52574cb8af46` into `knowledgeharness.records`, with only the module name changed (decision D9, `docs/23-shared-core.md` option B). The harness's own rules sit on top in `knowledgeharness.store` and use the vendored API only. Where this page and ADR 0001 differ, ADR 0001 and the vendored code decide; this page describes them, it does not fork them.

## 1 File

- One record per line: one JSON object in UTF-8, ended by a single LF (`0x0A`). A CR byte never appears in a valid file (JSON escapes it inside strings). No byte-order mark, no blank lines.
- A file that does not end in LF has a torn tail: the bytes after the last LF are not a record. An empty file is an empty store.

## 2 Envelope

Every line is an object with exactly these keys, in this order:

| Key | Value |
| :-- | :-- |
| `seq` | Integer, the record's 0-based position in the file |
| `ts` | UTC time of the append, ISO 8601 with microseconds and a `Z`, for example `2026-01-01T00:00:00.000000Z` |
| `kind` | `record` for a caller's payload; `recovery` for a logged torn-tail repair. Nothing else |
| `prev` | The line hash of the previous line; 64 zeros (`0` × 64) on the first line |
| `data` | The caller's JSON object, as given. The store adds nothing to it |
| `sha` | The seal: lower-case hex SHA-256 of this line's bytes up to, but not including, `,"sha":`, with the closing `}` restored |

The **line hash** of a line is the lower-case hex SHA-256 of its bytes without the LF.

Anything a record needs to be traced (run id, component, version, record type) goes inside `data`, put there by the caller; the store does not supply it.

## 3 Canonical encoding

A line is `json.dumps` of `{"seq", "ts", "kind", "prev", "data"}` with `ensure_ascii=False`, separators `,` and `:`, `allow_nan=False`, encoded as UTF-8, with `,"sha":"<seal>"}` put in place of the final `}`. Keys are **not** sorted: the envelope has its fixed order and the payload keeps the order the caller gave. Verification parses each line, rebuilds it, and requires the same bytes.

What a payload may hold is what survives a JSON round trip unchanged:
- allowed: objects with string keys, arrays, strings, integers of any size, floating-point numbers, `true`, `false`, `null`;
- refused at write time: NaN and infinities, lone surrogates, keys that collide once turned into strings, values JSON cannot encode;
- changed by the round trip and stored in the changed form: tuples become arrays, non-string keys become strings.

Floating-point numbers are written in Python's `json` float form (shortest repr). An implementation in another language must reproduce it to verify seals (ADR 0001, consequences). The test vectors include two floats for that reason.

## 4 Head anchor (the harness's addition)

ADR 0001 names two things the chain cannot see: records cut from the end at a line boundary, and a file rewritten with every hash recomputed. It leaves them to "an anchor outside the file" and gives `verify_file` the `expected_count` and `expected_head` arguments for it; lab-harness keeps no anchor file itself.

`<store>.head` is one line, `{"count":n,"head":h,"size":s}` and an LF (ASCII, keys in that order, no spaces): the number of records, the line hash of the last of them (64 zeros when `n` is 0), and the store's size in bytes, when a run ended. It is replaced whole: a temporary file is written, synced and renamed over the old one.

Verification walks the whole file with the vendored `verify_file`, then walks its first `s` bytes again with `expected_count=n` and `expected_head=h`. Records appended after the anchor are allowed (a run that stopped before closing leaves them). A break in the anchored part, a count or head that differs, an anchored part that ends inside a line, a store shorter than the anchor, or an anchor file that cannot be read, is a break of kind `anchor`. A store with records and no anchor is reported with the note "no head anchor", not as a break.

## 5 Writing

From ADR 0001 (vendored `RecordStore`):
- Each append takes an operating-system lock on `<store>.lock` (`msvcrt.locking` on Windows, `flock` elsewhere), released by the operating system if the holder dies. The lock file is never deleted.
- The file is opened in binary append mode; the line is written, flushed and synced, then read back from its offset and compared. A difference raises; the bytes are left in place and the store does not try to fix them.
- A file whose last line has no LF is refused for appending. `recover()` copies the fragment to `<store>.torn-<UTC time>-<n>`, reads the copy back, cuts the fragment from the store, and appends a `recovery` record naming the side file and the fragment's hash.
- A path containing a synced-folder name is refused: "My Drive", "OneDrive", "Google Drive", "Dropbox", matched without regard to case anywhere in the absolute or the resolved path.

Added by the harness (`knowledgeharness.store`), through the vendored API:
- One run at a time per store: `<store>.run.lock`, held with the vendored `FileLock` from open to close. A second run is refused, or waits a stated time and is then refused (fault F9).
- More synced-folder names: "GoogleDrive", "Shared drives", "iCloud Drive", "iCloudDrive", "Mobile Documents", "com~apple~CloudDocs", "CloudStorage", and any folder listed in `KH_SYNCED_ROOTS`.
- Before the first append, the whole store and its anchor are verified; a store with any break is refused and left untouched.
- The first failed write or read-back stops the writer: every later append in that run is refused (fault F7). A payload refused under section 3 writes nothing and does not stop the run.
- When the run closes normally, the head anchor is written.

## 6 Verification

The walk goes line by line and stops at the first break. On one line the checks run in this order; the first that fails is the break's kind:

| Kind | Break |
| :-- | :-- |
| `torn-tail` | The file's last line has no LF |
| `carriage-return` | The line holds a CR byte (a CRLF conversion, or a bare CR) |
| `blank-line` | The line is empty |
| `encoding` | The line is not UTF-8 |
| `malformed` | Not a JSON object with exactly the six keys in order, or a field of the wrong type (a byte-order mark lands here) |
| `seal` | The line's bytes differ from the record's canonical, sealed form |
| `chain` | `prev` is not the line hash of the line before |
| `sequence` | `seq` is not the line's 0-based position |
| `anchor` | Section 4 |

Because `prev` is checked before `seq`, a deleted or reordered line is first seen as `chain`; `sequence` is seen when a line is renumbered and resealed. A break is reported with its 1-based line number; the vendored anchor check reports at the line of the last record counted (line 1 for none). The report also counts LF, CRLF and bare CR over the whole file, past any break, and gives the number of valid records before the break and the line hash of the last of them.

What these checks cannot see: a rewrite of the whole file with recomputed seals and links is caught only by the anchor, and only for the part it covers; an anchor rewritten together with the file is not caught. The lock binds cooperating writers only; a foreign tool's write is caught by the chain.

Command lines: `kh records verify <store>` (with the anchor), `python -m knowledgeharness.records verify <store>` (the vendored command: chain only, with `--expect-count` and `--expect-head`).

## 7 Test vectors

`docs/spec/vectors/` holds files written in this format. `EXPECTED.json` gives, for each, whether it verifies, its first break (`line`, `kind`) and the number of valid records the walk counts. Every implementation must give the same three answers. The vectors regenerate byte for byte from `knowledgeharness.store.conformance.build_vectors`; a difference means the format has drifted. Run `kh records conformance docs/spec/vectors`.

| Vector | Made from `clean.jsonl` (4 records) by | Verifies | First break | Records |
| :-- | :-- | :-- | :-- | :-- |
| `clean` | nothing; has its anchor | yes | none | 4 |
| `edited` | changing record 2's text without resealing | no | line 2 `seal` | 1 |
| `resealed` | changing record 2's text and resealing it | no | line 3 `chain` | 2 |
| `deleted` | removing line 3 | no | line 3 `chain` | 2 |
| `reordered` | swapping lines 2 and 3 | no | line 2 `chain` | 1 |
| `renumbered` | setting record 2's `seq` to 5 and resealing it | no | line 2 `sequence` | 1 |
| `crlf` | converting every LF to CR LF | no | line 1 `carriage-return` | 0 |
| `bom` | adding a byte-order mark | no | line 1 `malformed` | 0 |
| `nbsp` | replacing a space in record 2's text with a no-break space | no | line 2 `seal` | 1 |
| `latin1` | writing record 2's `é` as the single Latin-1 byte `0xE9` | no | line 2 `encoding` | 1 |
| `blank` | inserting an empty line before line 3 | no | line 3 `blank-line` | 2 |
| `torn` | cutting the last 9 bytes | no | line 4 `torn-tail` | 3 |
| `truncated` | keeping lines 1 and 2; has the clean anchor | no | line 2 `anchor` | 2 |
| `rewritten` | changing record 2's `é` to `è` (same length) and recomputing every seal and link; has the clean anchor | no | line 4 `anchor` | 4 |

Line hash of the last line of `clean.jsonl`, and the anchor's `head`: `0a8f7080a880d3819ec2dc4d589e9082bc8f3d48ae6653f7dae4dfbdaa7bc81e`; the anchor's `size` is 1032.

## 8 Keeping the copy and the format in step

- `src/knowledgeharness/records/VENDORED.json` names the source repository, path and commit, and for each vendored file the SHA-256 of the source file and of the file as copied. Each vendored file starts with a four-line provenance header.
- `kh records drift` (and `tests/test_vendored_drift.py`) removes the header, puts the module name back, and compares with the source hashes; an edit inside a vendored file is reported. With `--source <lab-harness>/src/labharness/records` it also names a lab-harness that has moved on.
- `tests/test_lab_harness_cross_check.py` imports lab-harness's own, unmodified code from a checkout (read only) and checks that a store written by either verifies with the other, that the same records give the same bytes, and that the vectors above give the same answers. It is skipped when no checkout is found (`KH_LAB_HARNESS`, default: a `lab-harness` folder beside this repository).
- To take a newer lab-harness: `knowledgeharness.store.vendoring.copy_from(<lab-harness>/src/labharness/records, <commit>)`, then run the suite and regenerate the vectors.
