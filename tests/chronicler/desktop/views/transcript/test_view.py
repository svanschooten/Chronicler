"""Tests for TranscriptView - layout, lifecycle and transcript rendering."""

from unittest.mock import AsyncMock, MagicMock, Mock, patch

import flet as ft
import pytest

from chronicler.core.config import Mode, Settings
from chronicler.core.models import Chronicle, Tag, TranscriptLine
from chronicler.core.services.transcript_service import FIND_LIMIT
from chronicler.desktop.theme import theme_colors
from chronicler.desktop.views.transcript import TranscriptView
from chronicler.desktop.views.transcript.style import TRANSCRIPT_LINE_HEIGHT
from chronicler.desktop.views.transcript.view import (
    DEFAULT_PAGE_HEIGHT,
    DEFAULT_PAGE_WIDTH,
    MAX_DETAIL_WIDTH,
    MIN_DETAIL_WIDTH,
    READER_MARGIN_X,
    READER_MARGIN_Y,
    READER_MIN_HEIGHT,
    READER_MIN_WIDTH,
    detail_panel_width,
)
from chronicler.i18n import t
from tests.chronicler.desktop.component_fakes import fake_components
from tests.chronicler.desktop.controls import find_controls, text_values
from tests.services import fake_services


def _view_defaults():
    return {
        "file_stager": MagicMock(),
        "settings": Settings(),
        "available_models": lambda: [],
        "model_error": lambda: None,
        "on_reload": AsyncMock(),
        "components": fake_components(),
    }


@pytest.fixture
def make_view():
    def _make(
        chronicle=None, transcript_service=None, task_service=None, chronicle_service=None, **kwargs
    ):
        view = TranscriptView(
            chronicle or Chronicle(title="Some Chronicle"),
            fake_services(
                transcripts=transcript_service or AsyncMock(),
                tasks=task_service or AsyncMock(),
                chronicles=chronicle_service or AsyncMock(),
            ),
            AsyncMock(),
            **{**_view_defaults(), **kwargs},
        )
        view.file_picker = AsyncMock()
        view.transcript_area.update = MagicMock()
        view.transcript_text.update = MagicMock()
        return view

    return _make


def test_header_summarizes_the_chronicle(make_view):
    view = make_view(
        chronicle=Chronicle(title="Weekly product sync", kind="Work meeting", duration="48m")
    )

    values = text_values(view)

    assert "Weekly product sync" in values
    assert any("Work meeting" in v and "48m" in v for v in values)


def test_header_says_unknown_for_a_chronicle_with_no_duration_yet(make_view):
    view = make_view(chronicle=Chronicle(title="T", kind="Interview"))

    assert any("Unknown" in v for v in text_values(view))


def test_detail_panel_shows_status_speakers_and_tags(make_view):
    view = make_view(
        chronicle=Chronicle(
            title="T", status="Transcribed", speakers_count=4, tags=[Tag(name="product")]
        )
    )

    values = text_values(view)

    assert "Transcribed" in values
    assert "4 identified" in values
    assert "product" in values


def test_detail_panel_falls_back_when_there_are_no_tags(make_view):
    assert "No tags" in text_values(make_view())


@pytest.mark.parametrize("dark_mode", [True, False])
def test_panels_take_their_colors_from_the_palette(make_view, dark_mode):
    view = make_view(dark_mode=dark_mode)
    colors = theme_colors(dark_mode)

    body = view.controls[-1]
    panels = [
        c
        for c in find_controls(body, lambda c: isinstance(c, ft.Container))
        if c.bgcolor is not None
    ]

    assert panels
    assert all(panel.bgcolor == colors.card for panel in panels)


def test_did_mount_registers_the_file_picker_as_a_service_not_an_overlay(attach_page):
    """
    Regression test: FilePicker is a Service (flet.controls.services.service), not a visual
    control - the client fails with "Unknown control: FilePicker" if it's added to
    page.overlay.
    """
    view = TranscriptView(Chronicle(title="T"), fake_services(), AsyncMock(), **_view_defaults())
    page = attach_page(TranscriptView)
    page.overlay = []
    page.services = []

    view.did_mount()

    assert view.file_picker is not None
    assert view.file_picker in page.services
    assert view.file_picker not in page.overlay


