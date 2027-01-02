from unittest.mock import AsyncMock, MagicMock

import flet as ft
import pytest
import yaml

from chronicler.core.config import CONFIG_FILE_ENV_VAR, Mode, Settings, get_settings
from chronicler.core.models import ModelCheck
from chronicler.desktop.views.settings import SettingsView
from chronicler.i18n import set_locale


def _all_text(control) -> list[str]:
    """Every ft.Text value in a control tree, so assertions ignore exact nesting."""
    found = []
    if isinstance(control, ft.Text) and control.value:
        found.append(control.value)

    children = []
    content = getattr(control, "content", None)
    if content is not None:
        children.append(content)
    controls = getattr(control, "controls", None)
    if controls:
        children.extend(controls)

    for child in children:
        found.extend(_all_text(child))
    return found


def _inputs(view) -> dict[str, object]:
    """Every data-tagged input control, keyed by its settings path."""
    found: dict[str, object] = {}

    def walk(control):
        path = getattr(control, "data", None)
        if (
            isinstance(path, str)
            and "." in path
            and isinstance(control, ft.Dropdown | ft.TextField | ft.Switch)
        ):
            found[path] = control
        for child in [getattr(control, "content", None)] + list(
            getattr(control, "controls", None) or []
        ):
            if child is not None:
                walk(child)

    for control in view.controls:
        walk(control)
    return found


@pytest.fixture
def config_file(tmp_path, monkeypatch):
    path = tmp_path / "chronicler.yaml"
    path.write_text(yaml.dump({"dark_mode": True}))
    monkeypatch.setenv(CONFIG_FILE_ENV_VAR, str(path))
    get_settings.cache_clear()
    yield path
    get_settings.cache_clear()
    set_locale("en")


@pytest.fixture
def view(config_file):
    built = SettingsView(Settings())
    built.show_snackbar = MagicMock()
    return built, config_file


class TestSections:
    def test_every_configurable_group_is_present(self, view):
        built, _ = view
        text = " ".join(_all_text(ft.Column(controls=built.controls)))

        for heading in (
            "Appearance",
            "Workspace",
            "Connection",
            "Transcription defaults",
            "Cleaning",
            "Optional components",
        ):
            assert heading in text

    def test_the_transcription_section_says_its_values_are_only_defaults(self, view):
        built, _ = view
        text = " ".join(_all_text(ft.Column(controls=built.controls)))

        assert "overridden per task" in text.lower()

    def test_shows_the_real_workspace_path(self, config_file, tmp_path):
        settings = Settings(workspace_path=tmp_path / "ws")
        built = SettingsView(settings)

        assert str(tmp_path / "ws") in " ".join(_all_text(ft.Column(controls=built.controls)))

    def test_shows_thin_client_connection_info(self, config_file):
        settings = Settings(server_url="http://remote:8000")
        built = SettingsView(settings)
        text = " ".join(_all_text(ft.Column(controls=built.controls)))

        assert "http://remote:8000" in text
        assert "Thin Client" in text

    def test_shows_full_stack_connection_info(self, config_file, tmp_path):
        built = SettingsView(Settings(workspace_path=tmp_path))

        assert "Full Stack" in " ".join(_all_text(ft.Column(controls=built.controls)))

    def test_the_mode_decides_when_both_connections_are_kept(self, config_file, tmp_path):
        """Ticket 118: a server address alone used to read as Thin Client."""
        both = {"workspace_path": tmp_path, "server_url": "http://remote:8000"}
        shown = {}
        for mode in (Mode.FULL_STACK, Mode.THIN_CLIENT):
            built = SettingsView(Settings(mode=mode, **both))
            shown[mode] = " ".join(_all_text(ft.Column(controls=built.controls)))

        assert "http://remote:8000" not in shown[Mode.FULL_STACK]
        assert "Full Stack" in shown[Mode.FULL_STACK]
        assert str(tmp_path) not in shown[Mode.THIN_CLIENT]

    @pytest.mark.asyncio
    async def test_change_waits_for_components(self, config_file, tmp_path):
        """An install belongs to the app that is about to be closed."""
        changes = AsyncMock()
        components = MagicMock(busy=True)
        built = SettingsView(Settings(workspace_path=tmp_path), on_change_connection=changes)
        built.components = components
        built.show_snackbar = MagicMock()

        await built._change_connection_clicked(None)
        changes.assert_not_awaited()
        built.show_snackbar.assert_called_once()

        components.busy = False
        await built._change_connection_clicked(None)
        changes.assert_awaited_once()


