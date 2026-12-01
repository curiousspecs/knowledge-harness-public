# Fixture builders

Scripts that rebuild fixture inputs, and the truth files that must agree with them, from text written in the scripts. Run from anywhere; each writes only under its own fixture folder.

| Script | Writes | Needs |
| :-- | :-- | :-- |
| `build_holdings01.py` | `holdings-01/input` (table and sidecars) | standard library |
| `build_note02_truth.py` | `note-02/truth/TRUTH.json` | standard library |
| `build_spans01.py` | `spans-01/input/doc.md`, `spans-01/truth/TRUTH.json` | standard library |
| `build_project01.py` | `project-01/input` | standard library |
| `build_gcal01.py` | `gcal-01/input/recordings` (synthetic Google Calendar v3 responses) | standard library |
| `build_deposit01.py` | `deposit-01/input` (PDF, EPUB, WAV, manifest) and its truth files | reportlab, Pillow, ffmpeg built with libflite; `pypdf` for `--verify` |
| `build_ocr01.py` | `ocr-01/input` (two image-only PDFs) and its truth files | Pillow, pypdf, the DejaVu Serif font |
| `build_transcribe01.py` | `transcribe-01/input` (two WAVs, one MP4, one damaged WAV) and its truth files | ffmpeg built with libflite and the aac encoder (system binary) |
| `build_wiki01.py` | `wiki-01/input` (the vault) and `wiki-01/truth/TRUTH.json`, `truth/README.md` | standard library |

`note-02/input` and `todo-01/input` are plain text written by hand and have no builder.

After a rebuild, `uv run kh fixtures check` must be run again; a changed input without its new hash in `fixtures/HASHES.sha256` makes the fixture stale. `fixtures/HASHES.sha256` is regenerated with `python fixtures/_build/write_hashes.py`.