def test_will_unmount_removes_the_file_picker(make_view, attach_page):
    view = make_view()
    page = attach_page(TranscriptView)
    page.services = [view.file_picker]

    view.will_unmount()

    assert page.services == []


def test_show_snackbar_uses_page_show_dialog(make_view, attach_page):
    view = make_view()
    page = attach_page(TranscriptView)

    view.show_snackbar("Something happened")

    (dialog,), _ = page.show_dialog.call_args
    assert isinstance(dialog, ft.SnackBar)


@pytest.mark.asyncio
async def test_back_clicked_calls_back(make_view):
    view = make_view()

    await view.back_clicked(MagicMock())

    view.on_back.assert_awaited_once()


@pytest.mark.asyncio
async def test_load_transcript_shows_a_placeholder_when_empty(make_view):
    transcript_service = AsyncMock()
    transcript_service.get_transcript.return_value = []
    view = make_view(transcript_service=transcript_service)

    await view.load_transcript()

    assert view.transcript_text.value == "Transcript is empty or still processing."


@pytest.mark.asyncio
async def test_load_transcript_reports_a_failure_in_the_transcript_body(make_view):
    transcript_service = AsyncMock()
    transcript_service.get_transcript.side_effect = RuntimeError("project db missing")
    view = make_view(transcript_service=transcript_service)

    await view.load_transcript()

    assert "project db missing" in view.transcript_text.value


@pytest.mark.asyncio
async def test_load_transcript_hides_timestamps_by_default(make_view):
    transcript_service = AsyncMock()
    transcript_service.get_transcript.return_value = [
        TranscriptLine(speaker_name="Alice", text="Hi", start_time=65.0, end_time=66.0)
    ]
    view = make_view(transcript_service=transcript_service)

    await view.load_transcript()

    assert view.transcript_text.value == "Alice: Hi"


@pytest.mark.asyncio
async def test_lines_with_no_speaker_render_as_unknown(make_view):
    transcript_service = AsyncMock()
    transcript_service.get_transcript.return_value = [
        TranscriptLine(text="Hi", start_time=0.0, end_time=1.0)
    ]
    view = make_view(transcript_service=transcript_service)

    await view.load_transcript()

    assert view.transcript_text.value == "Unknown: Hi"


@pytest.mark.asyncio
async def test_show_timestamps_reformats_without_refetching(make_view):
    """
    Toggling the checkbox shouldn't cost a round trip or flash "Loading..." - the lines are
    already in memory.
    """
    transcript_service = AsyncMock()
    transcript_service.get_transcript.return_value = [
        TranscriptLine(speaker_name="Alice", text="Hi", start_time=65.0, end_time=66.0)
    ]
    view = make_view(transcript_service=transcript_service)
    await view.load_transcript()
    transcript_service.get_transcript.reset_mock()

    event = MagicMock(control=MagicMock(value=True))
    await view.show_timestamps_changed(event)

    assert view.transcript_text.value == "[00:01:05] Alice: Hi"
    transcript_service.get_transcript.assert_not_awaited()

    event.control.value = False
    await view.show_timestamps_changed(event)

    assert view.transcript_text.value == "Alice: Hi"


