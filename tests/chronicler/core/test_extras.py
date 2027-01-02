"""Tests for the optional-extras registry."""

import importlib
import sys
import tomllib
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from chronicler.core import components, extras

REPO_ROOT = Path(__file__).resolve().parents[3]


def _pyproject_extras() -> dict[str, list[str]]:
    with (REPO_ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)["project"]["optional-dependencies"]


class TestRegistry:
    def test_every_extra_declared_in_pyproject_is_registered(self):
        assert set(extras.EXTRAS) == set(_pyproject_extras()) - {"dev"}

    def test_an_extra_lists_exactly_what_pyproject_declares(self):
        """An install from the registry must get what `pip install .[name]` would."""
        declared = _pyproject_extras()
        for name, extra in extras.EXTRAS.items():
            assert list(extra.requirements) == declared[name], name

    @pytest.mark.parametrize("name", ["transcription", "normalization"])
    def test_pyav_stays_below_the_version_faster_whisper_cannot_use(self, name):
        """PyAV 19 dropped an argument that every faster-whisper up to 1.2.1 passes (122)."""
        limits = [r for r in _pyproject_extras()[name] if r.startswith("av>")]

        assert limits == ["av>=12,<19"]

    def test_an_extra_knows_the_modules_its_guard_imports(self):
        assert extras.get_extra("recording").modules == ("sounddevice",)
        assert extras.get_extra("normalization").modules == ("av", "numpy")
        assert extras.get_extra("transcription").modules == ("faster_whisper",)
        assert extras.get_extra("llm").modules == ("llama_cpp",)
        assert extras.get_extra("server").modules == ("fastapi", "uvicorn", "python_multipart")

    def test_an_unknown_extra_is_a_key_error_naming_it(self):
        with pytest.raises(KeyError, match="banjo"):
            extras.get_extra("banjo")

    def test_only_recording_needs_a_system_library(self):
        needing = {name for name, extra in extras.EXTRAS.items() if extra.system_packages}

        assert needing == {"recording"}
        assert extras.get_extra("recording").system_packages == ("libportaudio2",)


class TestAvailability:
    def test_every_module_of_an_extra_has_to_import(self):
        """The server needs FastAPI and Uvicorn both; one of them is not enough."""

        def only_fastapi(module):
            if module != "fastapi":
                raise ImportError(module)
            return MagicMock()

        with patch.object(extras.importlib, "import_module", side_effect=only_fastapi):
            assert not extras.is_available("server")

    def test_an_extra_with_several_packages_installs_all_of_them(self):
        command = extras.install_command("server")

        assert command[4:] == [
            "fastapi>=0.141.1,<1",
            "uvicorn[standard]>=0.30,<1",
            "python-multipart>=0.0.13",
        ]

    def test_it_agrees_with_a_real_import_attempt(self):
        try:
            importlib.import_module("av")
        except Exception:
            importable = False
        else:
            importable = True

        assert extras.is_available("normalization") is importable

    def test_an_import_error_means_unavailable(self):
        with patch.object(extras.importlib, "import_module", side_effect=ImportError("nope")):
            assert extras.is_available("recording") is False

    def test_a_module_that_loads_but_cannot_bind_is_also_unavailable(self):
        """
        sounddevice imports fine and then raises OSError looking for PortAudio, so a
        find_spec check would call it available. See docs/optional-extras.md.
        """
        with patch.object(extras.importlib, "import_module", side_effect=OSError("no PortAudio")):
            assert extras.is_available("recording") is False

    def test_availability_is_not_cached_between_calls(self):
        with patch.object(extras.importlib, "import_module", side_effect=ImportError):
            assert extras.is_available("recording") is False
        with patch.object(extras.importlib, "import_module", return_value=MagicMock()):
            assert extras.is_available("recording") is True


