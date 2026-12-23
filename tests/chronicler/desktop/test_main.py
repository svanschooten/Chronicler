"""Desktop startup: setup wizard, then services, then the app - all in one Flet session."""

import errno
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import flet as ft
import pytest

from chronicler.core import extras
from chronicler.core.config import Mode, Settings
from chronicler.core.handshake import HandshakeError, Refusal
from chronicler.core.models import TaskStatus
from chronicler.core.schema import NewerSchemaError
from chronicler.core.workspace_lock import (
    WorkspaceLockedError,
    WorkspaceLockUnavailableError,
    WorkspaceNotWritableError,
)
from chronicler.desktop import main as desktop_main
from chronicler.desktop.app import DesktopApp
from chronicler.desktop.runtime import build_runtime
from chronicler.i18n import t
from tests.chronicler.desktop.controls import find_controls, text_values
from tests.services import fake_services


@pytest.fixture
def page():
    return MagicMock()


def runtime_for(settings: Settings, db_manager=None) -> MagicMock:
    runtime = MagicMock()
    runtime.db_manager = db_manager
    runtime.settings = settings
    runtime.close = AsyncMock()
    services = fake_services()
    runtime.new_services = lambda: services
    return runtime


def stub_app(monkeypatch) -> MagicMock:
    app = MagicMock()
    app.return_value.main = AsyncMock()
    monkeypatch.setattr(desktop_main, "DesktopApp", app)
    return app


def stub_wizard(monkeypatch) -> MagicMock:
    wizard = MagicMock()
    wizard.return_value.run = AsyncMock()
    monkeypatch.setattr(desktop_main, "FletSetupWizard", wizard)
    return wizard


# -- the wizard gate ----------------------------------------------------------


@pytest.mark.asyncio
async def test_start_runs_the_wizard_when_the_configuration_is_unusable(
    page, isolated_config, monkeypatch
):
    """
    A packaged build has no console for the wizard in core.wizard to read from, so an
    unconfigured desktop launch has to collect its settings on screen.
    """
    settings = Settings()
    assert not settings.validate_for_mode(settings.desktop_mode), "fixture must start unconfigured"

    wizard = stub_wizard(monkeypatch)
    app = stub_app(monkeypatch)
    monkeypatch.setattr(desktop_main, "get_settings", lambda: settings)
    monkeypatch.setattr(
        desktop_main, "build_runtime", lambda s: runtime_for(s, db_manager=AsyncMock())
    )

    await desktop_main.start(page)

    wizard.assert_called_once_with(page, settings, desktop_main.check_connection)
    wizard.return_value.run.assert_awaited_once()
    app.return_value.main.assert_awaited_once_with(page)


@pytest.mark.asyncio
async def test_start_skips_the_wizard_when_the_configuration_is_usable(
    page, isolated_config, monkeypatch, tmp_path
):
    settings = Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK)
    wizard = stub_wizard(monkeypatch)
    stub_app(monkeypatch)
    monkeypatch.setattr(desktop_main, "get_settings", lambda: settings)
    monkeypatch.setattr(
        desktop_main, "build_runtime", lambda s: runtime_for(s, db_manager=AsyncMock())
    )

    await desktop_main.start(page)

    wizard.assert_not_called()
    # Ticket 104: from here on no message in this process asks for a terminal.
    assert extras.refers_to_settings is True


@pytest.mark.asyncio
async def test_the_wizard_is_cleared_before_the_app_takes_the_page(
    page, isolated_config, monkeypatch
):
    """Both draw into `page.controls`; without the clean they would stack."""
    settings = Settings()
    stub_wizard(monkeypatch)
    stub_app(monkeypatch)
    monkeypatch.setattr(desktop_main, "get_settings", lambda: settings)
    monkeypatch.setattr(
        desktop_main, "build_runtime", lambda s: runtime_for(s, db_manager=AsyncMock())
    )

    await desktop_main.start(page)

    page.clean.assert_called_once()


# -- services -----------------------------------------------------------------


@pytest.mark.asyncio
async def test_open_services_opens_the_local_databases():
    db_manager = AsyncMock()
    await desktop_main.open_services(runtime_for(Settings(), db_manager=db_manager))

    db_manager.init_archive.assert_awaited_once()


@pytest.mark.asyncio
async def test_open_services_handshakes_with_the_server_for_a_thin_client(monkeypatch):
    handshake = AsyncMock()
    monkeypatch.setattr(desktop_main, "perform_handshake", handshake)
    runtime = runtime_for(Settings(server_url="http://remote", api_key="k"))

    await desktop_main.open_services(runtime)

    handshake.assert_awaited_once()
    (system,) = handshake.await_args.args
    assert system is runtime.new_services().system