class TestReadableLayout:
    """
    The read view used to be a read-only TextField capped at sixteen lines with a blank
    line between turns: it stopped partway down the panel however tall the window was,
    and hid everything past the cap.
    """

    def test_it_fills_the_panel_and_scrolls(self, make_view):
        view = make_view()

        assert view.transcript_area.expand is True
        assert view.transcript_area.scroll == ft.ScrollMode.AUTO

    def test_turns_are_one_line_apart_not_two(self, make_view):
        view = make_view()
        view.transcript_lines = [
            TranscriptLine(speaker_name="Alice", text="Hi", start_time=0.0, end_time=1.0),
            TranscriptLine(speaker_name="Bob", text="Hello", start_time=1.0, end_time=2.0),
        ]

        assert view._transcript_body() == "Alice: Hi\nBob: Hello"

    def test_the_spacing_is_a_line_height_rather_than_a_blank_line(self, make_view):
        view = make_view()

        assert view.transcript_text.style.height == TRANSCRIPT_LINE_HEIGHT

    def test_the_whole_transcript_stays_selectable_as_one_block(self, make_view):
        """Read and edit are separate modes precisely so this holds."""
        view = make_view()

        assert view.transcript_text.selectable is True

    def test_nothing_is_cut_off_by_a_line_cap(self, make_view):
        view = make_view()
        view.transcript_lines = [
            TranscriptLine(speaker_name="Alice", text=f"Line {n}", start_time=n, end_time=n + 1)
            for n in range(200)
        ]

        assert len(view._transcript_body().splitlines()) == 200

    @pytest.mark.asyncio
    async def test_the_timestamp_toggle_still_reformats_both_ways(self, make_view):
        transcript_service = AsyncMock()
        transcript_service.get_transcript.return_value = [
            TranscriptLine(speaker_name="Alice", text="Hi", start_time=65.0, end_time=66.0),
            TranscriptLine(speaker_name="Bob", text="Hello", start_time=70.0, end_time=71.0),
        ]
        view = make_view(transcript_service=transcript_service)
        await view.load_transcript()

        await view.show_timestamps_changed(MagicMock(control=MagicMock(value=True)))
        assert view.transcript_text.value == "[00:01:05] Alice: Hi\n[00:01:10] Bob: Hello"

        await view.show_timestamps_changed(MagicMock(control=MagicMock(value=False)))
        assert view.transcript_text.value == "Alice: Hi\nBob: Hello"


class TestRecordButton:
    """
    Recording runs on this machine in every deployment mode, so the button asks the local
    extras rather than the service layer. See docs/optional-extras.md.
    """

    MISSING = ImportError("no module")

    @staticmethod
    def _recording(error):
        return patch("chronicler.core.extras.import_error", return_value=error)

    def test_it_is_offered_when_the_extra_is_installed(self, make_view):
        with self._recording(None):
            button = make_view()._record_button()

        assert button.disabled is False
        assert button.tooltip is None

    def test_without_the_component_it_is_greyed_out_and_refers_to_settings(self, make_view):
        with self._recording(self.MISSING):
            button = make_view()._record_button()

        assert button.disabled is True
        assert "Recording is not installed" in button.tooltip
        assert "in Settings, under Optional components" in button.tooltip

    def test_install_without_asking_keeps_it_live(self, make_view):
        with self._recording(self.MISSING):
            button = make_view(components=fake_components(on_click=True))._record_button()

        assert button.disabled is False
        assert button.tooltip is None

    @pytest.mark.parametrize("error", [OSError("no PortAudio"), RuntimeError("no sound server")])
    def test_what_an_install_cannot_fix_stays_greyed_out(self, make_view, error):
        """The component is there, so saying to install it again would lead nowhere."""
        with self._recording(error):
            button = make_view(components=fake_components(on_click=True))._record_button()

        assert button.disabled is True
        assert "Settings" not in button.tooltip

    @pytest.mark.asyncio
    async def test_it_follows_an_install_while_the_view_is_open(self, make_view):
        """Ticket 103: the app refreshes the view once a component is installed."""
        with self._recording(self.MISSING):
            view = make_view()
        TestRefresh._stub_panels(view)
        assert view.record_button.disabled is True

        with self._recording(None):
            await view.refresh()

        assert view.record_button.disabled is False
        assert view.record_button.tooltip is None

    @pytest.mark.parametrize(
        ("installed", "still_there", "opens"),
        [(True, True, 1), (False, True, 0), (True, False, 0)],
    )
    @pytest.mark.asyncio
    async def test_a_click_installs_and_then_opens_the_dialog(
        self, make_view, installed, still_there, opens
    ):
        """Not after a failed install, nor when the page was left in the meantime."""
        view = make_view(components=fake_components(on_click=True, installed=installed))
        TestRefresh._stub_panels(view)
        module = "chronicler.desktop.views.transcript.view"

        with (
            patch(f"{module}.RecordingDialog") as dialog,
            patch(f"{module}.on_screen", return_value=still_there),
            patch.object(TranscriptView, "page", MagicMock()),
        ):
            dialog.return_value.run = AsyncMock()
            await view.record_clicked(MagicMock())

        assert view.components.ensure.await_args.args[0] == "recording"
        assert dialog.return_value.run.await_count == opens


