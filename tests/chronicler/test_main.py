import logging
import sys
from unittest.mock import MagicMock, patch

import pytest

from chronicler.__main__ import main
from chronicler.core.config import Mode, Settings


def test_main_default_mode():
    with (
        patch("sys.argv", ["chronicler"]),
        patch("chronicler.core.config.is_config_initialized", return_value=True),
        patch("chronicler.core.config.get_settings") as mock_get_settings,
        patch("chronicler.desktop.main.run_desktop") as mock_run_desktop,
    ):
        mock_settings = MagicMock()
        mock_settings.validate_for_mode.return_value = True
        mock_get_settings.return_value = mock_settings

        main()

        mock_run_desktop.assert_called_once()


def test_starting_with_windows_opens_a_minimized_window():
    with (
        patch("sys.argv", ["chronicler", "--minimized"]),
        patch("chronicler.desktop.main.run_desktop") as run_desktop,
    ):
        main()

        run_desktop.assert_called_once_with(minimized=True)


def test_main_server_mode():
    with (
        patch("sys.argv", ["chronicler", "server"]),
        patch("chronicler.core.config.is_config_initialized", return_value=True),
        patch("chronicler.core.config.get_settings") as mock_get_settings,
        patch("chronicler.server.main.run_server") as mock_run_server,
    ):
        mock_settings = MagicMock()
        mock_settings.validate_for_mode.return_value = True
        mock_get_settings.return_value = mock_settings

        main()

        mock_run_server.assert_called_once()
        mock_settings.validate_for_mode.assert_called_with(Mode.SERVER)


def test_main_verbose_logging():
    with (
        patch("sys.argv", ["chronicler", "--verbose"]),
        patch("logging.basicConfig") as mock_logging_config,
        patch("chronicler.core.config.is_config_initialized", return_value=True),
        patch("chronicler.core.config.get_settings") as mock_get_settings,
        patch("chronicler.desktop.main.run_desktop"),
    ):
        mock_settings = MagicMock()
        mock_settings.validate_for_mode.return_value = True
        mock_get_settings.return_value = mock_settings

        main()

        _, kwargs = mock_logging_config.call_args
        assert kwargs["level"] == logging.DEBUG


@pytest.mark.parametrize("mode", ["web", "client:web"])
def test_the_removed_web_client_modes_are_rejected(mode, capsys):
    with patch("sys.argv", ["chronicler", mode]), pytest.raises(SystemExit) as exit_info:
        main()

    assert exit_info.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_main_desktop_mode_alias():
    with (
        patch("sys.argv", ["chronicler", "desktop"]),
        patch("chronicler.core.config.is_config_initialized", return_value=True),
        patch("chronicler.core.config.get_settings") as mock_get_settings,
        patch("chronicler.desktop.main.run_desktop") as mock_run_desktop,
    ):
        mock_settings = MagicMock()
        mock_settings.validate_for_mode.return_value = True
        mock_get_settings.return_value = mock_settings

        main()

        mock_run_desktop.assert_called_once()


@patch("chronicler.core.wizard.configure_server")
@patch("chronicler.core.config.is_config_initialized", return_value=True)
@patch("chronicler.core.config.get_settings")
def test_main_checks_validity(mock_get_settings, mock_is_init, mock_configure):
    import sys

    mock_settings = MagicMock(spec=Settings)
    mock_settings.validate_for_mode.return_value = False
    mock_get_settings.return_value = mock_settings

    with (
        patch.object(sys, "argv", ["chronicler", "server"]),
        patch("chronicler.__main__.server_main"),
    ):
        main()

    mock_settings.validate_for_mode.assert_called_with(Mode.SERVER)
    mock_configure.assert_called_once_with(mock_settings, workspace=None, api_key=None)


@patch("chronicler.core.wizard.configure_server")
@patch("chronicler.core.config.is_config_initialized", return_value=True)
@patch("chronicler.core.config.get_settings")
def test_main_skips_setup_if_valid(mock_get_settings, mock_is_init, mock_configure):
    import sys

    mock_settings = MagicMock(spec=Settings)
    mock_settings.validate_for_mode.return_value = True
    mock_get_settings.return_value = mock_settings

    with (
        patch.object(sys, "argv", ["chronicler", "server"]),
        patch("chronicler.__main__.server_main"),
    ):
        main()

    mock_settings.validate_for_mode.assert_called_with(Mode.SERVER)
    mock_configure.assert_not_called()