# -- failure ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_an_unreachable_server_is_reported_on_screen_rather_than_exiting(
    page, isolated_config, monkeypatch
):
    """
    This used to `sys.exit(1)`. In a windowless build that is a window that flashes up and
    vanishes with nothing said - the user has no way to learn the server was unreachable.
    """
    settings = Settings(server_url="http://remote", api_key="k", mode=Mode.THIN_CLIENT)
    app = stub_app(monkeypatch)
    monkeypatch.setattr(desktop_main, "get_settings", lambda: settings)
    monkeypatch.setattr(desktop_main, "build_runtime", lambda s: runtime_for(s))
    monkeypatch.setattr(
        desktop_main, "perform_handshake", AsyncMock(side_effect=HandshakeError("server is down"))
    )

    await desktop_main.start(page)

    app.return_value.main.assert_not_awaited()
    shown = text_values(page.add.call_args[0][0])
    assert "server is down" in shown


@pytest.mark.asyncio
async def test_a_workspace_open_elsewhere_is_reported_on_screen(
    page, isolated_config, monkeypatch, tmp_path
):
    """One workspace belongs to one process; a second launch says so instead of sharing it."""
    settings = Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK)
    app = stub_app(monkeypatch)
    db_manager = AsyncMock()
    db_manager.init_archive.side_effect = WorkspaceLockedError(tmp_path)
    monkeypatch.setattr(desktop_main, "get_settings", lambda: settings)
    monkeypatch.setattr(desktop_main, "build_runtime", lambda s: runtime_for(s, db_manager))

    await desktop_main.start(page)

    app.return_value.main.assert_not_awaited()
    shown = text_values(page.add.call_args[0][0])
    assert any(str(tmp_path) in text and "already open" in text for text in shown)
    assert any("Close the other one" in text for text in shown)


@pytest.mark.asyncio
async def test_a_workspace_that_cannot_be_locked_is_reported_on_screen(
    page, isolated_config, monkeypatch, tmp_path
):
    """Ticket 068: a filesystem without lock support is not "already open" anywhere."""
    settings = Settings(workspace_path=tmp_path, mode="desktop:full_stack")
    app = stub_app(monkeypatch)
    db_manager = AsyncMock()
    db_manager.init_archive.side_effect = WorkspaceLockUnavailableError(
        tmp_path, OSError(errno.ENOLCK, "No locks available")
    )
    monkeypatch.setattr(desktop_main, "get_settings", lambda: settings)
    monkeypatch.setattr(desktop_main, "build_runtime", lambda s: runtime_for(s, db_manager))

    await desktop_main.start(page)

    app.return_value.main.assert_not_awaited()
    shown = text_values(page.add.call_args[0][0])
    assert any(str(tmp_path) in text and "No locks available" in text for text in shown)
    assert any("local disk" in text for text in shown)
    assert not any("already open" in text for text in shown)


@pytest.mark.asyncio
async def test_start_shows_an_unwritable_workspace_on_the_startup_screen(
    page, monkeypatch, tmp_path
):
    settings = Settings(workspace_path=tmp_path, mode="desktop:full_stack")
    app = stub_app(monkeypatch)
    db_manager = AsyncMock()
    db_manager.init_archive.side_effect = WorkspaceNotWritableError(
        tmp_path, PermissionError(errno.EACCES, "Permission denied")
    )
    monkeypatch.setattr(desktop_main, "get_settings", lambda: settings)
    monkeypatch.setattr(desktop_main, "build_runtime", lambda s: runtime_for(s, db_manager))

    await desktop_main.start(page)

    app.return_value.main.assert_not_awaited()
    shown = text_values(page.add.call_args[0][0])
    assert any(str(tmp_path) in text and "Permission denied" in text for text in shown)
    assert any("permissions" in text for text in shown)


@pytest.mark.asyncio
async def test_start_shows_a_workspace_from_a_newer_chronicler_on_the_startup_screen(
    page, monkeypatch, tmp_path
):
    settings = Settings(workspace_path=tmp_path, mode="desktop:full_stack")
    app = stub_app(monkeypatch)
    db_manager = AsyncMock()
    db_manager.init_archive.side_effect = NewerSchemaError("archive")
    monkeypatch.setattr(desktop_main, "get_settings", lambda: settings)
    monkeypatch.setattr(desktop_main, "build_runtime", lambda s: runtime_for(s, db_manager))

    await desktop_main.start(page)

    app.return_value.main.assert_not_awaited()
    shown = text_values(page.add.call_args[0][0])
    assert any(str(tmp_path) in text and "newer version" in text for text in shown)
    assert any("Update Chronicler" in text for text in shown)


def test_a_startup_failure_restores_a_minimized_window(page):
    page.window.minimized = True
    desktop_main.show_startup_failure(page, dark_mode=True, message="connection refused")

    assert page.window.minimized is False