class TestFocusedReader:
    """
    The reading dialog was a fixed 760x520 island, which is the opposite of what a
    focused reading mode is for on a large monitor.
    """

    def test_it_is_sized_from_the_window(self, make_view, attach_page):
        page = attach_page(TranscriptView)
        page.width, page.height = 2400, 1400
        view = make_view()
        reader = ft.Container()

        view._size_reader(reader)

        assert reader.width == 2400 - READER_MARGIN_X
        assert reader.height == 1400 - READER_MARGIN_Y

    def test_a_small_window_still_leaves_something_readable(self, make_view, attach_page):
        page = attach_page(TranscriptView)
        page.width, page.height = 400, 300
        view = make_view()
        reader = ft.Container()

        view._size_reader(reader)

        assert reader.width == READER_MIN_WIDTH
        assert reader.height == READER_MIN_HEIGHT

    def test_a_window_that_has_not_reported_its_size_falls_back(self, make_view, attach_page):
        page = attach_page(TranscriptView)
        page.width, page.height = None, None
        view = make_view()
        reader = ft.Container()

        view._size_reader(reader)

        assert reader.width == DEFAULT_PAGE_WIDTH - READER_MARGIN_X
        assert reader.height == DEFAULT_PAGE_HEIGHT - READER_MARGIN_Y


class TestDetailPanelWidth:
    def test_a_wide_window_gets_a_share_of_it(self):
        width = detail_panel_width(2400)

        assert MIN_DETAIL_WIDTH < width <= MAX_DETAIL_WIDTH

    def test_a_narrow_window_keeps_the_readable_floor(self):
        assert detail_panel_width(600) == MIN_DETAIL_WIDTH

    def test_an_ultrawide_window_stops_at_the_ceiling(self):
        assert detail_panel_width(7680) == MAX_DETAIL_WIDTH

    def test_it_grows_with_the_window_in_between(self):
        assert detail_panel_width(1200) < detail_panel_width(1800)

    def test_an_unknown_width_falls_back_to_the_floor(self):
        assert detail_panel_width(None) == MIN_DETAIL_WIDTH

    def test_it_never_takes_more_than_a_third_of_the_window(self):
        for page_width in (1000, 1440, 1920, 2560):
            assert detail_panel_width(page_width) <= page_width / 3 or (
                detail_panel_width(page_width) == MIN_DETAIL_WIDTH
            )


class TestResizing:
    def test_a_resize_widens_the_detail_panel(self, make_view, attach_page):
        view = make_view()
        page = attach_page(TranscriptView)
        page.width = 2400

        view.page_resized(MagicMock())

        assert view.detail_panel.width == detail_panel_width(2400)

    def test_a_resize_before_the_panel_is_painted_is_harmless(self, make_view, attach_page):
        view = make_view()
        page = attach_page(TranscriptView)
        page.width = None

        view.page_resized(MagicMock())

        assert view.detail_panel.width == MIN_DETAIL_WIDTH


