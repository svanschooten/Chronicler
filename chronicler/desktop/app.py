import asyncio
import logging
from collections.abc import Awaitable, Callable

import flet as ft

from chronicler.core import extras
from chronicler.core.config import Mode
from chronicler.core.models import Chronicle, ModelCheck, TaskStatus
from chronicler.core.services.services import Services
from chronicler.core.task_events import TaskCompletedEvent, TaskEventBus
from chronicler.core.worker_wiring import build_worker_manager
from chronicler.core.workers import WorkerManager
from chronicler.desktop.component_installs import ComponentInstalls, listed_components
from chronicler.desktop.components.sidebar import Sidebar
from chronicler.desktop.dialogs import Choice, ask_choice
from chronicler.desktop.runtime import DesktopRuntime
from chronicler.desktop.sharing import WorkspaceSharing
from chronicler.desktop.state import AppState, ViewType
from chronicler.desktop.theme import theme_colors
from chronicler.desktop.views.archive import ArchiveView
from chronicler.desktop.views.settings import SettingsView
from chronicler.desktop.views.tasks import TasksView
from chronicler.desktop.views.transcript import TranscriptView
from chronicler.i18n import t

logger = logging.getLogger(__name__)


async def _stop(task: asyncio.Task | None) -> None:
    """Cancels a background task and waits until it is really gone."""
    if task is None or task.done():
        return
    task.cancel()
    try:
        await task
    except (asyncio.CancelledError, Exception):
        logger.debug("Background task stopped", exc_info=True)