def test_show_startup_failure_names_the_reason(page):
    desktop_main.show_startup_failure(page, dark_mode=True, message="connection refused")

    assert "connection refused" in text_values(page.add.call_args[0][0])


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        (Refusal.UNREACHABLE, "No Chronicler server answers at http://remote"),
        (Refusal.KEY, "does not accept this API key"),
        (Refusal.VERSION, "the server runs 9.9.9"),
    ],
)
def test_a_refused_connection_is_explained(reason, expected):
    error = HandshakeError("technical", reason, "9.9.9")

    message, _hint = desktop_main.explain(error, Settings(server_url="http://remote"))

    assert expected in message


def buttons(page) -> dict:
    shown = page.add.call_args[0][0]
    found = find_controls(shown, lambda c: isinstance(c, (ft.FilledButton, ft.OutlinedButton)))
    return {button.content: button.on_click for button in found}


@pytest.mark.asyncio
async def test_a_server_that_was_off_can_be_tried_again(page, isolated_config, monkeypatch):
    settings = Settings(server_url="http://remote", server_api_key="k", mode=Mode.THIN_CLIENT)
    app = stub_app(monkeypatch)
    monkeypatch.setattr(desktop_main, "build_runtime", lambda s: runtime_for(s))
    handshake = AsyncMock(side_effect=[HandshakeError("off"), None])
    monkeypatch.setattr(desktop_main, "perform_handshake", handshake)

    await desktop_main.open_app(page, settings)
    retry = buttons(page)[t("startup.retry")]
    await retry(None)
    await retry(None)

    assert handshake.await_count == 2, "a second click must not start a second app"
    app.return_value.main.assert_awaited_once_with(page)


@pytest.mark.asyncio
async def test_cancelling_from_the_failure_screen_shows_it_again(
    page, isolated_config, monkeypatch
):
    settings = Settings(server_url="http://remote", server_api_key="k", mode=Mode.THIN_CLIENT)
    wizard = stub_wizard(monkeypatch)
    wizard.return_value.run.return_value = False
    monkeypatch.setattr(desktop_main, "build_runtime", lambda s: runtime_for(s))
    monkeypatch.setattr(
        desktop_main, "perform_handshake", AsyncMock(side_effect=HandshakeError("off"))
    )

    await desktop_main.open_app(page, settings)
    await buttons(page)[t("startup.change")](None)

    assert t("startup.change") in buttons(page)


# -- changing the connection --------------------------------------------------


@pytest.mark.asyncio
async def test_a_connection_is_tried_and_closed_again(tmp_path):
    """The real thing: what is tried must not stay locked for the app that opens it next."""
    settings = Settings(workspace_path=tmp_path / "ws", mode=Mode.FULL_STACK)

    assert await desktop_main.check_connection(settings) is None
    assert await desktop_main.check_connection(settings) is None

    held = build_runtime(settings)
    await held.db_manager.init_archive()
    try:
        assert "already open" in (await desktop_main.check_connection(settings) or "")
    finally:
        await held.close()


@pytest.mark.asyncio
async def test_a_folder_that_cannot_be_made_is_explained(tmp_path):
    (tmp_path / "file").write_text("")
    settings = Settings(workspace_path=tmp_path / "file" / "ws", mode=Mode.FULL_STACK)

    refusal = await desktop_main.check_connection(settings)

    assert "cannot write to the workspace" in (refusal or "")


@pytest.fixture
def running(page, tmp_path, isolated_config, monkeypatch):
    """An app on a workspace, and a wizard that answers with whatever the test sets."""
    settings = Settings(workspace_path=tmp_path / "ws", mode=Mode.FULL_STACK)
    app = DesktopApp(build_runtime(settings))
    app.cleanup = AsyncMock()
    app.has_running_task = AsyncMock(return_value=False)
    state = MagicMock(app=app, settings=settings, page=page, unchanged=MagicMock(return_value=None))
    state.answers = []
    state.wanted = Settings(server_url="http://x", server_api_key="k", mode=Mode.THIN_CLIENT)

    class Wizard:
        def __init__(self, _page, _settings, check, changing):
            assert changing
            self.check = check

        async def run(self):
            state.answers.append(await self.check(state.wanted))
            return state.answers[-1] is None

    monkeypatch.setattr(desktop_main, "FletSetupWizard", Wizard)
    state.check = AsyncMock(return_value=None)
    state.open = AsyncMock()
    state.confirm = AsyncMock(return_value=True)
    monkeypatch.setattr(desktop_main, "check_connection", state.check)
    monkeypatch.setattr(desktop_main, "open_app", state.open)
    monkeypatch.setattr(desktop_main, "confirm", state.confirm)
    state.change = lambda: desktop_main.change_connection(page, settings, state.unchanged, app)
    return state