class TestControlsReflectSettings:
    def test_transcription_language_offers_auto(self, view):
        built, _ = view
        dropdown = _inputs(built)["transcription.language"]

        assert dropdown.value == "auto"
        assert "auto" in [option.key for option in dropdown.options]

    def test_transcription_language_offers_the_ui_locales(self, view):
        built, _ = view
        keys = [option.key for option in _inputs(built)["transcription.language"].options]

        assert {"en", "nl"} <= set(keys)

    def test_a_configured_language_is_preselected(self, config_file):
        settings = Settings()
        settings.transcription.language = "nl"
        built = SettingsView(settings)

        assert _inputs(built)["transcription.language"].value == "nl"

    def test_model_size_offers_the_known_sizes(self, view):
        built, _ = view
        keys = [option.key for option in _inputs(built)["transcription.model_size"].options]

        assert "base" in keys
        assert "large-v3" in keys

    def test_threshold_shows_the_current_value(self, view):
        built, _ = view

        assert _inputs(built)["transcription.no_speech_threshold"].value == "0.6"

    def test_hallucination_phrases_render_one_per_line(self, view):
        built, _ = view
        value = _inputs(built)["cleaning.hallucination_phrases"].value

        assert value.splitlines()[0] == "you"
        assert len(value.splitlines()) > 3

    def test_the_api_key_field_is_masked(self, view):
        built, _ = view

        assert _inputs(built)["llm.api_key"].password is True


class TestLanguageModel:
    def test_a_gateway_does_not_offer_a_gguf_path(self, config_file):
        built = SettingsView(Settings(llm={"provider": "openai_compatible"}))

        assert "llm.model_path" not in _inputs(built)
        assert "llm.base_url" in _inputs(built)

    def test_a_local_model_offers_only_its_file(self, config_file):
        built = SettingsView(Settings(llm={"provider": "llama_cpp"}))
        inputs = _inputs(built)

        assert "llm.model_path" in inputs
        assert "llm.base_url" not in inputs
        assert "llm.api_key" not in inputs

    def test_switching_provider_swaps_the_fields(self, view):
        built, _ = view
        dropdown = _inputs(built)["llm.provider"]
        dropdown.value = "llama_cpp"

        # The rebuild is what the handler does after apply(); apply() itself is covered
        # separately and needs a page for its snackbar.
        built.settings.llm.provider = "llama_cpp"
        built.llm_fields.controls = built._llm_fields()

        assert "llm.model_path" in _inputs(built)

    @pytest.mark.asyncio
    async def test_changing_the_model_config_re_asks_the_service_layer(self, view):
        """Otherwise summaries stay greyed out until the app is restarted."""
        built, _ = view
        built.on_llm_change = AsyncMock(return_value=ModelCheck(models=["qwen3"]))

        await built.apply("llm.base_url", "http://localhost:8080/v1")

        built.on_llm_change.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_an_unrelated_change_does_not(self, view):
        built, _ = view
        built.on_llm_change = AsyncMock(return_value=ModelCheck(models=[]))

        await built.apply("transcription.model_size", "small")

        built.on_llm_change.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_testing_the_connection_reports_the_model_it_reached(self, view):
        built, _ = view
        built.settings.llm.provider = "openai_compatible"
        built.on_llm_change = AsyncMock(return_value=ModelCheck(models=["qwen3", "llama"]))

        await built.test_llm_clicked(MagicMock())

        assert "qwen3" in built.llm_status.value

    @pytest.mark.asyncio
    async def test_testing_the_connection_reports_a_failure(self, view):
        built, _ = view
        built.settings.llm.provider = "openai_compatible"
        built.on_llm_change = AsyncMock(
            return_value=ModelCheck(models=[], error="Could not reach http://localhost:8080")
        )

        await built.test_llm_clicked(MagicMock())

        assert "localhost:8080" in built.llm_status.value

    @pytest.mark.asyncio
    async def test_reaching_a_gateway_that_lists_nothing_says_so(self, view):
        built, _ = view
        built.settings.llm.provider = "openai_compatible"
        built.on_llm_change = AsyncMock(return_value=ModelCheck(models=[]))

        await built.test_llm_clicked(MagicMock())

        assert "no models" in built.llm_status.value.lower()


