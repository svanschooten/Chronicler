import logging
import os
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path

import flet as ft

from chronicler import __version__
from chronicler.core import extras
from chronicler.core.config import Mode, Settings, get_settings
from chronicler.core.handshake import HandshakeError, Refusal, perform_handshake
from chronicler.core.schema import NewerSchemaError
from chronicler.core.workspace_lock import (
    WorkspaceLockedError,
    WorkspaceLockUnavailableError,
    WorkspaceNotWritableError,
)
from chronicler.desktop import autostart
from chronicler.desktop.app import DesktopApp
from chronicler.desktop.dialogs import confirm
from chronicler.desktop.runtime import DesktopRuntime, build_runtime
from chronicler.desktop.theme import theme_colors
from chronicler.desktop.views.wizard import FletSetupWizard
from chronicler.i18n import t

logger = logging.getLogger(__name__)

EMBEDDED_CLIENT_DIR = Path("share") / "flet-client"
WINDOW_ICON = Path(__file__).resolve().parent / "assets" / "icon.ico"


def run_desktop(minimized: bool = False):
    logger.info("Chronicler Desktop starting...")
    use_bundled_flet_client()

    async def open_window(page: ft.Page) -> None:
        if minimized:
            page.window.minimized = True
            page.update()
        await start(page)

    ft.run(open_window)


def use_bundled_flet_client() -> None:
    """
    Points Flet at the client a packaged build ships, so a packaged launch never reaches
    for the copy in `~/.flet`. See docs/runtime-build.md.

    An explicit FLET_VIEW_PATH is left alone so a developer can still aim the app at a
    locally built client.
    """
    if os.environ.get("FLET_VIEW_PATH"):
        return

    client = packaged_flet_client()
    if client is None:
        return

    logger.info(f"Using the bundled Flet client at {client}")
    os.environ["FLET_VIEW_PATH"] = str(client)


def packaged_flet_client() -> Path | None:
    embedded = Path(sys.prefix) / EMBEDDED_CLIENT_DIR
    return embedded if embedded.is_dir() else None


async def start(page: ft.Page) -> None:
    """
    Everything the desktop app needs to come up, in the one Flet session: setup wizard if
    the configuration is not usable yet, then the databases or the server handshake, then
    the app itself.

    Startup used to run before Flet did, with the console wizard and three `asyncio.run()`
    calls in front of `ft.run()`. A packaged build has no console for that wizard to read
    from - and on Windows a windowless executable has no stdio at all - so setup has to
    happen on screen, which means inside the session.
    """
    page.title = "Chronicler"
    if sys.platform == "win32":
        # Otherwise the window and the taskbar show Flet's icon. Sent at once, ahead of a
        # server handshake that can take a while.
        page.window.icon = str(WINDOW_ICON)
        page.update()
    extras.refers_to_settings = True
    settings = get_settings()
    autostart.refresh()

    if not settings.validate_for_mode(settings.desktop_mode):
        logger.info("No usable configuration found; starting the setup wizard")
        await FletSetupWizard(page, settings, check_connection).run()

    await open_app(page, settings)


async def open_app(page: ft.Page, settings: Settings) -> None:
    """Opens what the settings name and shows the app, or why that failed and what to do."""
    if settings.desktop_mode is Mode.THIN_CLIENT:
        # A server that is off takes seconds to give up on.
        show_connecting(page, settings)
    runtime = build_runtime(settings)

    try:
        await open_services(runtime)
    except STARTUP_ERRORS as error:
        logger.error(str(error))
        await runtime.close()
        message, hint = explain(error, settings)

        def show_failure() -> None:
            show_startup_failure(
                page,
                settings.dark_mode,
                message,
                hint,
                on_retry=lambda: open_app(page, settings),
                on_change=lambda: change_connection(page, settings, show_failure),
            )

        show_failure()
        return

    async def back() -> None:
        page.clean()
        await app.show()

    app = DesktopApp(runtime, lambda: change_connection(page, settings, back, app))
    page.clean()
    await app.main(page)


STARTUP_ERRORS = (
    HandshakeError,
    WorkspaceLockedError,
    WorkspaceLockUnavailableError,
    WorkspaceNotWritableError,
    NewerSchemaError,
)


def explain(error: Exception, settings: Settings) -> tuple[str, str]:
    """What went wrong and what to do about it, in the user's language."""
    if isinstance(error, HandshakeError):
        message = str(error)
        if error.reason is Refusal.UNREACHABLE:
            message = t("startup.server_unreachable", url=settings.server_url)
        elif error.reason is Refusal.KEY:
            message = t("startup.server_key", url=settings.server_url)
        elif error.reason is Refusal.VERSION:
            message = t(
                "startup.server_version", server=error.server_version or "?", client=__version__
            )
        return message, t("startup.hint")
    if isinstance(error, WorkspaceLockedError):
        return (
            t("startup.workspace_locked", path=error.workspace_path),
            t("startup.workspace_locked_hint"),
        )
    if isinstance(error, WorkspaceLockUnavailableError):
        return (
            t("startup.workspace_lock_unavailable", path=error.workspace_path, reason=error.reason),
            t("startup.workspace_lock_unavailable_hint"),
        )
    if isinstance(error, WorkspaceNotWritableError):
        return (
            t("startup.workspace_not_writable", path=error.workspace_path, reason=error.reason),
            t("startup.workspace_not_writable_hint"),
        )
    if isinstance(error, NewerSchemaError):
        return (
            t("startup.workspace_newer_version", path=settings.workspace_path),
            t("startup.workspace_newer_version_hint"),
        )
    return str(error) or type(error).__name__, t("startup.hint")


