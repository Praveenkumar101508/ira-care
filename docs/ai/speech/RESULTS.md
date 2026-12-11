# Speech recognition accuracy (requirements F8.b, F8.c)

## What is measured

The word error rate (WER) of the recogniser the server runs (`voice/stt.py`): faster-whisper
`small`, pinned to `Systran/faster-whisper-small` at revision
`536b0662742c02347bc0e980a01041f333bce120`, CPU int8, with the product's own decoding settings
(beam 5, voice-activity filter, automatic language detection). The harness is
`scripts/eval/speech_wer.py`; the scoring is `voice/wer.py` (pooled corpus WER over a
minimum-edit word alignment, with the normalisation stated in that module); its tests are
`tests/test_speech_wer.py`.

The watch and the phone use their platforms' own recognisers, which cannot run on the build
machine. The harness has a `score` mode that scores transcripts from any recogniser without
running it, so device runs are scored the same way when there are devices.

## Result: LibriSpeech test-clean, 25 November 2026

| | Value |
|---|---|
| Utterances | 160 (the first 4 of each of the 40 test-clean speakers, by id) |
| Audio | 1,477.9 s |
| Reference words | 3,820 |
| Substitutions / deletions / insertions | 135 / 19 / 8 |
| **WER** | **4.24 %** |
| Median time per utterance | 3.9 s (4-CPU shared container, CPU only) |
| Utterances with no error | 77 of 160 |

Every utterance, its reference and the recogniser's words are in `results.json`.

## Re-run after PyAV was removed (D-083), 25 November 2026

The same 160 utterances, the same model (`Systran/faster-whisper-small`, revision `536b066`,
CPU int8, product settings), run twice in sequence on the same machine: first with the code
and lock as they were before D-083 (PyAV decoding), then with the new decoder
(`voice/audio_decode.py`, no PyAV). The first figure above (4.24 %) is from an earlier run
with other package versions; it is kept as the historical benchmark.

| | Before (PyAV path, `main` at `c8dc089`) | After (no PyAV) |
|---|---|---|
| Substitutions / deletions / insertions | 132 / 19 / 8 | 132 / 19 / 8 |
| **WER** | **4.16 %** | **4.16 %** |
| Median time per utterance | 6.05 s | 9.64 s |
| CPU time, whole run (user + system) | 1,447 s | 1,167 s |
| Median decode time per file | not measured | 0.35 ms |
| Peak memory | 846.7 MiB | 876.7 MiB |

- **Accuracy:** identical, error for error (`results_before_d083.json`, `results_after_d083.json`). Removing PyAV changed nothing the recogniser hears.
- **Time:** the wall-clock times are not a fair comparison. Both runs shared a 4-CPU container
  with other builds, at a load average of about 8. The second run used less CPU time (1,167 s
  against 1,447 s); decoding takes 0.35 ms of each utterance.
- **Memory:** peak memory rose by 30 MiB, within what other work on the machine explains; it
  was not isolated.
- **How the evaluation reads audio:** LibriSpeech is FLAC, which the product no longer reads.
  The evaluation harness alone converts each file losslessly to 16-bit PCM WAV with
  `soundfile`, then passes it through the product decoder. `soundfile` is evaluation tooling
  and is not in the API image.

## What this does and does not show

- **Not older speakers.** LibriSpeech is read audiobook speech from adult volunteers and records
  no ages. This is a baseline for the recogniser and the harness, not a measurement on the people
  IRA CARE is for, who often speak more slowly, more quietly, with dentures or with conditions
  that change speech. Nothing here validates recognition on older adults.
- **Read speech, a quiet room, good microphones.** A watch on a wrist in a kitchen is not that.
- **Normalisation errors are counted.** Some errors are spelling, not hearing: "down stairs"
  against "downstairs", "Saint" against "St.", the text's "consid'ble" against "considerable".
  The normalisation does not paper over them (`voice/wer.py`), so the figure is, if anything,
  pessimistic.
- **Possible overlap with Whisper's training data.** OpenAI has not published Whisper's
  training set; LibriSpeech may be in it. A figure on unseen speech could be higher.
- **The check-in answers.** The safety of a check-in does not rest on recognition being right:
  an unclear answer is read as unclear and never as OK (requirement C-1; `test_care_safety_answers`).

## Used by the care server (D-146), 11 December 2026

`POST /devices/me/listen` (`care/listen.py`) runs this recogniser (`small`, int8, the product's
settings, `max_seconds=15`) for a watch that cannot recognise speech itself. Measured here on the
4-CPU shared container, model already loaded, with clips made by IRA's own voice (Kokoro, D-141,
24 kHz, resampled by the product decoder) and by numpy; no third-party recording:

| Clip | Heard | Length | Time | Read by the rules as |
| --- | --- | --- | --- | --- |
| 2 s of silence | nothing | 2.0 s | 7.1 s including the model load; 2.1 s warm | no answer |
| 2 s of a 440 Hz tone | nothing | 2.0 s | 2.1 s | no answer |
| "Yes, I have taken them." | "Yes, I have taken them." | 2.3 s | 2.5 s | medication: yes |
| "I'm not sure, I might have forgotten." | "I'm not sure I might have forgotten." | 2.9 s | 2.6 s | medication: unclear |
| "Yes, I'm fine." | "Yes, I'm fine." | 1.9 s | 2.3 s | safety: ok |
| "I'm OK." | "I'm okay." | 1.6 s | 2.4 s | safety: ok |
| "Not yet." | "Not yet." | 1.5 s | 2.1 s | medication: later |
| "Help me, I've fallen." | "Help me I've fallen." | 2.1 s | 2.4 s | safety: help; asked_for_help |

