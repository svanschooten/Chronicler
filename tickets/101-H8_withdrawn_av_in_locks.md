# 101-H8_withdrawn_av_in_locks

## The release installs a withdrawn audio library

### info

| | |
| --- | --- |
| importance | high |
| danger level | High: decoding an unusual audio file can corrupt memory and crash the app. Change risk: low. |
| reach | Every release build with transcription or normalization, 1.2.4 included |
| effort | S |
| evidence | inferred from PyPI (2026-12-22); the crash itself was not reproduced |
| touches | `scripts/runtime/locks.py`, `scripts/runtime/locks/`, `tests/scripts/runtime/test_locks.py`, `docs/runtime-build.md` |

### description

The transcription and normalization locks pin `av` 18.1.0. PyPI lists it as yanked: "Memory
corruption (double free) when decoding audio with custom channel layouts. Upgrade to
18.1.1". pip still installs it, because a hash-pinned version is allowed to be yanked, and
only prints a warning.

Five other locked packages have published advisories:

| Package | Locked | Fixed in | Matters here |
| ------- | ------ | -------- | ------------ |
| `certifi` | 2026.7.22 | 2026.10.18 | Somewhat: it trusts a root certificate whose intermediates leaked their keys |
| `msgpack` | 1.2.2 | 1.2.3 | Little: a memory leak on malformed input, and Flet's own client is the only sender |
| `oauthlib` | 3.3.1 | 4.0.1 | No: the advisories are about running an OAuth server |
| `filelock` | 3.32.7 | 4.2.1 | Probably not: only huggingface-hub uses it, for its download cache. Its 40 advisories were not all read |
| `pillow` | 12.3.0 | 13.0.0 | Probably not: only fpdf2 uses it, and the PDF export places no images. Found while doing this ticket. Of its 59 advisories, 12 titles were read |

The last column is a judgement from reading the summaries, not a test.

### proposed fix

1. Give `locks.py` an `--upgrade-package NAME` option, passed on to uv. Today there is only
   `--upgrade`, which on 2026-12-22 moved almost every package at once, SQLAlchemy to 2.1 and
   huggingface-hub to 2.8 among them. That is too much for a fix release.
2. Use it for `av` and the five above. If one needs a new major version of something else,
   leave that one and write down why.
3. Release this as 1.2.5 without waiting for the rest of the wave. The locks change, so an
   existing set keeps the old version until a component is installed again: say so in the
   release notes, with the command.

Not in this: a check that warns about yanked or vulnerable pins. Dependabot does not read
these locks, so the next one will also be found by chance. That deserves a ticket of its own
if it is wanted.

Done when the locks hold no yanked version, and the smoke test transcribes with them on Linux and Windows.

### related tickets

- (RELATED) [067-M11_normalization_extra_numpy](067-M11_normalization_extra_numpy.md): added `numpy` to the same component
- (RELATED) [102-S21_component_sets_in_the_app](102-S21_component_sets_in_the_app.md): can go before or after this
