# Audio L1 fixtures (M8e)

No binary audio is committed — every sample is synthesised from a MIDI list by
`engine/audio/synth.py`, so the corpus is reviewable, reproducible and tiny in
the diff.

Regenerate the acceptance corpus:

```bash
.venv/bin/python -m engine.audio.synth --out /tmp/audio-corpus
```

## Corpus plan (6 positive + 2 negative)

| # | name | kind | expectation |
|---|---|---|---|
| 1 | `pos_hum.wav` | sine "hum", slight vibrato, 12 s | transcription succeeds, `polyphonic_suspected=false` |
| 2 | `pos_whistle.wav` | pure high whistle (C5–A5), 9 s | succeeds, no octave errors |
| 3 | `pos_harmonica.wav` | harmonica-like single-line (recorded, not synthetic) | succeeds; bends may appear |
| 4 | `pos_flute.wav` | solo flute excerpt (recorded) | succeeds; legato notes merged |
| 5 | `pos_speechy.wav` | sung vowel with breath noise | may warn `低置信度`, must not crash |
| 6 | `pos_clicky.wav` | melody + click track at 120 BPM | `bpm_source=librosa`, tempo 120 ±10% |
| 7 | `neg_silence.wav` | digital silence, 10 s | `ERR_NO_NOTES` |
| 8 | `neg_noise.wav` | white noise, 10 s | `ERR_NO_NOTES` |

Additional regression cases (unit tests, no files): 7 s clip → `ERR_VALIDATION`,
72 s clip → truncated + warning, >10 MB → `ERR_TOO_LARGE`, `.m4a` without PyAV →
`ERR_AUDIO_FORMAT` with an "install PyAV" hint, chord stack → `polyphonic_suspected`.

Recorded samples (3–5) are not in the repo; drop them here when running the
manual acceptance pass. Thresholds: note F1 ≥ 0.85, octave errors ≤ 5 %,
duration error ≤ 0.5 beat for ≥ 80 % of notes, tempo ±10 %.