class TestChronicleActions:
    def test_the_action_row_is_shown(self, make_view):
        view = make_view()

        assert view.actions is not None
        assert view.actions.chronicle is view.chronicle

    def test_summaries_are_gated_on_the_server_capability(self, make_view):
        allowed = make_view(capabilities=lambda: {"summarize"})
        blocked = make_view(capabilities=lambda: set())

        assert allowed.actions.can_summarize() is True
        assert blocked.actions.can_summarize() is False

    def test_with_no_capability_information_the_action_stays_available(self, make_view):
        view = make_view()

        assert view.actions.can_summarize() is True


class TestEditMode:
    def test_it_opens_in_read_mode(self, make_view):
        view = make_view()

        assert view.editing is False
        assert view.transcript_body.content is view.transcript_area

    @pytest.mark.asyncio
    async def test_toggling_swaps_in_the_editor(self, make_view, attach_page):
        view = make_view()
        attach_page(TranscriptView)
        view.editor.load = AsyncMock()

        await view.edit_toggled(MagicMock())

        assert view.editing is True
        assert view.transcript_body.content is view.editor
        view.editor.load.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_editing_opens_on_the_first_find_match(self, make_view, attach_page):
        view = make_view()
        attach_page(TranscriptView)
        view.editor.load = AsyncMock()
        first, second = (
            TranscriptLine(text="a match", start_time=9.0, end_time=10.0),
            TranscriptLine(text="another match", start_time=20.0, end_time=21.0),
        )
        view.found_lines = [first, second]

        await view.edit_toggled(MagicMock())

        view.editor.load.assert_awaited_once_with(show_line=first.id)

    @pytest.mark.asyncio
    async def test_editing_without_a_find_opens_where_it_was_left(self, make_view, attach_page):
        view = make_view()
        attach_page(TranscriptView)
        view.editor.load = AsyncMock()

        await view.edit_toggled(MagicMock())

        view.editor.load.assert_awaited_once_with(show_line=None)

    @pytest.mark.asyncio
    async def test_toggling_back_returns_to_the_read_view(self, make_view, attach_page):
        view = make_view()
        attach_page(TranscriptView)
        view.editor.load = AsyncMock()
        view.load_transcript = AsyncMock()

        await view.edit_toggled(MagicMock())
        await view.edit_toggled(MagicMock())

        assert view.editing is False
        assert view.transcript_body.content is view.transcript_area
        view.load_transcript.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_finishing_editing_saves_text_still_unsaved_first(self, make_view, attach_page):
        """The editor's fields send no blur once they are off the screen."""
        view = make_view()
        attach_page(TranscriptView)
        calls = []
        view.editor.load = AsyncMock()
        view.editor.finish_editing = AsyncMock(side_effect=lambda: calls.append("save"))
        view.load_transcript = AsyncMock(side_effect=lambda: calls.append("reload"))

        await view.edit_toggled(MagicMock())
        view.editor.finish_editing.assert_not_awaited()
        await view.edit_toggled(MagicMock())

        assert calls == ["save", "reload"]

    @pytest.mark.asyncio
    async def test_the_timestamp_checkbox_is_disabled_while_editing(self, make_view, attach_page):
        """Edit rows always show their own timestamp, so the read-view toggle means nothing."""
        view = make_view()
        attach_page(TranscriptView)
        view.editor.load = AsyncMock()

        await view.edit_toggled(MagicMock())

        assert view.timestamps_checkbox.disabled is True

    @pytest.mark.asyncio
    async def test_the_button_says_what_it_will_do_next(self, make_view, attach_page):
        view = make_view()
        attach_page(TranscriptView)
        view.editor.load = AsyncMock()

        assert view.edit_toggle.tooltip == "Edit the transcript"
        await view.edit_toggled(MagicMock())
        assert view.edit_toggle.tooltip == "Finish editing"

    @pytest.mark.asyncio
    async def test_a_reload_while_editing_does_not_rebuild_the_view(self, make_view, attach_page):
        """Rebuilding would drop the user back into read mode mid-edit."""
        rebuild = AsyncMock()
        view = make_view(on_reload=rebuild)
        attach_page(TranscriptView)
        view.editor.load = AsyncMock()
        view.load_transcript = AsyncMock()

        await view.edit_toggled(MagicMock())
        await view.reload()

        rebuild.assert_not_awaited()


