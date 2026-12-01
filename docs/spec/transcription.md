# Transcription (IN): recordings to the time-coded sidecar

Written for increment I3. The behaviour is in `25-build-order.md` (increment I3), `10-srs.md` KH-62 and KH-49 (timecode locators), `21-architecture.md` 3.3 (the gateway and the D33 routing order) and 3.16, and the ingestion chain's transcription step (ideas and behaviour only). This file fixes the names the tests use. It builds on `spec/ingestion.md` (the queue entry I1 writes is what transcription reads) and follows `spec/ocr.md` (queue, sidecar and hand-back conventions).

## One run over a queued file

```python
from knowledgeharness.ingest.transcribe import TranscribeSettings, transcribe_file, transcribe_queue

outcome = transcribe_file(path, extracts_root, gateway=gw, settings=TranscribeSettings())
outcome.status  # "transcribed" or "not_transcribed"
outcome.cause  # None, or why not: damaged, no audio track, silent, no speech found, timecodes out of order, tool missing, no route
outcome.code  # unreadable, no-audio, silent, no-speech, timecodes, abstained, changed, tool-missing, no-route, model-unavailable
outcome.segments  # (Segment(start, end, text, avg_logprob, no_speech_prob), ...)
```

`transcribe_queue(data_root, extracts_root, gateway=..., clock=...)` takes the entries of `transcription_queue.json` whose status is `queued`, runs each, and writes the entry's `status`, `cause`, `code`, `segments`, `words`, `seconds` and `file_status` back. `kh ingest transcribe [--extracts DIR] [--language L] [--sources TREE]` does the same from the command line (with `--sources`, finished transcripts are then handed back through the gate and the reference-manager connection `ingest/connect.py` builds from the profile, as `kh ingest ocr` does; without it nothing is handed back), with the gateway built from the installation profile and the shipped local model added as a local route; `--fetch-model` downloads the pinned model first, `--record-quality FOLDER` measures it on the recording and `.txt` pairs in FOLDER and writes its quality record.

## Never in place