class TestThinClient:
    """The model configuration that matters in thin-client mode is the server's."""

    def test_the_language_model_section_is_hidden(self, config_file):
        built = SettingsView(Settings(server_url="http://localhost:8000", api_key="k"))
        inputs = _inputs(built)

        assert "llm.provider" not in inputs
        assert "llm.base_url" not in inputs

    def test_the_connection_section_says_where_the_work_happens(self, config_file):
        built = SettingsView(Settings(server_url="http://localhost:8000", api_key="k"))
        text = " ".join(_all_text(ft.Column(controls=built.controls)))

        assert "on the server" in text

    def test_a_full_stack_install_still_configures_it_here(self, view):
        built, _ = view

        assert "llm.provider" in _inputs(built)


class TestEditing:
    @pytest.mark.asyncio
    async def test_changing_the_language_persists_it(self, view):
        built, path = view

        await built.apply("transcription.language", "nl")

        assert yaml.safe_load(path.read_text())["transcription"]["language"] == "nl"
        built.show_snackbar.assert_called_once()

    @pytest.mark.asyncio
    async def test_changing_the_threshold_persists_it(self, view):
        built, path = view

        await built.apply("transcription.no_speech_threshold", "0.25")

        assert yaml.safe_load(path.read_text())["transcription"]["no_speech_threshold"] == 0.25

    @pytest.mark.asyncio
    async def test_editing_the_phrase_list_persists_it(self, view):
        built, path = view

        await built.apply("cleaning.hallucination_phrases", "eerste\ntweede")

        stored = yaml.safe_load(path.read_text())["cleaning"]["hallucination_phrases"]
        assert stored == ["eerste", "tweede"]

    @pytest.mark.asyncio
    async def test_an_invalid_value_is_rejected_and_not_saved(self, view):
        built, path = view

        applied = await built.apply("transcription.no_speech_threshold", "9")

        assert applied is False
        assert "transcription" not in (yaml.safe_load(path.read_text()) or {})

    @pytest.mark.asyncio
    async def test_an_unsafe_pattern_is_rejected(self, view):
        built, _ = view

        assert await built.apply("cleaning.strip_patterns", "(unclosed") is False

    @pytest.mark.asyncio
    async def test_a_control_change_routes_through_apply(self, view):
        built, path = view
        dropdown = _inputs(built)["transcription.model_size"]
        dropdown.value = "small"

        await built._value_changed(MagicMock(control=dropdown))

        assert yaml.safe_load(path.read_text())["transcription"]["model_size"] == "small"

    @pytest.mark.asyncio
    async def test_restoring_defaults_persists_them(self, view):
        built, path = view
        await built.apply("cleaning.hallucination_phrases", "custom")

        await built.restore_defaults_clicked(MagicMock(control=MagicMock(data="cleaning")))

        stored = yaml.safe_load(path.read_text())["cleaning"]["hallucination_phrases"]
        assert stored != ["custom"]
        assert "you" in stored


class TestCallbacks:
    @pytest.mark.asyncio
    async def test_dark_mode_persists_and_notifies(self, view):
        built, path = view
        callback = AsyncMock()
        built.on_dark_mode_change = callback

        await built._dark_mode_changed(MagicMock(control=MagicMock(value=False)))

        assert yaml.safe_load(path.read_text())["dark_mode"] is False
        callback.assert_awaited_once_with(False)

    @pytest.mark.asyncio
    async def test_dark_mode_without_a_callback_still_saves(self, view):
        built, path = view

        await built._dark_mode_changed(MagicMock(control=MagicMock(value=False)))

        assert yaml.safe_load(path.read_text())["dark_mode"] is False

    @pytest.mark.asyncio
    async def test_changing_the_locale_switches_the_active_translation(self, view):
        built, path = view
        callback = AsyncMock()
        built.on_locale_change = callback

        await built._locale_changed(MagicMock(control=MagicMock(value="nl")))

        from chronicler.i18n import get_locale

        assert get_locale() == "nl"
        assert yaml.safe_load(path.read_text())["ui"]["locale"] == "nl"
        callback.assert_awaited_once_with("nl")


