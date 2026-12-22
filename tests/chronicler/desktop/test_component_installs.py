"""The installs started from the settings page, which go on when the page is left."""

import asyncio
import threading
from unittest.mock import AsyncMock, MagicMock

import pytest

from chronicler.core import extras
from chronicler.core.extras import InstallResult
from chronicler.desktop.component_installs import ComponentInstalls, State


class Machine:
    """What is installed here; `install` works like the real one, on a worker thread."""

    def __init__(self):
        self.errors: dict[str, Exception | None] = {}
        self.gates: dict[str, threading.Event] = {}
        self.results: dict[str, InstallResult] = {}
        self.order: list[str] = []
        self.running = 0
        self.most_at_once = 0

    def import_error(self, name):
        return self.errors.get(name, ImportError("no module"))

    def install(self, name):
        self.order.append(name)
        self.running += 1
        self.most_at_once = max(self.most_at_once, self.running)
        if name in self.gates:
            assert self.gates[name].wait(5)
        self.running -= 1
        result = self.results.get(name, InstallResult(ok=True, output=""))
        if result.ok:
            self.errors[name] = None
        return result


@pytest.fixture
def machine(monkeypatch):
    machine = Machine()
    monkeypatch.setattr(extras, "import_error", machine.import_error)
    monkeypatch.setattr(extras, "install", machine.install)
    monkeypatch.setattr(extras, "lacks_system_library", lambda name: False)
    monkeypatch.setattr(extras, "is_installable", lambda name: True)
    return machine


def _installs(*names, on_installed=None):
    return ComponentInstalls(names, on_installed or AsyncMock(), MagicMock())


async def _until(condition):
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.001)


@pytest.mark.asyncio
async def test_checking_tells_what_is_installed(machine):
    machine.errors["recording"] = None
    installs = _installs("recording", "server")
    assert installs.status("recording").state is State.CHECKING

    await installs.check()

    assert installs.status("recording").state is State.INSTALLED
    assert installs.status("server").state is State.MISSING


@pytest.mark.asyncio
async def test_a_component_without_its_system_library_is_installed_and_says_so(
    machine, monkeypatch
):
    machine.errors["recording"] = OSError("PortAudio library not found")
    monkeypatch.setattr(extras, "lacks_system_library", lambda name: name == "recording")
    installs = _installs("recording", "server")

    await installs.check()

    assert installs.status("recording").state is State.INSTALLED
    assert installs.status("recording").lacks_library is True
    assert installs.status("server").lacks_library is False


@pytest.mark.asyncio
async def test_an_install_goes_from_installing_to_installed(machine):
    machine.gates["server"] = threading.Event()
    on_installed = AsyncMock()
    installs = _installs("server", on_installed=on_installed)
    await installs.check()
    seen = []
    installs.listen(lambda: seen.append(installs.status("server").state))

    task = installs.start("server")
    await _until(lambda: machine.order == ["server"])
    assert installs.status("server").state is State.INSTALLING
    on_installed.assert_not_awaited()
    machine.gates["server"].set()
    await task

    assert seen[0] is State.WAITING
    assert seen[-1] is State.INSTALLED
    on_installed.assert_awaited_once()
    assert "ready" in installs.notify.call_args.args[0]


@pytest.mark.asyncio
async def test_a_second_one_waits_its_turn(machine):
    machine.gates["server"] = threading.Event()
    installs = _installs("server", "recording")
    await installs.check()

    first, second = installs.start("server"), installs.start("recording")
    await _until(lambda: machine.order == ["server"])
    assert installs.status("recording").state is State.WAITING
    machine.gates["server"].set()
    await asyncio.gather(first, second)

    assert machine.order == ["server", "recording"]
    assert machine.most_at_once == 1


@pytest.mark.asyncio
async def test_starting_one_that_already_runs_does_not_start_it_again(machine):
    installs = _installs("server")
    await installs.check()

    await asyncio.gather(installs.start("server"), installs.start("server"))

    assert machine.order == ["server"]


@pytest.mark.asyncio
async def test_a_failed_install_keeps_the_reason_and_can_be_tried_again(machine):
    machine.results["server"] = InstallResult(ok=False, output="No space left on device")
    on_installed = AsyncMock()
    installs = _installs("server", on_installed=on_installed)
    await installs.check()

    await installs.start("server")

    assert installs.status("server").state is State.MISSING
    assert installs.status("server").error == "No space left on device"
    on_installed.assert_not_awaited()
    await installs.check()
    assert installs.status("server").error == "No space left on device"

    machine.results.clear()
    await installs.start("server")
    assert installs.status("server").state is State.INSTALLED
    assert installs.status("server").error == ""


@pytest.mark.asyncio
async def test_an_install_that_raises_does_not_block_the_next(machine, monkeypatch):
    def crash(name):
        raise RuntimeError("boom")

    installs = _installs("server", "recording")
    await installs.check()
    monkeypatch.setattr(extras, "install", crash)
    await installs.start("server")
    assert installs.status("server").error == "boom"

    monkeypatch.setattr(extras, "install", machine.install)
    await installs.start("recording")
    assert installs.status("recording").state is State.INSTALLED


@pytest.mark.asyncio
async def test_checking_leaves_a_running_install_alone(machine):
    """Opening the settings page again while one runs."""
    machine.gates["server"] = threading.Event()
    installs = _installs("server")
    await installs.check()
    task = installs.start("server")
    await _until(lambda: machine.order == ["server"])

    await installs.check()

    assert installs.status("server").state is State.INSTALLING
    machine.gates["server"].set()
    await task


@pytest.mark.asyncio
async def test_a_page_that_was_left_is_no_longer_told(machine):
    installs = _installs("server")
    listener = MagicMock()
    stop = installs.listen(listener)

    stop()
    await installs.check()

    listener.assert_not_called()


@pytest.mark.asyncio
async def test_a_slow_check_does_not_undo_an_install_that_finished_meanwhile(machine, monkeypatch):
    checking, go_on = threading.Event(), threading.Event()
    installs = _installs("server")

    def slow(name):
        checking.set()
        assert go_on.wait(5)
        return ImportError("no module")

    monkeypatch.setattr(extras, "import_error", slow)
    check = asyncio.ensure_future(installs.check())
    await _until(checking.is_set)
    monkeypatch.setattr(extras, "import_error", machine.import_error)
    await installs.start("server")
    go_on.set()
    await check

    assert installs.status("server").state is State.INSTALLED


@pytest.mark.asyncio
async def test_an_install_that_brings_another_one_too_shows_on_both(machine, monkeypatch):
    """Running from source, transcription brings all that normalization needs."""

    def install(name):
        machine.errors["normalization"] = None
        return machine.install(name)

    monkeypatch.setattr(extras, "install", install)
    installs = _installs("transcription", "normalization")
    await installs.check()
    assert installs.status("normalization").state is State.MISSING

    await installs.start("transcription")

    assert installs.status("normalization").state is State.INSTALLED
