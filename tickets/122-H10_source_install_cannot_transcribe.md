# 122-H10_source_install_cannot_transcribe

## A new install from source cannot transcribe anything

### info

| | |
| --- | --- |
| importance | high |
| danger level | High: every transcription fails. Nothing is lost. Change risk: low. |
| reach | Whoever installs the transcription extra from source now. Releases are not affected: their lock has `av` 18.1.1 |
| effort | XS |
| evidence | reproduced with faster-whisper 1.2.1 and `av` 19.1.0, outside the app. The versions are what `uv pip compile` picks for our extras on 2026-12-31 |
| touches | `pyproject.toml`, a test |

### description

faster-whisper 1.2.1 opens a file with `av.open(..., metadata_errors="ignore")`. `av` 19 no longer
has that argument, so it fails on every file:

    TypeError: open() got an unexpected keyword argument 'metadata_errors'

The `transcription` extra does not name `av`, and `normalization` allows everything below 20. faster-whisper
1.2.1 is of 2025-10-31 and is the newest on PyPI. Its repository has changed the call, but that is not
released.

CI does not see it: it installs the extras and imports them, and only the release workflow transcribes.

### proposed fix

`av>=12,<19` in both extras, and a test with every extra that decodes a short file through faster-whisper.
Raise the limit when a faster-whisper release supports `av` 19.

### related tickets

- (RELATED) [101-H8_withdrawn_av_in_locks](101-H8_withdrawn_av_in_locks.md): `av` in the release
- (RELATED) [121-A4_spike_second_transcription_provider](121-A4_spike_second_transcription_provider.md): the only engine depends on a package that has had no release for 14 months
