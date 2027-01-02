# Transcription parameters

`chronicler/core/processing/transcriber.py`,
`chronicler/core/processing/handlers/transcribing.py`

Nothing about transcription is hardcoded any more. Every value resolves through the same
three-level chain:

```text
explicit task payload  →  settings.transcription  →  the field's own default
```

| Parameter | Setting | Default |
| --------- | ------- | ------- |
| `language` | `transcription.language` | unset, meaning auto-detect |
| `no_speech_threshold` | `transcription.no_speech_threshold` | `0.6` |
| `skip_silence` | `transcription.skip_silence` | on |
| `model_size` | `transcription.model_size` | `base` |
| `device` | `transcription.device` | `cpu` |
| `compute_type` | `transcription.compute_type` | `int8` |

A segment is dropped as silence when the model's no-speech probability is **above**
`no_speech_threshold` and it was not sure of the words either. So a lower value drops more,
and helps against invented phrases.

With silence skipped the model hardly sees any, so the threshold then does little. It still
matters with *Skip silence* off.

## Skipping silence

A track per speaker is mostly silence, and Whisper writes text there. With `skip_silence`,
faster-whisper first finds the speech with a small model that is part of its package, and
transcribes only that. The times of the lines stay those of the whole track.

- Silences from half a second (`MIN_SILENCE_MS`) are left out.
- One segment can hold words from both sides of a silence. Its words are therefore timed
  (`word_timestamps`), and a pause of a second (`LINE_ENDS_AFTER_PAUSE`) starts a new line.
  Otherwise an answer gets the time of what the speaker said before the pause, and comes before
  the question.
- Very quiet speech can be taken for silence. In a test with meeting tracks, over 90% of the
  speech was still found at -65 dBFS, and at -75 dBFS a quarter to most of it was lost. Turn the
  option off for such a track, or normalize it first.
- When no speech is found in a track that already has lines, the task fails and the lines stay.
  A track without lines just stays empty.
- A line that was cut at a pause is marked in the `part_of_segment` column, for
  [cleaning](cleaning.md).

Measured on two English meeting tracks and two Dutch ones with `turbo`: ticket 123.

## Language

Previously `model.transcribe()` was called with no language at all, so Whisper
re-detected per file. On a short or noisy track that misfires, and because one track is
one speaker, a single mis-detection corrupts that participant's entire contribution.

`auto` is a real, selectable value rather than the absence of one. It matters because
absence means "fall back to the configured default" — so with a workspace configured for
Dutch, a task still needs a way to say *this* track is auto-detected. `auto` on the task
payload resolves to `None` at the model boundary.

`language_choices()` builds the picker's options: `auto` first, then the configured
`transcription.available_languages`, the UI locales, and the currently configured
language, deduplicated and sorted. The available list is itself a setting, so a language
that is not in the default set can be added without a code change.

## Model cache

Models are cached by `(model_size, device, compute_type)`, not by size alone. Switching
device or precision has to build a new model; keying on size alone would silently hand
back a CPU model after the user selected CUDA.

Only the most recently used model stays loaded: loading a different one drops the previous,
so trying several sizes does not keep them all in memory.

## What a run recorded

The effective language and model are written onto the source record
(`transcription_language`, `transcription_model`), so a track shows what it was actually
transcribed with rather than what the settings happen to say now.

The handler also marks the source `RUNNING` before starting and `FAILED` with the error
if it raises — so a failure is visible in the Sources panel, not only in the task list.

## The missing-extra guard

`faster-whisper` is imported lazily *inside* `_get_model`, so a missing `transcription`
extra only surfaces when a model is actually built. The `ImportError` guard therefore
wraps the **call**, not the import. It used to wrap an import that could never fail,
which meant the helpful "install the extra" message never actually appeared.

## Subtitles

`ExportService.export_srt` renders SubRip directly — the format is a counter, two
timestamps and a blank line, which is not worth a dependency.

It passes `require_real_timestamps=True`, which refuses a transcript whose timings are
synthetic line indices (`0→1`, `1→2`, `2→3` …) rather than real seconds. That is what the
text importer writes when a source carries no timings of its own, and subtitles built
from it would be silently meaningless.

Each line records this in a nullable `synthetic_timing` column: the importer sets it
when it has no timestamps, the transcriber clears it, and cleaning or deleting lines
keeps it. Rows older than the column have `NULL`, and for those a transcript of two or
more lines counts as synthetic when every start and end time is a whole number.
That fallback can wrongly refuse an old text import whose real timestamps were all whole
seconds. A flagged single line is judged by its flag, so a one-line text import is refused
too. A chronicle that mixes text-imported and transcribed lines counts as real as soon as
one line is flagged `false`, so its SRT can include index-based cues.

Cues with a zero or reversed duration are given a half-second minimum so players do not
skip them.

## Where a run's parameters come from

Three layers, narrowest wins:

| Layer | Holds | Set from |
| ----- | ----- | -------- |
| `TranscriptionSettings` | the defaults | the Settings page's *Transcription defaults* section, or the config file |
| The task payload | this run's overrides | the transcribe dialog |
| `TranscriptionParameters` | what actually runs | `TranscribeHandler.transcription_parameters()` |

Language, Whisper model, silence threshold, skip-silence and normalize-first are all in both places on
purpose: the Settings page is where you set what you almost always want, and the dialog
is where you deviate for one track without changing it. `data.get(key, default)` means an
absent key falls back rather than overriding with None.

`auto` is the UI's word for "detect the language". It survives into the task payload as
`"auto"` and becomes `None` in `transcription_parameters()`, which is what faster-whisper
wants — so the stored task still records what was asked for.

## Choosing a speaker is part of transcribing

A track is assumed to be one speaker, so a transcribe run needs a name before it can
start. That name is chosen in the transcribe dialog, not in a separate step: the row's
one button says transcribe, and everything the run needs is in the form it opens.

*Save speaker only* covers the case where assignment really is all that was wanted — an
imported text transcript, or correcting a name on an already-transcribed track. It
assigns and queues nothing, and its label says so. Previously the same dialog's confirm
button said "Transcribe" in both cases, which meant picking a speaker silently started a
transcription.

The names offered are every speaker in the workspace, not just this chronicle's — see
[speakers.md](speakers.md).

## Re-running a track

Transcribing a track again replaces the lines that track produced, and nothing else.
Other tracks, including another track for the same speaker, are left alone. Edits made
to the replaced lines are lost, so the dialog warns before a re-run. See
[audio-sources.md](audio-sources.md#lines-remember-their-track).

The dialog's *Start offset* shifts every timestamp the track produces. Leave it at 0 for
tracks recorded side by side. For sequential parts of one recording, set each later part
to the second it starts at. The offset is stored on the track and reused on a re-run.
*Save speaker only* does not save it.
