import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio

from chronicler.core.config import Mode, Settings
from chronicler.core.models import ModelCheck
from chronicler.desktop.app import DesktopApp
from chronicler.desktop.runtime import build_runtime
from chronicler.desktop.state import ViewType
from tests.services import fake_services


def _track_services(runtime):
    """Records every set of services the runtime makes, with `close` watched."""
    made = []
    original = runtime.new_services

    def new_services():
        services = original()
        services.close = AsyncMock(wraps=services.close)
        made.append(services)
        return services

    runtime.new_services = new_services
    return made


def _with_system(runtime, system):
    """Makes every set of services answer system calls with `system`."""
    runtime.new_services = lambda: fake_services(system=system)


@pytest_asyncio.fixture
async def desktop_app(tmp_path):
    settings = Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK)
    runtime = build_runtime(settings)
    await runtime.db_manager.init_archive()

    app = DesktopApp(runtime)
    app.page = MagicMock()
    app.content_area = MagicMock()
    app.sidebar = MagicMock()

    yield app

    await app.cleanup(None)


@pytest.mark.asyncio
async def test_update_view_closes_previous_services_before_opening_next(desktop_app):
    made = _track_services(desktop_app.runtime)

    desktop_app.state.navigate_to(ViewType.ARCHIVE)
    await desktop_app.update_view()
    (first,) = made
    first.close.assert_not_awaited()

    desktop_app.state.navigate_to(ViewType.TASKS)
    await desktop_app.update_view()

    first.close.assert_awaited_once()
    assert desktop_app._view_services is made[1]
    assert made[1].close.await_count == 0


@pytest.mark.asyncio
async def test_settings_view_has_no_session(desktop_app):
    """
    SettingsView doesn't touch the database at all, so navigating to it shouldn't open a
    session just to immediately hold it open unused.
    """
    desktop_app.state.navigate_to(ViewType.SETTINGS)
    await desktop_app.update_view()

    assert desktop_app._view_services is None


@pytest.mark.asyncio
async def test_cleanup_closes_the_view_session_and_stops_the_worker(desktop_app):
    desktop_app.worker_manager = MagicMock()

    desktop_app.state.navigate_to(ViewType.ARCHIVE)
    await desktop_app.update_view()

    services = desktop_app._view_services
    services.close = AsyncMock(wraps=services.close)

    await desktop_app.cleanup(None)

    services.close.assert_awaited_once()
    desktop_app.worker_manager.stop.assert_called_once()


def test_thin_client_does_not_start_a_worker_manager():
    """
    Thin client has no local tasks to run - the server it's pointed at runs its own
    WorkerManager (Sprint 3 item 4).
    """
    settings = Settings(server_url="http://upstream", api_key="key", mode=Mode.THIN_CLIENT)
    runtime = build_runtime(settings)
    assert runtime.db_manager is None

    app = DesktopApp(runtime)
    app._maybe_start_worker_manager()

    assert app.worker_manager is None


@pytest.mark.asyncio
async def test_full_stack_starts_a_worker_manager(desktop_app, monkeypatch):
    def fake_create_task(coro):
        coro.close()
        return MagicMock()

    monkeypatch.setattr(asyncio, "create_task", fake_create_task)

    desktop_app._maybe_start_worker_manager()

    assert desktop_app.worker_manager is not None


@pytest.mark.asyncio
async def test_on_dark_mode_change_updates_page_and_persists(desktop_app, monkeypatch):
    save_mock = MagicMock()
    monkeypatch.setattr(type(desktop_app.runtime.settings), "save", save_mock)

    await desktop_app.on_dark_mode_change(False)

    assert desktop_app.runtime.settings.dark_mode is False
    save_mock.assert_called_once()
    from flet import ThemeMode

    assert desktop_app.page.theme_mode == ThemeMode.LIGHT
    desktop_app.page.update.assert_called()