async def check_connection(settings: Settings) -> str | None:
    """Opens what the settings name and closes it again. Returns why that failed, if it did."""
    runtime = build_runtime(settings)
    try:
        await open_services(runtime)
    except Exception as error:
        expected = isinstance(error, STARTUP_ERRORS)
        logger.warning(f"The new connection does not work: {error}", exc_info=not expected)
        message, hint = explain(error, settings)
        return message if isinstance(error, HandshakeError) else f"{message} {hint}"
    finally:
        await runtime.close()
    return None


async def change_connection(
    page: ft.Page,
    settings: Settings,
    on_unchanged: Callable[[], Awaitable[None] | None],
    app: DesktopApp | None = None,
) -> None:
    """
    Asks for the mode and its details in place of what is on screen, and opens the result.

    `app` stays open until the new connection has been tried and saved, so cancelling or a
    wrong address costs nothing. See docs/desktop.md.
    """
    keeps_workspace = False

    async def check(candidate: Settings) -> str | None:
        nonlocal keeps_workspace
        # Already open here, so trying it would find it locked.
        keeps_workspace = app is not None and _is_open(app, candidate)
        if keeps_workspace:
            return None
        refusal = await check_connection(candidate)
        if refusal is None and app is not None and await app.has_running_task():
            stop = await confirm(
                page,
                t("wizard.changing.task_title"),
                t("wizard.changing.task_running"),
                t("wizard.changing.switch"),
            )
            return None if stop else ""
        return refusal

    page.clean()
    finished = await FletSetupWizard(page, settings, check, changing=True).run()
    if not finished or keeps_workspace:
        shown = on_unchanged()
        if shown is not None:
            await shown
        return

    if app is not None:
        page.on_close = page.on_disconnect = None
        await app.cleanup(None)
    await open_app(page, settings)


def _is_open(app: DesktopApp, settings: Settings) -> bool:
    """Whether `app` already runs on the workspace these settings name."""
    return (
        app.db_manager is not None
        and settings.desktop_mode is Mode.FULL_STACK
        and settings.workspace_path is not None
        and app.db_manager.workspace_path.resolve() == settings.workspace_path.resolve()
    )


async def open_services(runtime: DesktopRuntime) -> None:
    """Opens the local databases, or proves the configured server is reachable."""
    if runtime.db_manager is not None:
        await runtime.db_manager.init_archive()
        return

    logger.info(f"Thin client starting against {runtime.settings.server_url}")
    services = runtime.new_services()
    try:
        await perform_handshake(services.system)
    finally:
        await services.close()


def show_connecting(page: ft.Page, settings: Settings) -> None:
    colors = theme_colors(settings.dark_mode)
    _show_message(
        page,
        settings.dark_mode,
        [
            ft.ProgressRing(width=32, height=32),
            ft.Text(t("startup.connecting", url=settings.server_url), color=colors.muted),
        ],
    )


def show_startup_failure(
    page: ft.Page,
    dark_mode: bool,
    message: str,
    hint: str | None = None,
    on_retry: Callable[[], Awaitable[None]] | None = None,
    on_change: Callable[[], Awaitable[None]] | None = None,
) -> None:
    """
    A handshake failure used to `sys.exit(1)`, which in a windowless build is a window that
    flashes and vanishes with nothing said. This leaves the reason on screen instead, with a
    way on that needs no configuration file.
    """
    colors = theme_colors(dark_mode)
    # Started with Windows it is minimized, and nobody would know. `page.add` below sends it.
    page.window.minimized = False
    clicked = False

    def once(action: Callable[[], Awaitable[None]]):
        async def handler(_event) -> None:
            nonlocal clicked
            if not clicked:
                clicked = True
                await action()

        return handler

    buttons: list[ft.Control] = []
    if on_change is not None:
        buttons.append(ft.OutlinedButton(t("startup.change"), on_click=once(on_change)))
    if on_retry is not None:
        buttons.append(ft.FilledButton(t("startup.retry"), on_click=once(on_retry)))
    _show_message(
        page,
        dark_mode,
        [
            ft.Icon(ft.Icons.ERROR_OUTLINE, color=colors.accent, size=48),
            ft.Text(t("startup.failed"), size=22, weight=ft.FontWeight.BOLD, color=colors.text),
            ft.Text(message, color=colors.muted, text_align=ft.TextAlign.CENTER),
            ft.Text(
                hint or t("startup.hint"),
                size=12,
                color=colors.muted,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Row(buttons, alignment=ft.MainAxisAlignment.CENTER, spacing=12),
        ],
    )


def _show_message(page: ft.Page, dark_mode: bool, controls: list[ft.Control]) -> None:
    """Fills the page with a few centred controls."""
    colors = theme_colors(dark_mode)
    page.clean()
    page.theme_mode = ft.ThemeMode.DARK if dark_mode else ft.ThemeMode.LIGHT
    page.bgcolor = colors.surface
    page.add(
        ft.Container(
            expand=True,
            bgcolor=colors.surface,
            padding=32,
            content=ft.Column(
                controls,
                spacing=12,
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                expand=True,
            ),
        )
    )