@patch("chronicler.core.wizard.configure_server")
@patch("chronicler.core.config.is_config_initialized", return_value=False)
def test_desktop_mode_never_configures_the_server(mock_is_init, mock_configure):
    """
    The packaged desktop build is windowless and has no stdin, so setup happens on screen
    (chronicler.desktop.views.wizard). Even with nothing configured at all, `main()` must
    not call the console wizard - it would raise on `input()` with no console attached.
    """
    with (
        patch.object(sys, "argv", ["chronicler", "desktop"]),
        patch("chronicler.desktop.main.run_desktop") as mock_run_desktop,
    ):
        main()

    mock_configure.assert_not_called()
    mock_run_desktop.assert_called_once()


@patch("chronicler.core.wizard.configure_server")
@patch("chronicler.core.config.is_config_initialized", return_value=False)
def test_server_mode_configures_itself_when_nothing_is_configured(mock_is_init, mock_configure):
    """Nothing configured: the server sets itself up from flags, the environment or a prompt."""
    with (
        patch.object(sys, "argv", ["chronicler", "server"]),
        patch("chronicler.__main__.server_main"),
    ):
        main()

    mock_configure.assert_called_once()


class TestWithoutTheServerExtra:
    """A missing FastAPI or Uvicorn gets a sentence, not the traceback of `import uvicorn`."""

    @patch("chronicler.core.wizard.configure_server")
    @patch("chronicler.core.config.is_config_initialized", return_value=False)
    def test_server_mode_says_what_is_missing_before_the_wizard(self, mock_is_init, mock_configure):
        with (
            patch.object(sys, "argv", ["chronicler", "server"]),
            patch("chronicler.core.extras.is_available", return_value=False),
            patch("chronicler.server.main.run_server") as run_server,
            pytest.raises(SystemExit) as exited,
        ):
            main()

        assert "Running Chronicler as a server" in str(exited.value.code)
        mock_configure.assert_not_called()
        run_server.assert_not_called()

    def test_the_server_entry_point_checks_too(self):
        """`chronicler-server` calls server_main directly, skipping main()."""
        from chronicler.__main__ import server_main

        with (
            patch("chronicler.core.extras.is_available", return_value=False),
            patch("chronicler.server.main.run_server") as run_server,
            pytest.raises(SystemExit) as exited,
        ):
            server_main()

        assert "server" in str(exited.value.code)
        run_server.assert_not_called()

    @patch("chronicler.core.wizard.configure_server")
    def test_desktop_mode_does_not_need_it(self, mock_configure):
        with (
            patch.object(sys, "argv", ["chronicler"]),
            patch("chronicler.core.extras.is_available", return_value=False) as available,
            patch("chronicler.desktop.main.run_desktop") as run_desktop,
        ):
            main()

        available.assert_not_called()
        run_desktop.assert_called_once()


@patch("chronicler.core.wizard.configure_server")
@patch("chronicler.core.config.is_config_initialized", return_value=True)
@patch("chronicler.core.config.get_settings")
def test_flags_are_applied_even_when_the_configuration_is_complete(
    mock_get_settings, mock_is_init, mock_configure
):
    mock_settings = MagicMock(spec=Settings)
    mock_settings.validate_for_mode.return_value = True
    mock_get_settings.return_value = mock_settings

    with (
        patch.object(
            sys, "argv", ["chronicler", "server", "--workspace", "/srv/w", "--api-key", "k"]
        ),
        patch("chronicler.__main__.server_main"),
    ):
        main()

    mock_configure.assert_called_once_with(mock_settings, workspace="/srv/w", api_key="k")


@patch("chronicler.core.wizard.configure_server")
@patch("chronicler.core.config.is_config_initialized", return_value=False)
def test_a_server_that_cannot_be_set_up_exits_with_the_reason(mock_is_init, mock_configure):
    from chronicler.core.wizard import SetupError

    mock_configure.side_effect = SetupError("Pass --workspace PATH")

    with (
        patch.object(sys, "argv", ["chronicler", "server"]),
        patch("chronicler.__main__.server_main") as server_main,
        pytest.raises(SystemExit, match="--workspace"),
    ):
        main()

    server_main.assert_not_called()