@pytest.mark.asyncio
async def test_on_dark_mode_change_repaints_everything_the_app_owns(desktop_app, monkeypatch):
    """
    The sidebar and content area paint themselves, but `page.bgcolor` is what shows behind
    and around them (SafeArea insets, and any gap while a view is rebuilding) - it was never
    set at all, so that area used Flet's default instead of the theme surface.
    """
    from chronicler.desktop.theme import theme_colors

    monkeypatch.setattr(type(desktop_app.runtime.settings), "save", MagicMock())
    desktop_app.divider = MagicMock()

    await desktop_app.on_dark_mode_change(False)

    light = theme_colors(False)
    assert desktop_app.page.bgcolor == light.surface
    assert desktop_app.content_area.bgcolor == light.surface
    assert desktop_app.divider.color == light.border

    await desktop_app.on_dark_mode_change(True)

    dark = theme_colors(True)
    assert desktop_app.page.bgcolor == dark.surface
    assert desktop_app.divider.color == dark.border


def test_apply_theme_tolerates_controls_that_do_not_exist_yet():
    """
    main() calls it before content_area and the divider are built, so it has to cope with a
    partially constructed app.
    """
    from chronicler.core.config import Settings
    from chronicler.desktop.theme import theme_colors

    app = DesktopApp(
        build_runtime(Settings(server_url="http://x", api_key="k", mode=Mode.THIN_CLIENT))
    )
    app.page = MagicMock()

    app._apply_theme(False)

    assert app.page.bgcolor == theme_colors(False).surface


@pytest.mark.asyncio
async def test_on_dark_mode_change_rebuilds_current_view_with_new_colors(desktop_app, monkeypatch):
    """
    Regression test: toggling dark mode used to only flip page.theme_mode - the content_area
    background and every view's hardcoded colors stayed exactly as dark as before, since
    views bake their colors in at construction time and nothing rebuilt them.
    """
    monkeypatch.setattr(type(desktop_app.runtime.settings), "save", MagicMock())

    await desktop_app.on_dark_mode_change(False)

    from chronicler.desktop.theme import theme_colors

    assert desktop_app.content_area.bgcolor == theme_colors(False).surface
    assert desktop_app.content_area.content.colors == theme_colors(False)


async def _create_chronicle(desktop_app, title: str):
    """A throwaway set of services just to create a test fixture, closed straight after."""
    services = desktop_app.runtime.new_services()
    try:
        return await services.chronicles.create_chronicle(title)
    finally:
        await services.close()


@pytest.mark.asyncio
async def test_maybe_start_worker_manager_wires_event_bus(desktop_app, monkeypatch):
    monkeypatch.setattr(asyncio, "create_task", lambda coro: (coro.close(), MagicMock())[1])

    desktop_app._maybe_start_worker_manager()

    from chronicler.core.task_events import TaskEventBus

    assert isinstance(desktop_app.event_bus, TaskEventBus)
    assert desktop_app.worker_manager.event_bus is desktop_app.event_bus