class TestRefresh:
    """Ticket 027: what a finished task changed is re-read into the view already shown."""

    @staticmethod
    def _stub_panels(view):
        if isinstance(view.chronicle_service.get_chronicle.return_value, Mock):
            view.chronicle_service.get_chronicle.return_value = view.chronicle.model_copy()
        view.sources.load = AsyncMock()
        view.summaries.load = AsyncMock()
        view.load_transcript = AsyncMock()

    @pytest.mark.asyncio
    async def test_it_reloads_the_panels_and_the_transcript(self, make_view):
        view = make_view()
        self._stub_panels(view)

        await view.refresh()

        view.sources.load.assert_awaited_once()
        view.summaries.load.assert_awaited_once()
        view.load_transcript.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_it_leaves_the_transcript_alone_while_editing(self, make_view):
        view = make_view()
        self._stub_panels(view)
        view.editor.load = AsyncMock()
        view.editing = True

        await view.refresh()

        view.sources.load.assert_awaited_once()
        view.summaries.load.assert_awaited_once()
        view.load_transcript.assert_not_awaited()
        view.editor.load.assert_not_awaited()
        assert view.editing is True

    @pytest.mark.asyncio
    async def test_it_shows_the_stored_chronicle(self, make_view):
        chronicle = Chronicle(title="Draft", kind="Interview")
        stored = chronicle.model_copy(
            update={
                "title": "Final",
                "duration": "48m",
                "status": "Transcribed",
                "speakers_count": 3,
                "tags": [Tag(name="product")],
            }
        )
        chronicle_service = AsyncMock()
        chronicle_service.get_chronicle.return_value = stored
        view = make_view(chronicle=chronicle, chronicle_service=chronicle_service)
        self._stub_panels(view)

        await view.refresh()

        values = text_values(view)
        assert "Final" in values
        assert any("48m" in v for v in values)
        assert "Transcribed" in values
        assert "3 identified" in values
        assert "product" in values

    @pytest.mark.asyncio
    async def test_the_panels_keep_sharing_one_chronicle(self, make_view):
        """The panels hold the same object, so a new title reaches the export filename."""
        chronicle = Chronicle(title="Draft")
        chronicle_service = AsyncMock()
        chronicle_service.get_chronicle.return_value = chronicle.model_copy(
            update={"title": "Final"}
        )
        view = make_view(chronicle=chronicle, chronicle_service=chronicle_service)
        self._stub_panels(view)

        await view.refresh()

        assert view.chronicle is chronicle
        assert view.exporter.chronicle.title == "Final"

    @pytest.mark.asyncio
    async def test_it_goes_back_when_the_chronicle_is_gone(self, make_view):
        chronicle_service = AsyncMock()
        chronicle_service.get_chronicle.return_value = None
        view = make_view(chronicle_service=chronicle_service)
        self._stub_panels(view)

        await view.refresh()

        view.on_back.assert_awaited_once()
        view.sources.load.assert_not_awaited()


def test_open_folder_is_hidden_for_a_thin_client(make_view):
    full = make_view(settings=Settings(mode=Mode.FULL_STACK))
    thin = make_view(settings=Settings(server_url="http://server:8000", workspace_path=None))

    assert len(full._folder_buttons()) == 1
    assert thin._folder_buttons() == []


def _line(text, start=0.0, speaker="Alice"):
    return TranscriptLine(speaker_name=speaker, text=text, start_time=start, end_time=start + 1)


def _typed(value):
    return MagicMock(control=MagicMock(value=value))


