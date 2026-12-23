"""
The smoke test's server step, run against this source install instead of a built binary.

A real server process on a real port: this is the check that tells a release whether
`server` works, so it is worth a few seconds here to know the check itself works. The
server gets its own --config and a scratch working directory, so the developer's real
configuration is never read. The module is marked `real_home`, so the autouse
`isolated_config` leaves HOME alone: moving it hides a user-site install of the
dependencies from the child process.
"""

import struct
import sys
import time
from pathlib import Path

import pytest

from scripts.runtime import smoke

pytestmark = pytest.mark.real_home

SOURCE = [sys.executable, "-m", "chronicler"]


def test_a_server_started_from_source_answers_ping(capsys):
    smoke.ping_server(SOURCE)

    assert "server answered ping" in capsys.readouterr().out


def test_a_server_that_exits_fails_the_check_straight_away():
    """A build without the server component exits; the check must not wait out its timeout."""
    started = time.monotonic()

    with pytest.raises(SystemExit, match="did not answer"):
        smoke.ping_server([sys.executable, "-c", "raise SystemExit(1)"], timeout=60)

    assert time.monotonic() - started < 30


def test_nothing_listening_is_not_an_answer():
    assert smoke.ping(smoke.free_port(), "key") is None


def test_a_rejected_key_fails_at_once_rather_than_waiting_out_the_timeout(monkeypatch):
    """A 403 will not turn into an answer by asking again."""
    started = time.monotonic()
    real_ping = smoke.ping

    def wrong_key(port, _api_key):
        return real_ping(port, "not-the-key")

    monkeypatch.setattr(smoke, "ping", wrong_key)
    with pytest.raises(SystemExit, match="HTTP 403"):
        smoke.ping_server(SOURCE, timeout=60)

    assert time.monotonic() - started < 30


def test_an_answer_that_is_not_json_is_reported_as_it_is(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return b"<html>proxy error</html>"

    class Opener:
        def open(self, *_args, **_kwargs):
            return Response()

    monkeypatch.setattr(smoke.urllib.request, "build_opener", lambda *_: Opener())

    assert smoke.ping(1, "key") == "<html>proxy error</html>"


# -- Windows resources (ticket 108) -------------------------------------------

ICON_GROUP, VERSION_INFO = 14, 16


def pe_file(path: Path, *types: int) -> Path:
    """A 64-bit PE header with one section: a resource directory that lists these types."""
    optional_size = 240
    data = bytearray(0x600)
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HH", data, 0x80 + 6, 1, 0)
    struct.pack_into("<H", data, 0x80 + 20, optional_size)
    optional = 0x80 + 24
    struct.pack_into("<H", data, optional, 0x20B)
    struct.pack_into("<H", data, optional + 68, 3)
    if types:
        directory = optional + 112 + 2 * 8
        struct.pack_into("<II", data, directory, 0x2010, 0x100)
    section = optional + optional_size
    data[section : section + 8] = b".rsrc\0\0\0"
    struct.pack_into("<IIII", data, section + 8, 0x200, 0x2000, 0x200, 0x400)
    # Not at the start of the section, and after one named type, as in a real file.
    root = 0x410
    struct.pack_into("<HH", data, root + 12, 1, len(types))
    struct.pack_into("<II", data, root + 16, 0x80000000, 0x80000000)
    for index, kind in enumerate(types):
        struct.pack_into("<II", data, root + 24 + 8 * index, kind, 0x80000000)
    path.write_bytes(bytes(data))
    return path


def test_an_executable_with_icon_and_version_passes(tmp_path):
    executable = pe_file(tmp_path / "a.exe", 3, ICON_GROUP, VERSION_INFO)

    smoke.check_resources(executable)


@pytest.mark.parametrize(
    "types, missing",
    [
        ((), "no icon and no version info"),
        ((VERSION_INFO,), "no icon$"),
        ((ICON_GROUP,), "no version info$"),
    ],
)
def test_an_executable_without_them_fails(tmp_path, types, missing):
    """Ticket 108: a build could lose the icon again with nothing to say so."""
    with pytest.raises(SystemExit, match=missing):
        smoke.check_resources(pe_file(tmp_path / "a.exe", *types))


def test_the_subsystems_report_fails_on_an_executable_without_resources(
    tmp_path, monkeypatch, capsys
):
    pe_file(tmp_path / "Chronicler-gui.exe")
    monkeypatch.setattr(sys, "argv", ["smoke.py", "--subsystems", str(tmp_path)])

    with pytest.raises(SystemExit, match="Chronicler-gui.exe"):
        smoke.main()

    assert "Chronicler-gui.exe: console" in capsys.readouterr().out


def test_the_runtime_has_to_name_the_file_that_was_started(tmp_path, monkeypatch):
    """Without it "Start with Windows" is not offered (ticket 120)."""
    binary = tmp_path / "Chronicler-console"
    binary.touch()
    (tmp_path / "other").touch()
    monkeypatch.chdir(tmp_path)

    def knows(told: object) -> bool:
        where = f"prefix=/x\nlauncher={told}\nflet_client=/y\n"
        return smoke.knows_its_launcher(where, Path("Chronicler-console"))

    assert knows(binary)
    assert knows(tmp_path / "." / ".." / tmp_path.name / binary.name)
    assert not knows(tmp_path / "other")
    assert not knows(tmp_path / "gone")
    for told in ("1", "None", "", "Chronicler-console"):
        assert not knows(told)
