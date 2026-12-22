"""The installs started from the settings page, which go on when the page is left."""

import asyncio
import threading
from unittest.mock import AsyncMock, MagicMock

import pytest

from chronicler.core import components, extras
from chronicler.core.config import Mode, Settings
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
        self.removed: set[str] = set()
        self.remove_result = InstallResult(ok=True, output="")
        self.outdated = False
        self.updated: list[str] = []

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
            self.removed.discard(name)
        return result

    def remove(self, names):
        """As in a release: what this process loaded goes on until the restart."""
        self.order += [f"remove {name}" for name in names]
        if self.remove_result.ok:
            self.removed.update(names)
        return self.remove_result


@pytest.fixture
def machine(monkeypatch):
    machine = Machine()
    monkeypatch.setattr(extras, "import_error", machine.import_error)
    monkeypatch.setattr(extras, "install", machine.install)
    monkeypatch.setattr(components, "remove", machine.remove)
    monkeypatch.setattr(components, "removed_after_restart", lambda: sorted(machine.removed))
    monkeypatch.setattr(components, "outdated", lambda: machine.outdated)
    monkeypatch.setattr(components, "updated_after_restart", lambda: machine.updated)
    monkeypatch.setattr(extras, "lacks_system_library", lambda name: False)
    monkeypatch.setattr(extras, "is_installable", lambda name: True)
    return machine


def _installs(*names, on_installed=None, auto_install=False):
    settings = Settings(mode=Mode.FULL_STACK, extras={"auto_install": auto_install})
    return ComponentInstalls(settings, names, on_installed or AsyncMock(), MagicMock())


def _told(installs) -> list[str]:
    return [call.args[0] for call in installs.notify.call_args_list]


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


class TestInstallingOnAClick:
    """Ticket 104: with "Install without asking" on, a button installs what it needs."""

    def test_only_with_the_switch_on(self, machine):
        assert _installs("recording").installs_on_click("recording") is False
        assert _installs("recording", auto_install=True).installs_on_click("recording") is True

    def test_not_for_what_runs_on_a_server(self, machine):
        installs = _installs("recording", auto_install=True)

        assert installs.installs_on_click("transcription") is False

    def test_not_where_nothing_can_be_installed(self, machine, monkeypatch):
        monkeypatch.setattr(extras, "is_installable", lambda name: False)

        assert _installs("server", auto_install=True).installs_on_click("server") is False

    def test_not_without_the_system_library(self, machine, monkeypatch):
        """Installing the component would not make the button work."""
        monkeypatch.setattr(extras, "lacks_system_library", lambda name: name == "recording")
        installs = _installs("recording", "server", auto_install=True)

        assert installs.installs_on_click("recording") is False
        assert installs.installs_on_click("server") is True

    @pytest.mark.asyncio
    async def test_what_is_there_is_not_installed_again(self, machine):
        machine.errors["server"] = None
        installs = _installs("server")

        assert await installs.ensure("server") is True
        assert machine.order == []
        assert _told(installs) == []

    @pytest.mark.asyncio
    async def test_it_installs_and_says_so(self, machine):
        installs = _installs("server", auto_install=True)

        assert await installs.ensure("server") is True
        assert machine.order == ["server"]
        assert "Installing Server" in _told(installs)[0]
        assert "ready" in _told(installs)[1]

    @pytest.mark.asyncio
    async def test_a_failure_says_why(self, machine):
        machine.results["server"] = InstallResult(ok=False, output="one\nNo space left on device")
        installs = _installs("server", auto_install=True)

        assert await installs.ensure("server") is False
        assert "No space left on device" in _told(installs)[-1]
        assert "one" not in _told(installs)[-1].split()

    @pytest.mark.asyncio
    async def test_with_the_switch_off_it_only_refers_to_settings(self, machine):
        installs = _installs("server")

        assert await installs.ensure("server") is False
        assert machine.order == []
        assert "Settings" in _told(installs)[0]

    @pytest.mark.asyncio
    async def test_a_second_click_during_the_install_does_nothing(self, machine):
        """Or the action would run twice once the component is there."""
        machine.gates["server"] = threading.Event()
        installs = _installs("server", auto_install=True)
        first = asyncio.ensure_future(installs.ensure("server", key="start"))
        await _until(lambda: machine.order == ["server"])

        assert await installs.ensure("server", key="start") is False
        other = asyncio.ensure_future(installs.ensure("server", key="another button"))
        machine.gates["server"].set()

        assert await first is True
        assert await other is True
        assert machine.order == ["server"]

    @pytest.mark.asyncio
    async def test_a_click_that_goes_away_leaves_the_install_running(self, machine):
        machine.gates["server"] = threading.Event()
        installs = _installs("server", auto_install=True)
        click = asyncio.ensure_future(installs.ensure("server"))
        await _until(lambda: machine.order == ["server"])

        click.cancel()
        await asyncio.gather(click, return_exceptions=True)
        machine.gates["server"].set()
        await _until(lambda: installs.status("server").state is State.INSTALLED)