@pytest.mark.asyncio
async def test_a_working_connection_replaces_the_app(running):
    await running.change()

    running.app.cleanup.assert_awaited_once()
    running.open.assert_awaited_once_with(running.page, running.settings)
    running.unchanged.assert_not_called()
    running.confirm.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_connection_that_fails_leaves_the_app_open(running):
    running.check.return_value = "nobody answers"

    await running.change()

    assert running.answers == ["nobody answers"]
    running.app.cleanup.assert_not_awaited()
    running.unchanged.assert_called_once()


@pytest.mark.asyncio
async def test_the_workspace_that_is_already_open_is_not_tried(running, tmp_path):
    """It would find its own lock and say that another window has it open."""
    running.wanted = Settings(workspace_path=tmp_path / "ws", mode=Mode.FULL_STACK)

    await running.change()

    running.check.assert_not_awaited()
    running.app.cleanup.assert_not_awaited()
    running.unchanged.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(("stop", "answer"), [(True, None), (False, "")])
async def test_a_running_task_is_asked_about(running, stop, answer):
    running.app.has_running_task.return_value = True
    running.confirm.return_value = stop

    await running.change()

    running.confirm.assert_awaited_once()
    assert running.answers == [answer]
    assert running.app.cleanup.await_count == stop


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("statuses", "expected"),
    [([], False), ([TaskStatus.PENDING], False), ([TaskStatus.PENDING, TaskStatus.WORKING], True)],
)
async def test_only_a_task_that_runs_counts(tmp_path, statuses, expected):
    app = DesktopApp(build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK)))
    tasks = AsyncMock()
    tasks.list_tasks.return_value = [MagicMock(status=status) for status in statuses]
    app.runtime.new_services = lambda: fake_services(tasks=tasks)

    assert await app.has_running_task() is expected


# -- the bundled Flet client --------------------------------------------------


def test_running_from_source_leaves_the_client_to_flet(monkeypatch):
    monkeypatch.delenv("FLET_VIEW_PATH", raising=False)

    desktop_main.use_bundled_flet_client()

    assert "FLET_VIEW_PATH" not in desktop_main.os.environ


def runtime_with_client(tmp_path, monkeypatch) -> str:
    """The embedded runtime, whose client sits under its prefix."""
    client = tmp_path / desktop_main.EMBEDDED_CLIENT_DIR
    client.mkdir(parents=True)
    monkeypatch.setattr(desktop_main.sys, "prefix", str(tmp_path))
    monkeypatch.delenv("FLET_VIEW_PATH", raising=False)
    return str(client)


def test_the_embedded_runtime_uses_the_client_it_ships(tmp_path, monkeypatch):
    """Otherwise Flet downloads its own copy on first run, with no console to say so."""
    client = runtime_with_client(tmp_path, monkeypatch)

    desktop_main.use_bundled_flet_client()

    assert desktop_main.os.environ["FLET_VIEW_PATH"] == client


def test_the_embedded_runtime_leaves_a_client_chosen_by_hand_alone(tmp_path, monkeypatch):
    runtime_with_client(tmp_path, monkeypatch)
    monkeypatch.setenv("FLET_VIEW_PATH", "/somewhere/else")

    desktop_main.use_bundled_flet_client()

    assert desktop_main.os.environ["FLET_VIEW_PATH"] == "/somewhere/else"


# -- the window icon ----------------------------------------------------------


async def started_on(platform: str, page, monkeypatch, tmp_path) -> None:
    settings = Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK)
    stub_app(monkeypatch)
    monkeypatch.setattr(desktop_main.sys, "platform", platform)
    monkeypatch.setattr(desktop_main, "get_settings", lambda: settings)
    monkeypatch.setattr(
        desktop_main, "build_runtime", lambda s: runtime_for(s, db_manager=AsyncMock())
    )
    await desktop_main.start(page)


@pytest.mark.asyncio
async def test_the_window_gets_the_shipped_icon_on_windows(page, monkeypatch, tmp_path):
    """Ticket 108: without it the window and the taskbar show Flet's."""
    await started_on("win32", page, monkeypatch, tmp_path)

    icon = Path(page.window.icon)
    assert icon.is_absolute() and icon.is_file()
    assert icon.name == "icon.ico"
    # Nothing else in this startup updates the page: the wizard is skipped and the app stubbed.
    page.update.assert_called_once_with()


@pytest.mark.asyncio
async def test_other_platforms_are_given_no_window_icon(page, monkeypatch, tmp_path):
    page.window.icon = None

    await started_on("linux", page, monkeypatch, tmp_path)

    assert page.window.icon is None
    page.update.assert_not_called()
