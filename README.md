# Caption Maker

Create timed SRT and WebVTT tracks, protect terms and review translations.

[![Verify](https://github.com/tony-workbench/caption-maker/actions/workflows/checks.yml/badge.svg)](https://github.com/tony-workbench/caption-maker/actions/workflows/checks.yml)

![Caption Maker workspace](preview.png)

## Run locally

On macOS with Python 3.13 or uv, run `./start.command`. Or use the following commands in this folder.

Model use is optional and requires a separate confirmation. The only key source is GEMINI_API_KEY in ~/.hermes/.env. The model is gemini-3.8-flash. Local mode and CI need no key. Only send material you may share with the provider.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python server.py
```

Open http://127.0.0.1:8312/ and use the example. This is a single-operator local app. Do not expose the server publicly. The local browser is trusted. Drafts use browser storage; attachments are excluded. Deleting a draft does not erase ledger entries or downloaded files.

## Walkthrough

1. Paste plain text or basic timestamped blocks. For untimed input, optionally attach a WAV file with distinct pauses and one line per speech region. Local FFmpeg is required for media, up to 30 MB and 30 minutes of decoded audio.
2. List names exactly. Paste one translated line per cue or explicitly request Gemini. Edit the result and shift all cues in milliseconds. Repeat for each language.
3. Replay cues with the attached media and export. Without timings and matched audio the only output is a text draft.

This handles simple single-speaker cues, not overlapping dialogue, styled VTT or diarization. Alignment is pause-based, not phoneme alignment. Amounts and names are compared within each cue; complex reordering needs review. No uploaded video is sent to the model. Only text with placeholders is submitted.

## Reproduce the checks

With the app stopped, run `python benchmark.py` and `python smoke.py` from this folder. Python assertions must be enabled. The smoke test boots a fresh HTTP process and checks the prefilled workflow. The numbers below are a recorded local run, not universal quality guarantees.

60 synthesized clips in three languages, two targets per source, three translation runs. The benchmark replays the stored translation batches and measured speech intervals, checks protected values and re-parses both formats. The P95 compares interval boundaries to inserted clip boundaries, not human word labels. 12 tracks have a long silent prefix; 15 repeat a voice instead of simulating real overlapping speakers. SubER uses simple sentence templates as references, not bilingual editor ratings. For fresh timing measurements run python benchmark.py AUDIO_DIR with 0.wav through 59.wav in 16 kHz mono PCM16.

```json
{
  "tracks": 360,
  "unmatched_sources": 0,
  "p95_ms": 226.54999999999998,
  "max_ms": 233
}
```

## Translation diagnostics

These are three real model batches with the same 60 synthetic statements. A protected-token pass masks names and numbers before translation. Each trans file holds English, Spanish and Chinese in that order. Source language rotates with the row index. Only the other two languages count as targets. The short repeated templates substantially limit generalization.

SubER (subtitle-edit-rate 0.4.0, lower is closer to the reference) was 50.0–57.143 in English, 50.0 in Spanish and 50.0 in Chinese on the final masked batches. A change like “paid for two kits” to “bought two sets” costs edits even when the amount survives. The locked fields and timing alone cannot establish translation quality. Use a native reviewer. To reproduce this comparison install subtitle-edit-rate==0.4.0 and run python score.py.

## Reviewing changes

Loading a new source clears the previous translation. UTF-8 BOM files are supported. Separate timed cues with blank lines. Split audio longer than 30 minutes before alignment. A cue beyond the end of the uploaded audio will block export.

Saved drafts are shared between windows of the same browser profile. Confirm before replacing a named draft. Run the regression checks with python -m unittest -v test_review.