Seven synthetic clips are a check that the plumbing works, not an accuracy measurement: the
figures above (4.16 % and 6.93 %) stand. The last row shows a limit of the typed-word rules that
the route inherits unchanged: to a medication question, "Help me I've fallen" reads as a dose taken
("I've" is a confirmation word) as well as a call for help, which is raised. That is how typed words
have always been read; changing it is a safety-rule change for the clinical safety officer.

## Older speakers (F8.c): the plan as written before the run

Mozilla Common Voice (CC0) records self-reported age bands including sixties, seventies and
eighties, which allows WER per age band with this harness unchanged (`group` set to the age band
in the manifest). Since October 2025 the official copy is at the Mozilla Data Collective, behind an
account whose terms only the owner can accept. The measurement was made instead from an ungated
mirror of the same CC0 release: see "Result: older adults, Common Voice 17.0 English (F8.c)" below.

## Reproduce

```
python3 -I scripts/eval/librispeech_manifest.py test_clean_0000.parquet OUT --per-speaker 4
python3 scripts/eval/speech_wer.py transcribe OUT/manifest.jsonl --out results.json
```

`test_clean_0000.parquet` is `all/test.clean/0000.parquet` from the Hugging Face dataset
`openslr/librispeech_asr` (CC BY 4.0). Data and model weights stay outside the repository.

## Result: older adults, Common Voice 17.0 English (F8.c), 30 November 2026

The run follows `OLDER_ADULT_EVAL_PLAN.md`: the same recogniser and settings as above, with
`--by-age`. The results are in `results_common_voice.json` (every clip's sentence and transcript,
with no audio and no speaker ids); the selection is in `common_voice_selection.json`.

| Group | Speakers | Clips | Words | **WER** |
|---|---|---|---|---|
| **60 and over** | 492 | 1,384 | 13,412 | **6.93 %** |
| Under 60 | 219 | 598 | 5,721 | 9.28 % |
| 60 to 69 | 352 | 1,017 | 9,904 | 7.46 % |
| 70 to 79 | 124 | 319 | 3,077 | 5.20 % |
| 80 and over | 16 | 48 | 431 | 7.19 %: **too few speakers to compare** (the plan's floor is 20) |
| Overall | 711 | 1,982 | 19,133 | 7.64 % |

Median 2.6 s per clip on the 4-CPU development container; peak memory 1.36 GiB.

**The gap, stated as it is.** On this read speech, the older speakers' word error rate is lower than
the younger comparison group's (6.9 % against 9.3 %), not higher. This set cannot say why. The two
groups differ in more than age: accent mix, microphones and sentence sets also differ. The figure
is no evidence that the recogniser serves older people as well as anyone else in conversation.

**Access, and how this differs from the plan.**

- **Source.** Common Voice is released under CC0 1.0. Mozilla distributes it through the Mozilla Data
  Collective, whose download needs an account and acceptance of its terms; that decision is the
  owner's and was not taken. The clips were read instead from an ungated mirror of the same
  release on Hugging Face (`fixie-ai/common_voice_17_0`, revision `34f78a4`), by
  `scripts/eval/common_voice_manifest.py`. Mozilla's condition that nobody tries to identify the
  speakers is kept: no speaker id or audio is kept in the repository, and the clips were deleted
  from the machine after the run.
- **Volume.** The plan selected from the whole validated split. Transcribing that (about 20,000
  clips) would take about 11 hours on this CPU, so the selection was made from the first 4 of the
  split's 138 shards (52,156 validated clips). This was fixed before any clip was transcribed. Within
  those shards the plan's rules apply unchanged: every speaker in their sixties or older, at most
  10 clips each, and a seeded under-60 comparison set. The under-60 set has 219 speakers, not 492:
  candidates were kept at 1 in 40 while streaming, to bound disk use.

**What it does not say.** Common Voice is read speech on the speaker's own microphone. Ages are
self-reported. It is not conversation, not speech at a wrist, and not speech from people with the
conditions IRA CARE's users may have. F8.d (consented recordings of older people) and F8.e
(listening sessions) remain the measure of that.

## Would fine-tuning the recogniser help older users? (round 13, 1 December 2026)

The owner asked whether fine-tuning speech recognition would measurably help IRA CARE's older users. The
answer from the evidence so far is **not yet**, for three reasons:

1. **Where recognition runs.** IRA CARE's speech is recognised on the device: the watch uses Android's
   recogniser and the phone uses the platform's. Neither can be fine-tuned by us. faster-whisper (`voice/`) is
   in the inherited code, which round 13 took out of the API image (D-120). A fine-tuned Whisper would help
   only if IRA CARE first chose to run its own recogniser.
2. **No gap to close on read speech.** The 30 November measurement above found older speakers' word error rate
   *lower* than the comparison group's (6.9 % against 9.3 %, 492 speakers aged 60 and over). Fine-tuning on read
   older speech has no measured gap to close.
3. **The data that would show a gap does not exist yet.** That is conversational speech from older people at a
   wrist, in a home, including people with conditions that change speech. It needs consented recordings (F8.d)
   and listening sessions (F8.e), which require people and consent, not compute. No public, commercially usable
   set of that kind was found.

**What would change this:** consented recordings showing a gap, or a decision to run IRA CARE's own recogniser.
Then the existing harness (`scripts/eval/speech_wer.py --by-age`) is the measure, before and after any
fine-tune.