def _completed(chronicle_id=None, task_type=None):
    from uuid import uuid4

    from chronicler.core.models import TaskStatus, TaskType
    from chronicler.core.task_events import TaskCompletedEvent

    return TaskCompletedEvent(
        task_id=uuid4(),
        task_type=task_type or TaskType.TRANSCRIBE,
        status=TaskStatus.DONE,
        chronicle_id=chronicle_id,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("view_type", [ViewType.ARCHIVE, ViewType.TASKS])
async def test_on_task_completed_refreshes_the_list_view_in_place(desktop_app, view_type):
    """Ticket 027: a new view would reset the search text and detach an open form."""
    desktop_app.state.navigate_to(view_type)
    await desktop_app.update_view()
    view = desktop_app.content_area.content
    view.refresh = AsyncMock()

    await desktop_app._on_task_completed(_completed())

    assert desktop_app.content_area.content is view
    view.refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_on_task_completed_keeps_the_view_services(desktop_app):
    desktop_app.state.navigate_to(ViewType.ARCHIVE)
    await desktop_app.update_view()
    services = desktop_app._view_services
    desktop_app.content_area.content.refresh = AsyncMock()

    await desktop_app._on_task_completed(_completed())

    assert desktop_app._view_services is services


@pytest.mark.asyncio
async def test_on_task_completed_refreshes_transcript_view_for_matching_chronicle(desktop_app):
    chronicle = await _create_chronicle(desktop_app, "Recording")

    desktop_app.state.navigate_to(ViewType.TRANSCRIPT, chronicle)
    await desktop_app.update_view()
    view = desktop_app.content_area.content
    view.refresh = AsyncMock()

    await desktop_app._on_task_completed(_completed(chronicle.id))

    assert desktop_app.content_area.content is view
    view.refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_a_finished_task_shows_in_the_open_transcript_view(desktop_app):
    """The view on screen picks up what the task changed, without being replaced."""
    chronicle = await _create_chronicle(desktop_app, "Recording")
    desktop_app.state.navigate_to(ViewType.TRANSCRIPT, chronicle)
    await desktop_app.update_view()
    view = desktop_app.content_area.content
    view.editing = True
    view.sources.load = AsyncMock()
    view.summaries.load = AsyncMock()

    services = desktop_app.runtime.new_services()
    stored = await services.chronicles.get_chronicle(chronicle.id)
    stored.duration = "1h 0m"
    await services.chronicles.repository.update(stored)
    await services.close()

    await desktop_app._on_task_completed(_completed(chronicle.id))

    assert desktop_app.content_area.content is view
    assert view.editing is True
    assert "1h 0m" in view.subtitle_text.value
    assert desktop_app.state.selected_chronicle.duration == "1h 0m"


@pytest.mark.asyncio
async def test_on_task_completed_skips_refresh_for_a_different_chronicle(desktop_app):
    from uuid import uuid4

    chronicle = await _create_chronicle(desktop_app, "Recording")

    desktop_app.state.navigate_to(ViewType.TRANSCRIPT, chronicle)
    await desktop_app.update_view()
    view = desktop_app.content_area.content
    view.refresh = AsyncMock()

    await desktop_app._on_task_completed(_completed(uuid4()))

    assert desktop_app.content_area.content is view
    view.refresh.assert_not_awaited()


@pytest.mark.asyncio
async def test_on_task_completed_skips_settings_view(desktop_app):
    from chronicler.core.models import TaskType

    desktop_app.state.navigate_to(ViewType.SETTINGS)
    await desktop_app.update_view()
    view_before = desktop_app.content_area.content

    await desktop_app._on_task_completed(_completed(task_type=TaskType.IMPORT))

    assert desktop_app.content_area.content is view_before


@pytest.mark.asyncio
async def test_on_task_completed_before_any_view_is_shown_does_nothing(desktop_app):
    await desktop_app._on_task_completed(_completed())

    assert desktop_app.current_view is None


@pytest.mark.asyncio
async def test_update_view_transcript_refetches_chronicle(desktop_app):
    """
    Regression target: TranscriptView bakes speakers_count/duration/status/tags into its UI
    at construction time from whatever Chronicle object it's given - reusing
    state.selected_chronicle as-is (a snapshot from whenever the user navigated here) would
    keep showing stale values after a background task (e.g. transcription) changes the
    chronicle.
    """
    chronicle = await _create_chronicle(desktop_app, "Recording")

    desktop_app.state.navigate_to(ViewType.TRANSCRIPT, chronicle)
    await desktop_app.update_view()
    assert desktop_app.content_area.content.chronicle.duration is None

    chronicle_service = desktop_app._view_services.chronicles
    chronicle.duration = "1h 0m"
    await chronicle_service.repository.update(chronicle)

    await desktop_app.update_view()

    assert desktop_app.content_area.content.chronicle.duration == "1h 0m"
    assert desktop_app.state.selected_chronicle.duration == "1h 0m"


@pytest.mark.asyncio
async def test_update_view_transcript_goes_back_if_chronicle_was_deleted(desktop_app):
    chronicle = await _create_chronicle(desktop_app, "Doomed")
    desktop_app.state.navigate_to(ViewType.TRANSCRIPT, chronicle)

    services = desktop_app.runtime.new_services()
    await services.chronicles.delete_chronicle(chronicle.id)
    await services.close()

    await desktop_app.update_view()

    assert desktop_app.state.current_view == ViewType.ARCHIVE


@pytest.mark.asyncio
async def test_thin_client_makes_services_that_round_trip_to_a_live_server(tmp_path):
    """
    A thin client's services must be proxies that actually round-trip to a live server, not
    just objects of the right type.
    """
    from httpx import ASGITransport, AsyncClient

    from chronicler.core.database_manager import DatabaseManager
    from chronicler.core.models import Chronicle
    from chronicler.core.rpc import RpcServer
    from chronicler.core.services import ChronicleService
    from chronicler.core.services.services import local_services, remote_services
    from chronicler.core.sqlite import SQLiteChronicleRepository

    upstream_db_manager = DatabaseManager(tmp_path)
    await upstream_db_manager.init_archive()

    archive_session = upstream_db_manager.get_archive_session()
    async with archive_session:
        await SQLiteChronicleRepository(archive_session).create(Chronicle(title="Remote One"))

    upstream_app = RpcServer(
        lambda: local_services(upstream_db_manager, Settings()),
        upstream_db_manager,
        services=[ChronicleService],
        api_key="key",
    ).build()

    try:
        transport = ASGITransport(app=upstream_app)
        async with AsyncClient(transport=transport, base_url="http://upstream") as client:
            services = remote_services("http://upstream", "key", client)
            chronicles = await services.chronicles.list_chronicles()

        assert len(chronicles) == 1
        assert chronicles[0].title == "Remote One"
    finally:
        await upstream_db_manager.close_all()


@pytest.mark.asyncio
async def test_refresh_models_caches_the_provider_listing(tmp_path):
    """
    Model discovery is a network round trip, so it runs once at startup rather than every
    time a summary dialog opens.
    """
    from unittest.mock import AsyncMock

    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    app = DesktopApp(runtime)

    system = AsyncMock()
    system.list_models.return_value = ModelCheck(models=["qwen3", "llama3"])
    _with_system(runtime, system)

    await app.refresh_models()

    assert app.available_models == ["qwen3", "llama3"]


@pytest.mark.asyncio
async def test_on_llm_change_asks_again(tmp_path):
    """
    The configuration just changed, so the listing is asked for again.
    """
    from unittest.mock import AsyncMock

    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    app = DesktopApp(runtime)

    system = AsyncMock()
    system.list_models.return_value = ModelCheck(models=["qwen3"])
    _with_system(runtime, system)

    check = await app.on_llm_change()

    system.list_models.assert_awaited_once_with()
    assert check.models == ["qwen3"]
    assert check.error is None


@pytest.mark.asyncio
async def test_on_llm_change_re_reads_the_capabilities(tmp_path):
    """
    This is what stops summaries needing a restart: the worker already sees the new
    settings, the greyed-out button did not.
    """
    from unittest.mock import AsyncMock

    from chronicler.core.models import ServerInfo

    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    app = DesktopApp(runtime)
    app.capabilities = {"import"}

    system = AsyncMock()
    system.list_models.return_value = ModelCheck()
    system.get_server_info.return_value = ServerInfo(
        version="1.0.0", capabilities=["import", "summarize"]
    )
    _with_system(runtime, system)

    await app.on_llm_change()

    assert "summarize" in (app.capabilities or set())


@pytest.mark.asyncio
async def test_refresh_models_reports_an_unreachable_provider_to_the_caller(tmp_path):
    from unittest.mock import AsyncMock

    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    app = DesktopApp(runtime)

    system = AsyncMock()
    system.list_models.side_effect = RuntimeError("connection refused")
    _with_system(runtime, system)

    check = await app.refresh_models()

    assert "connection refused" in (check.error or "")


@pytest.mark.asyncio
async def test_refresh_models_survives_an_unreachable_provider(tmp_path):
    from unittest.mock import AsyncMock

    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    app = DesktopApp(runtime)

    system = AsyncMock()
    system.list_models.side_effect = RuntimeError("connection refused")
    _with_system(runtime, system)

    await app.refresh_models()

    assert app.available_models == []


@pytest.mark.asyncio
async def test_refresh_models_also_learns_what_the_server_can_do(tmp_path):
    """
    Capabilities come from the server, not the client: in thin-client mode the extras and
    the model configuration that matter are the server's.
    """
    from unittest.mock import AsyncMock

    from chronicler.core.models import ServerInfo

    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    app = DesktopApp(runtime)

    system = AsyncMock()
    system.list_models.return_value = ModelCheck()
    system.get_server_info.return_value = ServerInfo(
        version="9.9.9", capabilities=["import", "summarize"]
    )
    _with_system(runtime, system)

    await app.refresh_models()

    assert app.capabilities == {"import", "summarize"}


@pytest.mark.asyncio
async def test_unreachable_capabilities_leave_every_action_offered(tmp_path):
    """A failed handshake must not silently disable half the interface."""
    from unittest.mock import AsyncMock

    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    app = DesktopApp(runtime)

    system = AsyncMock()
    system.list_models.return_value = ModelCheck()
    system.get_server_info.side_effect = RuntimeError("connection refused")
    _with_system(runtime, system)

    await app.refresh_models()

    assert app.capabilities is None


@pytest.mark.asyncio
async def test_startup_discovery_does_not_leave_a_session_open(tmp_path):
    """
    Regression test: model discovery once cached the session its repository needed for the
    life of the process - with an open read transaction, and nothing to close it. At exit
    the garbage collector terminated the connection mid-finalisation:

        RuntimeError: greenlet is being finalized

    Every set of services is closed by whoever made it, and this one has to be as well.
    """
    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    await runtime.db_manager.init_archive()
    made = _track_services(runtime)
    app = DesktopApp(runtime)
    try:
        await app.refresh_models()

        assert made
        for services in made:
            services.close.assert_awaited_once()
    finally:
        await runtime.db_manager.close_all()


@pytest.mark.asyncio
async def test_startup_discovery_still_reports_what_it_found(tmp_path):
    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    await runtime.db_manager.init_archive()
    app = DesktopApp(runtime)
    try:
        await app.refresh_models()

        assert app.capabilities is not None
        assert "import" in app.capabilities
    finally:
        await runtime.db_manager.close_all()


@pytest.mark.asyncio
async def test_cleanup_leaves_no_session_active_anywhere(tmp_path):
    """What the shutdown error actually measures: an unreturned pooled connection."""
    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    await runtime.db_manager.init_archive()
    made = _track_services(runtime)
    app = DesktopApp(runtime)
    app._maybe_start_worker_manager()
    await app.refresh_models()
    await app.update_view()

    await app.cleanup(None)

    assert made
    for services in made:
        services.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_cleanup_stops_the_worker_task_rather_than_only_flagging_it(tmp_path):
    """`stop()` sets a flag; the task itself has to be let go of, or it outlives cleanup."""
    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    await runtime.db_manager.init_archive()
    app = DesktopApp(runtime)
    app._maybe_start_worker_manager()

    await app.cleanup(None)

    assert app._worker_task is None or app._worker_task.done()


@pytest.mark.asyncio
async def test_cleanup_closes_the_shared_http_client(desktop_app):
    import httpx

    client = httpx.AsyncClient()
    desktop_app.runtime.http_client = client

    await desktop_app.cleanup(None)

    assert client.is_closed


@pytest.mark.asyncio
async def test_the_archive_offers_link_only_where_the_picked_path_is_the_servers(
    desktop_app, monkeypatch
):
    """A thin client's picker returns a path on its own machine, which the server cannot see."""
    desktop_app.state.navigate_to(ViewType.ARCHIVE)
    assert (await desktop_app._build_view()).can_link is True

    monkeypatch.setattr(Settings, "desktop_mode", property(lambda self: Mode.THIN_CLIENT))
    assert (await desktop_app._build_view()).can_link is False


@pytest.mark.asyncio
async def test_an_installed_component_changes_the_buttons_without_a_restart(tmp_path):
    """Ticket 103: what the service layer can do was only read at startup."""
    from unittest.mock import AsyncMock

    from chronicler.core.models import ServerInfo

    runtime = build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK))
    app = DesktopApp(runtime)
    app.capabilities = {"import"}
    app.current_view = MagicMock(refresh=AsyncMock())
    system = AsyncMock()
    system.list_models.return_value = ModelCheck()
    system.get_server_info.return_value = ServerInfo(
        version="1.0.0", capabilities=["import", "transcribe"]
    )
    _with_system(runtime, system)

    await app.components.on_installed()

    assert "transcribe" in (app.capabilities or set())
    app.current_view.refresh.assert_awaited_once()


@pytest.mark.parametrize(
    ("settings", "names"),
    [
        ({"mode": Mode.FULL_STACK}, ("transcription", "normalization", "recording", "server")),
        ({"mode": Mode.THIN_CLIENT, "server_url": "http://localhost:1"}, ("recording",)),
    ],
)
def test_a_thin_client_lists_only_what_runs_on_this_machine(tmp_path, settings, names):
    app = DesktopApp(build_runtime(Settings(workspace_path=tmp_path, **settings)))

    assert app.components.names == names