class TestWorkspacePicker:
    @pytest.mark.asyncio
    async def test_picking_a_folder_persists_it(self, view, tmp_path):
        built, path = view
        built.file_picker = MagicMock()
        built.file_picker.get_directory_path = AsyncMock(return_value=str(tmp_path / "new-ws"))

        await built.pick_workspace_clicked(MagicMock())

        assert yaml.safe_load(path.read_text())["workspace_path"] == str(tmp_path / "new-ws")

    @pytest.mark.asyncio
    async def test_cancelling_the_picker_changes_nothing(self, view):
        built, path = view
        built.file_picker = MagicMock()
        built.file_picker.get_directory_path = AsyncMock(return_value=None)

        await built.pick_workspace_clicked(MagicMock())

        assert yaml.safe_load(path.read_text()).get("workspace_path") is None

    @pytest.mark.asyncio
    async def test_without_a_picker_it_reports_rather_than_crashing(self, view):
        built, _ = view
        built.file_picker = None

        await built.pick_workspace_clicked(MagicMock())

        built.show_snackbar.assert_called_once()


class TestTranscriptionDefaults:
    def test_every_per_task_parameter_has_a_default_here(self, view):
        built, _ = view

        paths = set(_inputs(built))
        assert {
            "transcription.language",
            "transcription.model_size",
            "transcription.no_speech_threshold",
            "transcription.normalize_first",
            "transcription.skip_silence",
        } <= paths

    @pytest.mark.asyncio
    async def test_skip_silence_is_on_and_can_be_turned_off(self, view):
        built, config = view
        switch = _inputs(built)["transcription.skip_silence"]
        assert switch.value is True

        switch.value = False
        await switch.on_change(MagicMock(control=switch))

        assert yaml.safe_load(config.read_text())["transcription"]["skip_silence"] is False

    def test_normalize_first_reflects_the_setting(self, config_file):
        settings = Settings()
        settings.transcription.normalize_first = True

        assert _inputs(SettingsView(settings))["transcription.normalize_first"].value is True

    @pytest.mark.asyncio
    async def test_normalize_first_persists(self, view):
        built, config = view

        await built.apply("transcription.normalize_first", True)

        assert yaml.safe_load(config.read_text())["transcription"]["normalize_first"] is True


class TestOptionalComponents:
    def test_auto_install_is_off_by_default(self, view):
        built, _ = view

        assert _inputs(built)["extras.auto_install"].value is False

    def test_auto_install_reflects_the_setting(self, config_file):
        settings = Settings()
        settings.extras.auto_install = True

        assert _inputs(SettingsView(settings))["extras.auto_install"].value is True

    @pytest.mark.asyncio
    async def test_auto_install_persists(self, view):
        built, config = view

        await built.apply("extras.auto_install", True)

        assert yaml.safe_load(config.read_text())["extras"]["auto_install"] is True


class TestQuietSaves:
    @pytest.mark.asyncio
    async def test_blurring_an_untouched_field_saves_nothing(self, view):
        built, config = view
        before = config.read_text()
        field = _inputs(built)["transcription.no_speech_threshold"]

        await built._value_changed(MagicMock(control=field))

        assert config.read_text() == before
        built.show_snackbar.assert_not_called()

    @pytest.mark.asyncio
    async def test_a_float_rendered_differently_is_not_a_change(self, view):
        built, config = view
        before = config.read_text()
        field = _inputs(built)["transcription.no_speech_threshold"]
        field.value = "0.60"

        await built._value_changed(MagicMock(control=field))

        assert config.read_text() == before
        built.show_snackbar.assert_not_called()

    @pytest.mark.asyncio
    async def test_a_list_differing_only_in_blank_lines_is_not_a_change(self, view):
        built, config = view
        before = config.read_text()
        field = _inputs(built)["cleaning.hallucination_phrases"]
        field.value = f"{field.value}\n\n"

        await built._value_changed(MagicMock(control=field))

        assert config.read_text() == before
        built.show_snackbar.assert_not_called()

    @pytest.mark.asyncio
    async def test_a_real_edit_still_saves_and_confirms(self, view):
        built, config = view
        field = _inputs(built)["transcription.no_speech_threshold"]
        field.value = "0.35"

        await built._value_changed(MagicMock(control=field))

        assert yaml.safe_load(config.read_text())["transcription"]["no_speech_threshold"] == 0.35
        built.show_snackbar.assert_called_once()

    @pytest.mark.asyncio
    async def test_an_invalid_value_is_still_reported(self, view):
        built, _ = view
        field = _inputs(built)["transcription.no_speech_threshold"]
        field.value = "17"

        await built._value_changed(MagicMock(control=field))

        built.show_snackbar.assert_called_once()
        assert "less than or equal" in built.show_snackbar.call_args[0][0]