class TestMessages:
    def test_names_the_pip_extra(self):
        message = extras.missing_message("normalization")

        assert "chronicler[normalization]" in message

    def test_says_what_the_extra_is_for(self):
        assert "normali" in extras.missing_message("normalization").lower()

    def test_an_import_error_mentions_both_pip_and_the_system_package(self):
        message = extras.missing_message("recording", ImportError("no module"))

        assert "chronicler[recording]" in message
        assert "libportaudio2" in message

    def test_a_binding_failure_asks_only_for_the_system_package(self):
        message = extras.missing_message("recording", OSError("PortAudio library not found"))

        assert "libportaudio2" in message
        assert "pip install" not in message

    def test_a_binding_failure_for_an_extra_with_no_system_package_falls_back_to_pip(self):
        message = extras.missing_message("normalization", OSError("something odd"))

        assert "chronicler[normalization]" in message

    def test_the_download_size_is_offered_for_the_prompt(self):
        assert extras.download_estimate("normalization").endswith("MB")

    def test_transcription_warns_that_the_model_downloads_separately(self):
        assert "model" in extras.get_extra("transcription").note.lower()


class TestInstallability:
    def test_a_virtualenv_can_install(self):
        with (
            patch.object(sys, "prefix", "/somewhere/.venv"),
            patch.object(sys, "base_prefix", "/usr"),
        ):
            assert extras.can_install() is True

    def test_a_system_python_with_a_read_only_site_packages_cannot(self):
        with patch.object(sys, "prefix", "/usr"), patch.object(sys, "base_prefix", "/usr"):
            with patch.object(extras.os, "access", return_value=False):
                assert extras.can_install() is False

    def test_a_writable_user_install_can(self):
        with patch.object(sys, "prefix", "/usr"), patch.object(sys, "base_prefix", "/usr"):
            with patch.object(extras.os, "access", return_value=True):
                assert extras.can_install() is True


class TestInstallCommand:
    def test_runs_pip_through_the_running_interpreter(self):
        command = extras.install_command("recording")

        assert command[:4] == [sys.executable, "-m", "pip", "install"]

    def test_installs_the_requirement_rather_than_the_chronicler_extra(self):
        """
        Chronicler is not on PyPI, so `pip install chronicler[recording]` would fail on a
        checkout - see docs/optional-extras.md.
        """
        command = extras.install_command("recording")

        assert command[-1] == "sounddevice>=0.4,<1"
        assert not any("chronicler" in part for part in command)


class TestInstall:
    def test_a_successful_run_rechecks_the_import(self):
        with patch.object(extras.subprocess, "run") as run:
            run.return_value = MagicMock(returncode=0, stdout="Successfully installed", stderr="")
            with patch.object(extras, "is_available", return_value=True):
                result = extras.install("recording")

        assert result.ok is True

    def test_pip_succeeding_but_the_import_still_failing_is_not_a_success(self):
        """The PortAudio case: pip is happy, the module still cannot bind."""
        with patch.object(extras.subprocess, "run") as run:
            run.return_value = MagicMock(returncode=0, stdout="Successfully installed", stderr="")
            with patch.object(extras, "is_available", return_value=False):
                result = extras.install("recording")

        assert result.ok is False
        assert "libportaudio2" in result.output

    def test_a_failed_run_reports_pips_own_output(self):
        with patch.object(extras.subprocess, "run") as run:
            run.return_value = MagicMock(returncode=1, stdout="", stderr="No matching distribution")
            result = extras.install("recording")

        assert result.ok is False
        assert "No matching distribution" in result.output

    def test_pip_missing_entirely_is_reported_not_raised(self):
        with patch.object(extras.subprocess, "run", side_effect=OSError("no pip")):
            result = extras.install("recording")

        assert result.ok is False
        assert "no pip" in result.output

    def test_the_import_caches_are_invalidated_so_a_fresh_install_is_visible(self):
        with patch.object(extras.subprocess, "run") as run:
            run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            with patch.object(extras.importlib, "invalidate_caches") as invalidate:
                with patch.object(extras, "is_available", return_value=True):
                    extras.install("recording")

        invalidate.assert_called_once()


