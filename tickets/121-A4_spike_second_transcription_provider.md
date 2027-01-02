# 121-A4_spike_second_transcription_provider

## Spike: decide whether to add Cohere Transcribe 2 next to Whisper

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Low: Whisper keeps working if nothing is done. Change risk: none while it is a spike |
| reach | Everyone who transcribes a track in one of its 14 languages |
| effort | S |
| evidence | Measured on 2026-12-31 on a Linux machine with 4 processor cores: four tracks of 6 minutes, three silent files and 40 short clips. Claims of others are marked as such. Not tried: Windows, a GPU, a recording of our own |
| touches | this ticket, and new tickets for what it decides |

### description

Whisper is the only engine, through faster-whisper, whose last release is of 2025-10-31 (see 122).

Cohere released two open models on 2026-12-07, under Apache 2.0: Transcribe 2 (2B parameters) and Transcribe 2
Nano (450M). Both do 14 languages, Dutch included, and time every word.
[Model card](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) ·
[Nano](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano)

What Cohere publishes, error rates in percent, lower is better:

| | Transcribe 2 | Nano | Whisper large-v3 | A tuned Whisper turbo |
| --- | --- | --- | --- | --- |
| Open ASR Leaderboard, English, 7 public sets | 4.39 | 5.22 | 7.84 | 4.96 |
| The same, all 9 sets | 4.97 | 5.77 | 8.24 | 5.65 |
| FLEURS, Dutch (Cohere's own run) | 3.48 | 4.80 | 5.39 | 5.09 |
| HushBench, silent clips with text (Cohere's own run) | 0.00 | 0.61 | - | - |

The last column is `thewhisper-large-v3-turbo`, not the `turbo` the app uses. It shows that Nano's lead over a
good turbo is small on read and prepared speech.

#### Ways to run it

| | New in the download | For | Against |
| --- | --- | --- | --- |
| [transcribe.cpp](https://github.com/handy-computer/transcribe.cpp), `transcribe-cpp` on PyPI | 23 MB on Linux, 18 MB on Windows | MIT. No torch. Wheels for both systems. Cancelling works. Also runs Parakeet and Whisper | Version 0.6, calls itself "in development". Writes text on perfect silence, see answer 4 |
| [onnx-asr](https://pypi.org/project/onnx-asr/) | 0.4 MB; `onnxruntime` is there already | MIT. The smallest step | Its export of Transcribe 2 is of 2026-12-31. Not tried |
| `transformers` with torch | 5.7 GB on disk on Linux | Cohere's own code | Too large |
| Cohere's API | nothing | Nothing to run | The audio leaves the machine. Files up to 25 MB |

### questions to answer

1. Is it more accurate than Whisper on tracks like ours?
2. Can lines be made from its words, and are their times right?
3. What does it cost to install and to run without a GPU?
4. Does it stay quiet in silence?
5. What happens outside its 14 languages?
6. What has to change in the code?
7. **Open:** does it hold on a real recording, in Dutch, on Windows?
8. **Open:** does Whisper lose very short answers since 123?

### answers

The meeting tracks are one speaker's headset from the AMI corpus, put back at their original times with quiet
noise between, so 32% and 44% is speech. The Dutch tracks are clips from VoxPopuli (parliament) and FLEURS (read
aloud) with pauses between. All have a human transcript. These sets are public, so any of the models may have
been trained on them. The first three rows are Whisper, called as the app does, with the language given.

**1. Yes, on these tracks.** Word errors in percent:

| | Meeting 1 | Meeting 2 | Dutch parliament | Dutch, read |
| --- | --- | --- | --- | --- |
| Whisper `base`, the default | 20.8 | 15.4 | 26.3 | 51.3 |
| Whisper `turbo` | 50.5 | 17.9 | 22.8 | 14.0 |
| Whisper `turbo`, silence skipped (123) | 20.0 | 11.7 | 12.9 | 6.5 |
| Nano, silence skipped | 11.1 | 4.7 | 11.0 | 5.2 |
| Nano | 11.4 | 6.6 | 11.3 | 5.7 |
| Transcribe 2 | 15.9 | 7.5 | 10.5 | 4.3 |
| Parakeet TDT 0.6B v3 | 25.1 | 6.8 | 14.3 | 8.3 |

Most of the lead over Whisper in Dutch disappears once Whisper skips silence. In conversation Nano stays well
ahead. Ticket 123 has since
made `turbo` a little better still: 14.9, 14.3, 12.0 and 5.8, which is what Nano has to beat. Each track has 370 to 692 words, so a difference of one or two points means nothing.

Others found different things: a few people report results on their own recordings that are worse than Whisper's.
Those were seen in search results and not read in full.

**2. Yes, and this is the strongest argument.** Lines were cut where a speaker pauses for 0.8 seconds. In the
meetings half of them start within 0.02 seconds of the human transcript. For Whisper `turbo` that is 0.31 to 0.85
seconds, and 0.16 to 0.28 with silence skipped. The test makes it easy for all of them: the speech was put
back with sharp edges, exactly at the times it is compared with. Chronicler puts the lines of all speakers in order by their start,
so this decides who seems to answer whom.

**3. Little.** On the processor, with 8-bit models:

| | Model download | Memory | Times faster than the recording |
| --- | --- | --- | --- |
| Whisper `base` | 145 MB | 0.7 GB | 10 to 24 |
| Whisper `turbo` | 1.6 GB | 2.3 GB | 2 to 3 |
| Whisper `turbo`, silence skipped | 1.6 GB | 2.3 GB | 4 to 12 |
| Nano | 528 MB | 1.0 GB | 13 to 17 |
| Nano, silence skipped | 528 MB | not measured | 22 to 39 |
| Transcribe 2 | 2.4 GB | 2.8 GB | 3 |

**4. Only with silence skipped.** On noise and clicks all three stay quiet, and on perfect digital silence
Transcribe 2 and Parakeet do too. **Nano wrote 624 words on two minutes of perfect silence** through
transcribe.cpp, as soon as a language is given. A program that records a track per speaker may well write such
silence. Cohere's own code gives no text for the same input, so it is the port, also at full precision. Finding
the speech first solves it: no text, and 143 of 145 words on a track where it had written 910.

**5. It has to be refused by us.** Swedish as the language gives a clear error. Swedish with automatic detection
gives German-looking nonsense and no warning. Our list offers Swedish, Danish, Norwegian and Finnish by default,
so Whisper has to stay. In 40 short Dutch clips, detection was right about as often as when told the language
(25.0% against 24.4% errors), but a few came out in another language.

**6. Less than expected.**

- The name of the model says which engine it is, so the cache key and `transcription_model` work as they are. No
  migration, and no `provider` on `Task`, for this.
- Lines have to be made from words. transcribe.cpp only has one segment for each piece of about 30 seconds.
- It does not report progress. Transcribing each stretch of speech by itself gives that, and a place to cancel.
- The silence threshold and `compute_type` mean nothing here and have to be hidden.
- `clean`, which leaves out "uh" and repetitions, changed next to nothing in the one minute that was tried.

**7. Not yet.** See the gate.

**8. Not known.** Since 123 Whisper times its words. faster-whisper 1.2.1 then gives a segment the times of its
words, and leaves out a segment that starts and ends at the same moment (`generate_segments` in `transcribe.py`).
So a single "Yes." whose word is timed to one moment would disappear without a message. That comes from reading
the code. It did not happen in one clip of 13 seconds, with `tiny` and `base`, which is too little to say.

To check on the real recording of the gate, with the model that is used: count the segments that
`add_word_timestamps` leaves with an equal start and end, and listen to what was said there. If it happens, keep
the times that the segment had before. It also counts for the comparison: Nano has to beat a Whisper that does
not lose them.

### other models

| Model | Why not now |
| --- | --- |
| Parakeet TDT 0.6B v3 (CC-BY-4.0) | The second choice. 25 European languages, Swedish, Danish and Finnish among them, and it times words. Less accurate here on three of the four tracks. Same engine, so easy to add later |
| Qwen3-ASR 1.7B | Needs a second model for times, and is weaker in Dutch (6.86 against 3.48 on FLEURS, by Cohere's run) |
| Hosted: Gemini Transcribe 1, Scribe v3, Cohere's API | The audio leaves the machine. A decision of its own, on the roadmap |

### gate

Decided before the last test, so that the answer is not a matter of taste. The comparison is with Whisper `turbo`
after 123. On one real conversation of at least 30 minutes, with most of it in Dutch:

- **Accuracy.** In 100 lines that a person checks, Nano has no more errors than Whisper, and no invented sentence.
- **Order.** The lines of all speakers together are in the right order at least as often.
- **Silence.** No text where nobody speaks.
- **Windows.** It installs as a component in a release, and runs, without a GPU.
- **Speed.** No slower than Whisper.

All pass: build it. One fails: write down which, and whether Transcribe 2, Parakeet or onnx-asr would pass.

Before, the comparison was to be with Whisper's own line times. Those are the less accurate ones, so agreeing with
them says little.

### decision

To be made after the last test. So far it points to: **add Nano next to Whisper, through transcribe.cpp, as a
component of its own, always with silence skipped. Whisper stays**, for the other languages and as the default.

Then come these tickets:

1. An engine behind `transcribe_audio`, chosen by the model, with its own languages and settings. M
2. Nano as a component: the lock, the download, stretches of speech, lines from words, progress. M
3. The dialog and Settings: models by engine, and only the languages that the model knows. S

### related tickets

- (BLOCKER) [123-M21_skip_silence](123-M21_skip_silence.md): makes Whisper a fair opponent, and the same step is needed here
- (RELATED) [122-H10_source_install_cannot_transcribe](122-H10_source_install_cannot_transcribe.md): the risk of a single engine
- (RELATED) [116-L24_silence_threshold_advice](116-L24_silence_threshold_advice.md): the advice is about Whisper only