class TestFindInTranscript:
    """Ticket 063: find shows only the lines that contain what was typed."""

    @pytest.mark.asyncio
    async def test_typing_shows_only_the_matching_lines(self, make_view):
        service = AsyncMock()
        service.get_transcript.return_value = [_line("hello"), _line("the budget", 5)]
        service.search_transcript.return_value = [_line("the budget", 5)]
        view = make_view(transcript_service=service)
        await view.load_transcript()

        await view.find_changed(_typed("budg"))

        service.search_transcript.assert_awaited_once_with(
            view.chronicle.id, "budg", limit=FIND_LIMIT + 1
        )
        assert "Alice: the budget" in view.transcript_text.value
        assert "hello" not in view.transcript_text.value
        assert "1" in view.transcript_text.value.splitlines()[0]

    @pytest.mark.asyncio
    async def test_clearing_the_field_shows_everything_again(self, make_view):
        service = AsyncMock()
        service.get_transcript.return_value = [_line("hello"), _line("budget", 5)]
        service.search_transcript.return_value = [_line("budget", 5)]
        view = make_view(transcript_service=service)
        await view.load_transcript()
        await view.find_changed(_typed("budget"))

        await view.find_changed(_typed(""))

        assert view.transcript_text.value == "Alice: hello\nAlice: budget"

    @pytest.mark.asyncio
    async def test_no_match_says_so(self, make_view):
        service = AsyncMock()
        service.get_transcript.return_value = [_line("hello")]
        service.search_transcript.return_value = []
        view = make_view(transcript_service=service)
        await view.load_transcript()

        await view.find_changed(_typed("zebra"))

        assert "zebra" in view.transcript_text.value

    @pytest.mark.asyncio
    async def test_a_reload_keeps_the_find_applied(self, make_view):
        service = AsyncMock()
        service.get_transcript.return_value = [_line("hello"), _line("budget", 5)]
        service.search_transcript.return_value = [_line("budget", 5)]
        view = make_view(transcript_service=service)
        await view.load_transcript()
        await view.find_changed(_typed("budget"))

        await view.load_transcript()

        assert service.search_transcript.await_count == 2
        assert "hello" not in view.transcript_text.value

    @pytest.mark.asyncio
    async def test_more_matches_than_are_shown_says_so(self, make_view):
        service = AsyncMock()
        service.get_transcript.return_value = [_line("again")]
        service.search_transcript.return_value = [
            _line(f"again {i}", i) for i in range(FIND_LIMIT + 1)
        ]
        view = make_view(transcript_service=service)
        await view.load_transcript()

        await view.find_changed(_typed("again"))

        heading, *_ = view.transcript_text.value.splitlines()
        assert heading == t("transcript.match_count_capped", count=FIND_LIMIT)
        assert f"again {FIND_LIMIT - 1}" in view.transcript_text.value
        assert f"again {FIND_LIMIT}" not in view.transcript_text.value

    @pytest.mark.asyncio
    async def test_exactly_the_limit_is_not_reported_as_more(self, make_view):
        service = AsyncMock()
        service.get_transcript.return_value = [_line("again")]
        service.search_transcript.return_value = [_line(f"again {i}", i) for i in range(FIND_LIMIT)]
        view = make_view(transcript_service=service)
        await view.load_transcript()

        await view.find_changed(_typed("again"))

        heading, *_ = view.transcript_text.value.splitlines()
        assert heading == t("transcript.match_count", count=FIND_LIMIT)

    @pytest.mark.asyncio
    async def test_an_older_result_arriving_late_is_dropped(self, make_view):
        service = AsyncMock()
        service.get_transcript.return_value = [_line("budget"), _line("bud", 5)]
        view = make_view(transcript_service=service)
        await view.load_transcript()

        async def search(chronicle_id, query, limit):
            if query == "bud":
                await view.find_changed(_typed("budget"))
                return [_line("bud", 5)]
            return [_line("budget")]

        service.search_transcript.side_effect = search
        await view.find_changed(_typed("bud"))

        assert "Alice: budget" in view.transcript_text.value
        assert "Alice: bud\n" not in view.transcript_text.value + "\n"