class TestEmbeddedRuntime:
    """
    The embedded runtime is a real Python, so pip would work - but whatever it installed
    would be gone after the next update. Components install from the locks it ships.
    See docs/runtime-build.md.
    """

    @pytest.fixture
    def runtime(self, tmp_path, monkeypatch):
        locks = tmp_path / extras.COMPONENT_LOCKS
        locks.mkdir(parents=True)
        (locks / "component-transcription.lock").write_text("faster-whisper==1.2.1\n")
        monkeypatch.setattr(extras.sys, "prefix", str(tmp_path))
        return locks

    def test_the_shipped_locks_identify_the_runtime(self, runtime):
        assert extras.is_embedded_runtime() is True

    def test_a_normal_interpreter_is_not_the_embedded_runtime(self):
        assert extras.is_embedded_runtime() is False

    def test_pip_is_not_offered(self, runtime):
        assert extras.can_install() is False

    def test_a_component_is_named_as_one_to_install(self, runtime):
        message = extras.missing_message("transcription")

        assert "components install transcription" in message
        assert "pip" not in message

    @pytest.mark.parametrize(
        ("platform", "command"),
        [("linux", "./Chronicler components"), ("win32", "Chronicler-cli.exe components")],
    )
    def test_the_message_names_the_file_that_can_install(
        self, runtime, monkeypatch, platform, command
    ):
        """On Windows the desktop executable has no console to show the download in."""
        monkeypatch.setattr(extras.sys, "platform", platform)

        assert command in extras.missing_message("transcription")

    @pytest.mark.parametrize(("platform", "named"), [("linux", True), ("win32", False)])
    def test_a_component_names_the_system_library_it_also_needs(
        self, runtime, monkeypatch, platform, named
    ):
        """The Windows wheel brings its own PortAudio."""
        (runtime / "component-recording.lock").write_text("sounddevice==0.5.6\n")
        monkeypatch.setattr(extras.sys, "platform", platform)

        message = extras.missing_message("recording")

        assert ("libportaudio2" in message) is named
        assert message.endswith("components install recording")

    @pytest.mark.parametrize(
        ("error", "expected"),
        [
            (ImportError("nope"), "in Settings"),
            (OSError("PortAudio library not found"), "needs the system library libportaudio2"),
            (RuntimeError("no sound server"), "no sound server"),
        ],
    )
    def test_the_unavailable_message_follows_what_went_wrong(
        self, runtime, monkeypatch, error, expected
    ):
        (runtime / "component-recording.lock").write_text("sounddevice==0.5.6\n")
        monkeypatch.setattr(components, "installed", lambda: ["recording"])

        with patch.object(extras.importlib, "import_module", side_effect=error):
            found = extras.import_error("recording")

        assert expected in extras.unavailable_message("recording", found)

    def test_a_missing_component_names_its_missing_library_too(self, runtime, monkeypatch):
        monkeypatch.setattr(extras, "lacks_system_library", lambda name: True)

        message = extras.unavailable_message("recording", ImportError("nope"))

        assert "in Settings" in message
        assert "sudo apt install libportaudio2" in message

    def test_a_component_is_only_available_when_it_was_installed(self, runtime, monkeypatch):
        """Ticket 102: transcription brings normalization's modules, but is another component."""
        (runtime / "component-normalization.lock").write_text("av==18.1.1\n")
        monkeypatch.setattr(extras.importlib, "import_module", lambda module: None)
        monkeypatch.setattr(components, "installed", lambda: ["transcription"])

        assert extras.is_available("transcription") is True
        assert extras.is_available("normalization") is False
        assert "Normalization is not installed" in extras.unavailable_message("normalization")

    def test_outside_a_release_the_imports_decide(self, monkeypatch):
        monkeypatch.setattr(extras.importlib, "import_module", lambda module: None)
        monkeypatch.setattr(components, "installed", lambda: [])

        assert extras.is_available("normalization") is True

    def test_an_extra_without_a_lock_is_not_in_this_build(self, runtime):
        message = extras.missing_message("llm")

        assert "not included in this build" in message
        assert "pip" not in message

    def test_a_missing_system_library_is_still_reported_as_itself(self, runtime):
        message = extras.missing_message("recording", OSError("PortAudio library not found"))

        assert "libportaudio2" in message