The recording is opened for reading only. Output goes to the working folder, `<extracts_root>/<stem>/` (default `<data root>/extracts`, never the sources tree's `_extracts`: hand-back shelves the sidecar there through the gate, and a file already named in its shelved form would otherwise be refused as overwriting): `text.txt` and `text.meta.json`. Both are written to temporary names and renamed into place, and only when the run ended `transcribed`: a recording that could not be transcribed has no sidecar and its queue entry says why. Audio taken from the file is written to the run's staging folder and removed when the run ends.

## Intake

A deposited file is a recording when its bytes or its extension say audio (`kind: audio`) or video (`kind: video`: MP4, MKV, WebM, MOV, AVI by extension or signature). Both are queued as `QUEUED-TRANSCRIPTION`. Intake turns the file's sound into 16 kHz mono 16-bit PCM in a WAV file. A WAV already in that form is read with the standard library; every other format, and the audio track of a video, goes through the system `ffmpeg` program, called as a separate program (no media library is a dependency). A file is not transcribed, with the cause, when:

| Cause | Rule |
| :-- | :-- |
| damaged | ffmpeg or the WAV reader cannot decode it, or it decodes to nothing; the decoder's last line is the cause |
| no audio track | a video with no audio stream |
| silent | the loudest sample is below 64 of 32768 |
| tool missing | the file needs ffmpeg and none is found (PATH, or the `FFMPEG` variable) |
| no route | the gateway has no model with an adequate quality record for the task `transcribe` and the stub route is off (KH-43, D33) |

Every cause above except "tool missing" and "no route" ends the file `not_transcribed`: the file is at fault and a second run would give the same answer. "Tool missing", "no route", a reached spend cap and a failed backend are the installation's: the entry stays `queued`, its `cause` and `code` say why, and a later run (with ffmpeg, a model record, a larger cap) takes it up. A file whose bytes changed since it was queued, or that is no longer there, is `not_transcribed` (`changed`, `unreadable`).

A decoder warning on a file that still decodes is kept in the meta (`warnings`) and the file is flagged for a look.

## The model, through the gateway

The task type is `transcribe`. The gateway routes it as any task (D33): the smallest local model whose quality record for `transcribe` is adequate; with no record the task is refused, or goes to the gateway's stub when the profile turns the stub on. The backend's prompt is a JSON object `{"audio": <WAV path>, "language": <code or null>}` and its reply a JSON object with `language`, `duration`, `segments` (`start`, `end` in seconds, `text`, `avg_logprob`, `no_speech_prob`), `dropped` (what the backend left out and why).

The shipped local model is a Whisper-family speech model converted for CTranslate2 and run on the CPU: `Systran/faster-whisper-tiny` (MIT licence), revision and file hash pinned in `ingest/transcribe/model.py`, downloaded from huggingface.co by `fetch_model` into the model cache (`KH_MODEL_CACHE`, else `.cache/models`; never committed). The runtime libraries (`ctranslate2`, `numpy`, `tokenizers`) are the optional dependency group `transcribe`. The backend reads the audio in 30 s windows, asks the model for timestamp tokens, takes text between a start and an end timestamp as a segment, drops a window that the model scores both as likely silence (no-speech probability over 0.6) and as low confidence (average log probability under -1.0), drops a segment that compresses better than 2.4 (a repeated loop), and moves the window on to the last finished timestamp. Segment times are the model's own; no word is given a time of its own.

The quality record for the task is written with `record_quality(...)`: caught is the reference words matched, of is the reference words, threshold the adequacy bar, and `details` is the model's name, revision, licence and file hash (`runtime/quality.py`).

## The checks on what the model returns

1. **Timecodes** (`timecode_problem`): every segment has `0 <= start <= end`, starts do not go back, ends do not go back, and no end is more than 0.5 s past the file's length. A reply that breaks this is not used: the file is `not_transcribed`, cause "timecodes out of order" naming the segment.
2. **Speech**: a reply with no segment text is `not_transcribed`, cause "no speech recognised".
3. **Reply shape**: a reply that is not the JSON above is an abstention at the gateway and the file is `not_transcribed` with that reason.

## The sidecar and its meta

`text.txt`: one line per segment, `[HH:MM:SS.mmm --> HH:MM:SS.mmm] text`. The line's start is the locator for a claim about the recording (KH-49): `00:00:14.958` names a place in it. `text.meta.json`: `transcript: true`, `source`, `source_sha256`, `kind` (audio or video), `seconds`, `language`, `segments` (count), `words` (count), `model` (the details above), `route`, `warnings`, `dropped`, `file_status` (`transcribed` or `transcribed_suspect` when a decoder warning or a dropped window was recorded). It carries no clock time, so a second run on the same bytes writes the same sidecar. The reader that checks a quotation against a recording reads `transcript` and reports a quote found only in a transcript as such.

## Word-level spot check

`spot_check(segments, passage)` aligns a known passage against the transcript's words (lower case, punctuation removed, hyphens read as spaces) with the best matching stretch of the transcript, and returns the reference words, the hits, substitutions, deletions and insertions, the word error rate, and the time span (the first and last segment the stretch touches). `word_error_rate(reference, hypothesis)` is the same count over two texts.

## Handing back to ingestion

`ingest.transcript_handback.hand_back_transcripts(env, extracts_root)` takes up every transcription queue entry whose status is `transcribed` or `not_transcribed` and that has no `handed_back_at`. For each:

0. `extracts_root` is the working folder. If it is the shelf's own `_extracts/<stem>` the file is `HELD-TRANSCRIPTION` (the sidecar cannot be shelved over itself).
1. `not_transcribed`: the file is `HELD-TRANSCRIPTION` with the cause; nothing is shelved or catalogued; the report lists it under "Needs a look".
2. `transcribed`: the deposit's file must still have the bytes that were read, and its sidecar must be a transcript sidecar made from those bytes with at least one segment and timecodes in order; otherwise `HELD-TRANSCRIPTION` with the reason.
3. A recording has no front matter: identity is UNVERIFIABLE, the title is the file's name without its extension. The library check runs on the exact bytes (`DUPLICATE-EXACT`).
4. The recording is shelved under its own name at `indexed/<topic>/<name>`, its sidecar (`text.txt`, `text.meta.json` as written, and a `<stem>.md` view) under `_extracts/<stem>/`, the catalogue record is created (`audioRecording`, or `videoRecording` for a video; `runningTime`; `extra` says the text was transcribed locally and by which model), attached and filed, and a receipt is read back, all through the Write Gate as in I1. Each write is a gate attempt in `writes.jsonl`. A write the account refuses leaves the file shelved and uncatalogued (`SHELVED-UNCATALOGUED`, the failure in its reasons), as for a PDF. With no write key (`env.send` is False) every gate still runs and nothing is written: the file is `PLANNED-NOT-SENT` (`transcript_handback.plan_not_sent`, the state `ingest.pipeline` gives a PDF), its `planned` list names the shelving, the sidecar, the record and the attachment, and nothing is shelved, catalogued or sent.
5. A `transcribed_suspect` file is shelved and catalogued and carries `transcript_suspect: <why>` in its `unsure` list. Every transcript carries `machine transcript: not checked against the recording` in its `notes`.
6. One `ingest_item` record is appended (`from_transcription: true`, `transcription_status`), and the queue entry gets `handed_back_at`, `handed_back` and `record_key`; a `PLANNED-NOT-SENT` file gets none of the three and stays `transcribed`, so a later run with a write key takes it up. The report drops the file's earlier `QUEUED-TRANSCRIPTION` line. A file is handed back once.

## Not in this increment

Word-level timestamps, speaker labels, translation, subtitles or captions fetched from a platform, key-frame extraction from video, resuming a half-read recording, a second model for a disagreement check, GPU, a model larger than the one the quality record names (increment 11 measures the owner's models).
