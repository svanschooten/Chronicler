# 123-M21_skip_silence

## Whisper transcribes the silence too, and writes text there

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: invented lines, missed speech and lines at the wrong time. Change risk: medium, very quiet speech could be taken for silence. |
| reach | Everyone who transcribes a track per speaker, most of which is silence |
| effort | S |
| evidence | reproduced with faster-whisper 1.2.1 called as the app does. Measurements in [121](121-A4_spike_second_transcription_provider.md#answers) |
| touches | `chronicler/core/processing/transcriber.py`, `chronicler/core/config_sections.py`, the settings page, `docs/transcription.md` |

### description

In a conversation with a track per speaker, most of each track is silence. faster-whisper can find the speech
first (`vad_filter`, with a model that is inside the package), and the app does not use it.

On the same tracks, on a CPU:

| | `turbo` as it is | `turbo` with `vad_filter` |
| --- | --- | --- |
| Three silent files of 2 minutes | text in all three | no text |
| Word errors, English meeting tracks | 50.5% and 17.9% | 20.0% and 11.7% |
| Word errors, Dutch tracks | 22.8% and 14.0% | 12.9% and 6.5% |
| Time for 6 minutes of a meeting track | 173 s | 29 s |

With `base`, the default, the silent files become empty too. The word errors go down a lot on one track (51% to
35%), stay the same on one, and go up a little on the two meetings (21% to 22%, 15% to 18%).

### proposed fix

1. Turn on `vad_filter`, with a setting to turn it off.
2. Measure `word_timestamps=True` with it. A line can still stretch over a pause that was cut out, and lines of
   several speakers are put in order by their start.
3. Listen for quiet speech that is lost, on a real recording, before it becomes the default.
4. Say in the docs what is left for the silence threshold to do.

Consider `turbo` as the default model afterwards: it is much better than `base` in Dutch, but a larger download
(1.6 GB instead of 145 MB) and slower.

### outcome

On by default, with a switch in Settings and in the transcribe dialog. Word times, and cutting a line at a pause of a
second, turned out to be needed for the order of speakers. With `turbo`:

| | Meeting 1 | Meeting 2 | Dutch parliament | Dutch, read |
| --- | --- | --- | --- | --- |
| Word errors before, % | 50.5 | 17.9 | 22.8 | 14.0 |
| Word errors now, % | 14.9 | 14.3 | 12.0 | 5.8 |
| Seconds of line time in silence, before | 196 | 145 | 63 | 40 |
| Seconds of line time in silence, now | 2 | 3 | 4 | 0 |
| Times faster than the recording, before | 2.1 | 2.8 | 2.7 | 3.2 |
| Times faster than the recording, now | 8.2 | 6.1 | 3.0 | 4.3 |

`base` gains less: its errors go from 20.8, 15.4, 26.3 and 51.3 to 23.5, 15.1, 26.0 and 35.8, and it gets up to a quarter slower,
because timing the words takes time. All silent files stay empty.

Two things were tried and left out. A more sensitive speech detector (threshold 0.35) was no better. Not giving
Whisper its previous text (`condition_on_previous_text`) made lines longer and less well timed. Skipping only
silences of two seconds, the default of faster-whisper, once gave a runaway "yeah, yeah, yeah" of 111 words. With
half a second that did not happen in these runs, but it can with any Whisper.

A line that was cut at a pause is marked, so that a clean does not delete a second "Yes." as a repeat. When no speech
is found in a track that already has lines, they stay and the task fails.

Not checked on a recording of our own. Whether very short answers get lost is question 8 of
[121](121-A4_spike_second_transcription_provider.md).

### related tickets

- (RELATED) [116-L24_silence_threshold_advice](116-L24_silence_threshold_advice.md): the other guard against invented text
- (BLOCKS) [121-A4_spike_second_transcription_provider](121-A4_spike_second_transcription_provider.md): Whisper with this is what a second engine has to beat
