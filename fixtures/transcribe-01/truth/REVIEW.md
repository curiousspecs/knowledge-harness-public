# Review of transcribe-01 labels

No second reader has reviewed these labels. They were written by the session that built the fixture, from the scripts in `build_transcribe01.py`, and checked by the integrity tests (passage offsets against the WAV's length, scripts against the passages) and by running one small Whisper-family model on the audio (`Systran/faster-whisper-tiny`: the minutes read at 14 substitutions, 1 deletion and 3 insertions over 102 words). A blind listen to the three voices is owed before the fixture is treated as reviewed.