class DesktopApp:
    def __init__(
        self,
        runtime: DesktopRuntime,
        on_change_connection: Callable[[], Awaitable[None]] | None = None,
    ):
        self.state = AppState()
        self.on_change_connection = on_change_connection
        self.runtime = runtime
        self.db_manager = runtime.db_manager
        self.file_stager = runtime.file_stager

        self.page: ft.Page | None = None
        self.sidebar: Sidebar | None = None
        self.content_area: ft.Container | None = None
        self.divider: ft.VerticalDivider | None = None

        self.worker_manager: WorkerManager | None = None
        self._worker_task: asyncio.Task | None = None
        self._first_refresh: asyncio.Task | None = None
        self._sharing_again: asyncio.Task | None = None
        self._asking_to_close = False
        self.event_bus: TaskEventBus | None = None
        self._unsubscribe_task_events: Callable[[], None] | None = None

        self.available_models: list[str] = []
        self.capabilities: set[str] | None = None
        self.model_error: str | None = None
        self._view_services: Services | None = None
        self.current_view: ft.Control | None = None
        self.components = ComponentInstalls(
            runtime.settings,
            listed_components(runtime.settings),
            self._on_component_installed,
            self._notify,
        )
        # A thin client has no workspace of its own to share.
        self.sharing = (
            WorkspaceSharing(self.db_manager, runtime.settings)
            if self.db_manager is not None
            else None
        )
        if self.sharing is not None:
            self.sharing.listen(self._on_sharing_changed)
        logger.debug("DesktopApp constructed")

    async def main(self, page: ft.Page):
        logger.info("DesktopApp main started")
        self.page = page
        page.title = "Chronicler"
        self._apply_theme(self.runtime.settings.dark_mode)

        self._maybe_start_worker_manager()
        self._first_refresh = asyncio.create_task(self.refresh_models())

        if self.sharing is not None and self.sharing.wanted:
            self._sharing_again = asyncio.create_task(self._share_again())

        page.window.on_event = self._on_window_event
        page.on_disconnect = self.cleanup
        page.on_close = self.cleanup

        self.sidebar = Sidebar(
            self.on_sidebar_nav_change,
            dark_mode=self.runtime.settings.dark_mode,
            remote=self.db_manager is None,
        )
        self.content_area = ft.Container(expand=True, padding=30)
        self.divider = ft.VerticalDivider(width=1, thickness=1)
        self._apply_theme(self.runtime.settings.dark_mode)
        await self.show()

    async def show(self) -> None:
        """Puts the app on an empty page: at the start, or back after the setup screen."""
        assert self.page and self.sidebar and self.divider and self.content_area
        self.page.add(
            ft.SafeArea(
                expand=True,
                content=ft.Row(
                    [self.sidebar, self.divider, self.content_area],
                    expand=True,
                ),
            )
        )

        await self.update_view()

    def _apply_theme(self, dark_mode: bool) -> None:
        """
        Paints everything the app owns directly, as opposed to the views (which bake
        their colours in at construction and get rebuilt by update_view()).
        """
        colors = theme_colors(dark_mode)
        if self.page is not None:
            self.page.theme_mode = ft.ThemeMode.DARK if dark_mode else ft.ThemeMode.LIGHT
            self.page.bgcolor = colors.surface
        if self.content_area is not None:
            self.content_area.bgcolor = colors.surface
        if self.divider is not None:
            self.divider.color = colors.border

    def _maybe_start_worker_manager(self):
        """
        Full-stack mode only - thin client has no local tasks to run, the server it's
        pointed at runs its own WorkerManager (see server/main.py).
        """
        if self.db_manager is None:
            return

        self.event_bus = TaskEventBus()
        self._unsubscribe_task_events = self.event_bus.subscribe(self._on_task_completed)

        self.worker_manager = build_worker_manager(self.db_manager, event_bus=self.event_bus)

        self._worker_task = asyncio.create_task(self.worker_manager.run_forever())

    async def cleanup(self, e):
        """
        Every session this app opened has to be closed before the engines are disposed.
        One left behind is terminated by the garbage collector at interpreter shutdown,
        which is far too late for the greenlet machinery aiosqlite runs on - see
        docs/troubleshooting.md.
        """
        if self.sharing is not None:
            again, self._sharing_again = self._sharing_again, None
            await _stop(again)
            # First, so no request of another computer needs what is closed after it.
            await self.sharing.stop()
        if self.worker_manager is not None:
            self.worker_manager.stop()
        worker, self._worker_task = self._worker_task, None
        await _stop(worker)
        # A slow model listing would otherwise open a session after the databases closed.
        first_refresh, self._first_refresh = self._first_refresh, None
        await _stop(first_refresh)
        if self._unsubscribe_task_events is not None:
            self._unsubscribe_task_events()

        await self._close_view_services()
        await self.runtime.close()

    async def has_running_task(self) -> bool:
        """Whether closing this workspace interrupts a task. A server's tasks just go on."""
        if self.db_manager is None:
            return False
        services = self.runtime.new_services()
        try:
            tasks = await services.tasks.list_tasks()
        finally:
            await services.close()
        return any(task.status is TaskStatus.WORKING for task in tasks)

    async def _on_task_completed(self, event: TaskCompletedEvent) -> None:
        """
        Asks the view on screen to re-read its data if a just-finished task could
        plausibly have changed what it's showing - a chronicle's transcript, speaker
        count, duration, status or tags after import/clean/transcribe, or the task list
        itself.

        The view object stays. Building a new one, as `update_view()` does, would reset
        search text, detach an open form and drop the transcript out of edit mode along
        with whatever was being typed. See docs/desktop.md.
        """
        refresh = getattr(self.current_view, "refresh", None)
        if refresh is None:
            return
        if (
            self.state.current_view == ViewType.TRANSCRIPT
            and self.state.selected_chronicle is not None
            and event.chronicle_id is not None
            and event.chronicle_id != self.state.selected_chronicle.id
        ):
            return

        logger.debug(f"Refreshing current view after task {event.task_id} completed")
        await refresh()

    async def on_sidebar_nav_change(self, view_id: str):
        view = ViewType.from_nav_id(view_id)
        if view is not None:
            self.state.navigate_to(view)
        await self.update_view()

    async def open_chronicle(self, chronicle: Chronicle):
        self.state.navigate_to(ViewType.TRANSCRIPT, chronicle)
        await self.update_view()

    async def go_back(self):
        self.state.navigate_to(ViewType.ARCHIVE)
        await self.update_view()

    async def on_dark_mode_change(self, dark_mode: bool):
        self.runtime.settings.dark_mode = dark_mode
        self.runtime.settings.save()
        self._apply_theme(dark_mode)
        if self.sidebar is not None:
            self.sidebar.set_dark_mode(dark_mode)
        await self.update_view()

    async def refresh_models(self) -> ModelCheck:
        """
        Asks the service layer what it can do.

        Through a set of services of its own, closed again after: a session kept for the
        life of the process would hold an open read transaction that nothing ever closed.

        Both answers are the server's in thin-client mode - its extras and its model
        configuration decide what the buttons here should offer. `capabilities` stays None
        when the call fails, which every consumer reads as "assume it works" rather than
        greying out half the interface over an unrelated network hiccup.
        """
        services = self.runtime.new_services()
        try:
            try:
                check = await services.system.list_models()
                self.available_models = list(check.models)
                self.model_error = check.error
            except Exception as error:
                logger.warning("Could not list language models", exc_info=True)
                self.available_models = []
                self.model_error = str(error)

            try:
                self.capabilities = set((await services.system.get_server_info()).capabilities)
            except Exception:
                logger.warning("Could not read the service layer's capabilities", exc_info=True)
                self.capabilities = None
        finally:
            await services.close()

        return ModelCheck(models=list(self.available_models), error=self.model_error)

    async def on_llm_change(self) -> ModelCheck:
        """
        Re-asks the service layer after the language model configuration changed.

        The worker already sees the change - it reads the same cached Settings object the
        settings page edits. What did not was the interface: capabilities and the model
        list were read once at startup, so the summarize button stayed greyed out until
        the next launch. See docs/desktop.md.
        """
        return await self.refresh_models()

    async def _on_component_installed(self) -> None:
        """
        Lets the buttons that need the component work without a restart: what the service
        layer can do is read once, and the view on screen was built from it.
        """
        await self.refresh_models()
        refresh = getattr(self.current_view, "refresh", None)
        if refresh is not None:
            await refresh()

    def _on_sharing_changed(self) -> None:
        if self.sidebar is not None and self.sharing is not None:
            self.sidebar.set_shared(self.sharing.running)
        if self.page is not None and self.sharing is not None:
            self.page.window.prevent_close = self.sharing.running
            self.page.update()

    async def _share_again(self) -> None:
        """Shares the workspace as it was before the app closed. Says so if that fails."""
        assert self.sharing is not None
        try:
            if not await asyncio.to_thread(extras.is_available, "server"):
                raise RuntimeError(extras.missing_message("server"))
            if not self.sharing.wanted:
                # Turned off in Settings in the meantime.
                return
            await self.sharing.start()
        except Exception as error:
            logger.exception("Could not share the workspace again")
            if self.page is not None:
                # Started with Windows it is minimized, and nobody would see the message.
                self.page.window.minimized = False
                self.page.update()
            self._notify(t("settings.sharing.failed", error=error))

    async def _on_window_event(self, event: ft.WindowEvent) -> None:
        """While the workspace is shared, closing the window asks first."""
        page = self.page
        if event.type is not ft.WindowEventType.CLOSE or page is None or self._asking_to_close:
            return
        self._asking_to_close = True
        try:
            choice = "close"
            if self.sharing is not None and self.sharing.running:
                # Closed from the taskbar it can be minimized, with the question inside it.
                page.window.minimized = False
                page.update()
                await page.window.to_front()
                choice = await ask_choice(
                    page,
                    t("closing.title"),
                    t("closing.message"),
                    [
                        Choice(t("common.cancel"), "cancel"),
                        Choice(t("closing.close"), "close"),
                        Choice(t("closing.minimize"), "minimize", primary=True),
                    ],
                    dismissed="cancel",
                )
        finally:
            self._asking_to_close = False
        if choice == "minimize":
            page.window.minimized = True
            page.update()
        elif choice == "close":
            await self.cleanup(None)
            await page.window.destroy()

    def _notify(self, message: str) -> None:
        if self.page is not None:
            self.page.show_dialog(ft.SnackBar(ft.Text(message)))

    async def on_locale_change(self, _locale: str):
        if self.sidebar is not None:
            self.sidebar.relabel()
        await self.update_view()

    async def _close_view_services(self):
        services, self._view_services = self._view_services, None
        if services is not None:
            await services.close()

    def _new_services(self) -> Services:
        """
        A fresh set of services for the view about to be shown, on a session of its own
        that is closed when the view is left. A thin client's set holds no session, since
        the server scopes each call itself.
        """
        self._view_services = self.runtime.new_services()
        return self._view_services

    async def update_view(self):
        logger.debug(f"Navigating to view: {self.state.current_view}")
        await self._close_view_services()

        content = await self._build_view()
        if content is None:
            return

        self.current_view = content
        if self.content_area is not None:
            self.content_area.content = content
            self.content_area.update()
        if self.page is not None:
            self.page.update()

    async def _build_view(self) -> ft.Control | None:
        """
        The control for the current view, or None if it couldn't be built and already
        redirected (see the TRANSCRIPT branch).
        """
        dark_mode = self.runtime.settings.dark_mode

        if self.state.current_view == ViewType.ARCHIVE:
            return ArchiveView(
                self._new_services(),
                self.open_chronicle,
                self.file_stager.stage,
                dark_mode=dark_mode,
                can_link=self.runtime.settings.desktop_mode is not Mode.THIN_CLIENT,
            )

        if self.state.current_view == ViewType.TASKS:
            return TasksView(self._new_services(), dark_mode=dark_mode)

        if self.state.current_view == ViewType.SETTINGS:
            return SettingsView(
                self.runtime.settings,
                self.on_dark_mode_change,
                self.on_locale_change,
                self.on_llm_change,
                self.components,
                self.on_change_connection,
                self.sharing,
            )

        selected = self.state.selected_chronicle
        if selected is None:
            logger.warning("Transcript view requested with no chronicle selected")
            await self.go_back()
            return None

        services = self._new_services()
        chronicle = await services.chronicles.get_chronicle(selected.id)
        if chronicle is None:
            await self.go_back()
            return None

        self.state.selected_chronicle = chronicle
        return TranscriptView(
            chronicle,
            services,
            self.go_back,
            file_stager=self.runtime.file_stager,
            settings=self.runtime.settings,
            components=self.components,
            available_models=lambda: self.available_models,
            model_error=lambda: self.model_error,
            capabilities=(
                None if self.capabilities is None else (lambda: self.capabilities or set())
            ),
            on_reload=self.update_view,
            dark_mode=dark_mode,
        )