class TestReferringToSettings:
    """Ticket 104: where there is a settings page, no message asks for a terminal."""

    @pytest.fixture(autouse=True)
    def desktop(self, monkeypatch):
        monkeypatch.setattr(extras, "refers_to_settings", True)

    @pytest.mark.parametrize("name", extras.SETTINGS_COMPONENTS)
    def test_a_missing_component(self, name):
        message = extras.missing_message(name, ImportError("nope"))

        assert "in Settings, under Optional components" in message
        assert "components install" not in message
        assert "chronicler[" not in message

    def test_a_missing_system_library_is_still_named(self):
        message = extras.missing_message("recording", OSError("PortAudio library not found"))

        assert "libportaudio2" in message

    def test_what_is_there_but_does_not_load_gives_its_own_reason(self):
        message = extras.missing_message("transcription", OSError("bad CPU"))

        assert "bad CPU" in message
        assert "Settings" not in message

    def test_what_settings_does_not_list_keeps_its_own_message(self):
        assert "chronicler[llm]" in extras.missing_message("llm")


class TestInstallingInARelease:
    """Ticket 103: the settings page installs through one function in both kinds of install."""

    @pytest.fixture
    def runtime(self, tmp_path, monkeypatch):
        locks = tmp_path / extras.COMPONENT_LOCKS
        locks.mkdir(parents=True)
        (locks / "component-recording.lock").write_text("sounddevice==0.5.6\n")
        monkeypatch.setattr(extras.sys, "prefix", str(tmp_path))
        monkeypatch.setattr(extras.subprocess, "run", MagicMock(side_effect=AssertionError))

    def _install(self, monkeypatch, result, error=None):
        installed = MagicMock(return_value=result)
        monkeypatch.setattr(components, "install", installed)
        monkeypatch.setattr(extras, "import_error", lambda name: error)
        return extras.install("recording"), installed

    def test_it_installs_the_component(self, runtime, monkeypatch):
        result, installed = self._install(monkeypatch, extras.InstallResult(True, "done"))

        assert result.ok
        installed.assert_called_once_with(["recording"])

    def test_a_failure_is_passed_on(self, runtime, monkeypatch):
        failure = extras.InstallResult(False, "No space left on device")

        assert self._install(monkeypatch, failure)[0] == failure

    def test_a_missing_system_library_is_named(self, runtime, monkeypatch):
        result, _ = self._install(
            monkeypatch, extras.InstallResult(True, "done"), OSError("PortAudio library not found")
        )

        assert not result.ok
        assert "libportaudio2" in result.output

    def test_one_that_still_does_not_import_says_why(self, runtime, monkeypatch):
        """Not "install it from a terminal": that is what just happened."""
        result, _ = self._install(
            monkeypatch, extras.InstallResult(True, "done"), ImportError("bad ELF header")
        )

        assert not result.ok
        assert "bad ELF header" in result.output

    def test_only_what_the_release_has_a_lock_for_can_be_installed(self, runtime):
        assert extras.is_installable("recording") is True
        assert extras.is_installable("llm") is False

    def test_in_a_checkout_it_depends_on_the_environment(self, monkeypatch):
        monkeypatch.setattr(extras, "can_install", lambda: False)

        assert extras.is_installable("recording") is False


class TestSystemLibrary:
    @pytest.mark.parametrize(
        ("platform", "found", "lacks"),
        [("linux", None, True), ("linux", "libportaudio.so.2", False), ("win32", None, False)],
    )
    def test_only_linux_needs_portaudio_from_the_system(self, monkeypatch, platform, found, lacks):
        monkeypatch.setattr(extras.sys, "platform", platform)
        monkeypatch.setattr(extras.ctypes.util, "find_library", lambda name: found)

        assert extras.lacks_system_library("recording") is lacks

    def test_a_component_without_one_lacks_nothing(self, monkeypatch):
        monkeypatch.setattr(extras.ctypes.util, "find_library", lambda name: None)

        assert extras.lacks_system_library("server") is False
