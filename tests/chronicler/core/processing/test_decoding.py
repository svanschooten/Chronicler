"""Whether faster-whisper can read a file with the PyAV it is installed with. Ticket 122."""

import wave

import pytest

from tests.extras import require_extra

require_extra("transcription")


def test_faster_whisper_reads_an_audio_file(tmp_path):
    from faster_whisper import decode_audio

    path = tmp_path / "second.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"\x00\x10" * 16000)

    assert len(decode_audio(str(path))) == pytest.approx(16000, abs=200)
