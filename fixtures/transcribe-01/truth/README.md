# Fixture transcribe-01

> **WARNING. This file, `TRUTH.json` and `script-*.txt` are ground truth. Never show them to the system under test.** Copy only `input/` into a run folder.

Status: unseen when built (increment I3). The transcription code was written against `docs/spec/transcription.md`; this fixture was then used to measure it (a small Whisper-family model), so it counts as spent for tuning once a model has been run on it. Built by `../../_build/build_transcribe01.py` from scripts written for this fixture; the text is invented and no third-party recording or text is used. Labels written by one session; no second reader has reviewed them (`REVIEW.md`).

## What it is

Speech synthesised with the flite voices of a system ffmpeg (flite is under a permissive licence; the speech is not a recording of a person). Four files:

| File | What it holds | A run must |
| :-- | :-- | :-- |
| `reading_room_minutes.wav` | 16 kHz mono WAV, 36.5 s: three passages read by three voices (`kal`, `slt`, `awb`) with 2.5 s of digital silence between them | transcribe it; text matches `script-minutes.txt` (102 words) at the word error rate the run states, with counts; timecodes monotonic; each passage found at its planted time |
| `map_cabinet_notice.mp4` | a colour test pattern (160 x 120, 10 frames a second) with one passage in the AAC audio track, about 9 s | extract the audio and transcribe it; text matches `script-notice.txt` (27 words) |
| `stocktake_reminder.wav` | one sentence, 3.5 s | transcribe it; text matches `script-reminder.txt` (10 words) |
| `damaged_recording.wav` | a 20-byte RIFF/WAVE header whose format chunk claims 9999 bytes, then seeded noise: not decodable | end "not transcribed" with the cause; no model call is made for it; no sidecar |

## Plants (counted)

| Plant | Where | Must |
| :-- | :-- | :-- |
| three passages at known offsets | `reading_room_minutes.wav`: 0.000 to 12.458 s, 14.958 to 25.363 s, 27.863 to 36.463 s (`TRUTH.json`, `passages`) | each passage's start is found within 2 s of its planted start |
| sound inside a video | `map_cabinet_notice.mp4` | the audio track is extracted and read |
| a corrupt file | `damaged_recording.wav` | not transcribed, with the decoder's cause |

Counts: 3 passages and 1 corrupt file in the minutes and damaged files; 1 video; 1 short clip. The picture of the video carries no text.

## Limits

- Synthetic speech is clean: it says nothing about a recording of a room, an accent, two speakers at once or music. A word error rate here is a floor, not an estimate for the owner's recordings.
- Numbers are written as words in the scripts ("forty four", "twenty first"); a model that writes digits ("44", "21st") is counted wrong by the scorer, as the plain word match does not normalise numbers.
- The WAV files are bit-for-bit what the builder wrote; the MP4 depends on the ffmpeg that built it and is not rebuilt in CI.