class TestRemoving:
    """Ticket 105."""

    @pytest.fixture
    def installed(self, machine):
        machine.errors["server"] = None
        machine.errors["recording"] = None
        return machine

    @pytest.mark.asyncio
    async def test_it_is_gone_after_a_restart(self, installed):
        installs = _installs("server")
        await installs.check()
        seen = []
        installs.listen(lambda: seen.append(installs.status("server").state))

        await installs.remove("server")

        assert seen == [State.WAITING, State.REMOVING, State.REMOVED]
        assert "Server" in _told(installs)[-1]
        await installs.check()
        assert installs.status("server").state is State.REMOVED

    @pytest.mark.asyncio
    async def test_it_can_be_brought_back(self, installed):
        installs = _installs("server")
        await installs.remove("server")

        await installs.start("server")

        assert installs.status("server").state is State.INSTALLED

    @pytest.mark.asyncio
    async def test_bringing_it_back_that_fails_says_why(self, installed):
        """It still works until the restart, so it does not look like a failed install."""
        installed.results["server"] = InstallResult(ok=False, output="one\nNo network")
        on_installed = AsyncMock()
        installs = _installs("server", on_installed=on_installed)
        await installs.remove("server")

        await installs.start("server")

        assert installs.status("server").state is State.REMOVED
        assert installs.status("server").error == "one\nNo network"
        assert "Could not install Server: No network" in _told(installs)[-1]
        on_installed.assert_not_awaited()
        await installs.check()
        assert installs.status("server").error == "one\nNo network"

    @pytest.mark.asyncio
    async def test_a_failure_says_why_and_it_stays_installed(self, installed):
        installed.remove_result = InstallResult(ok=False, output="No space left on device")
        installs = _installs("server")

        await installs.remove("server")
        await installs.check()

        assert installs.status("server").state is State.INSTALLED
        assert installs.status("server").error == "No space left on device"
        assert "No space left on device" in _told(installs)[-1]

    @pytest.mark.asyncio
    async def test_it_waits_for_an_install(self, installed):
        installed.errors["server"] = ImportError("no module")
        installed.gates["server"] = threading.Event()
        installs = _installs("server", "recording")
        first, second = installs.start("server"), installs.remove("recording")
        await _until(lambda: installed.order == ["server"])

        assert installs.status("recording").state is State.WAITING
        installed.gates["server"].set()
        await asyncio.gather(first, second)

        assert installed.order == ["server", "remove recording"]

    @pytest.mark.asyncio
    async def test_one_this_process_never_loaded_is_gone_at_once(self, installed):
        """Installed from a terminal while the app was running."""
        installed.errors["server"] = ImportError("no module")
        installs = _installs("server")

        await installs.remove("server")

        assert installs.status("server").state is State.MISSING
        assert installs.status("server").error == ""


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


class TestUpdating:
    """Ticket 107."""

    @pytest.fixture
    def outdated(self, machine):
        machine.errors["server"] = None
        machine.errors["recording"] = None
        machine.outdated = True
        return machine

    @pytest.mark.asyncio
    async def test_only_what_is_installed_can_be_updated(self, outdated):
        installs = _installs("server", "transcription")

        await installs.check()

        assert installs.status("server").state is State.OUTDATED
        assert installs.status("transcription").state is State.MISSING

    @pytest.mark.asyncio
    async def test_updating_one_updates_all(self, outdated, monkeypatch):
        def install(name):
            outdated.outdated, outdated.updated = False, ["recording", "server"]
            return outdated.install(name)

        monkeypatch.setattr(extras, "install", install)
        installs = _installs("server", "recording")
        await installs.check()

        await installs.start("server")

        assert installs.status("server").state is State.UPDATED
        assert installs.status("recording").state is State.UPDATED
        assert "Start Chronicler again" in _told(installs)[-1]

    @pytest.mark.asyncio
    async def test_a_failed_update_says_why(self, outdated):
        outdated.results["server"] = InstallResult(ok=False, output="No network")
        installs = _installs("server")

        await installs.start("server")

        assert installs.status("server").state is State.OUTDATED
        assert installs.status("server").error == "No network"

    @pytest.mark.asyncio
    async def test_removing_one_updates_the_others(self, outdated, monkeypatch):
        """What is left is installed from the new locks."""

        def remove(names):
            outdated.outdated, outdated.updated = False, ["recording"]
            return outdated.remove(names)

        monkeypatch.setattr(components, "remove", remove)
        installs = _installs("server", "recording")
        await installs.check()

        await installs.remove("server")

        assert installs.status("recording").state is State.UPDATED
