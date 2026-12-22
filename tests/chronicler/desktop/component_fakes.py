"""A stand-in for the app's `ComponentInstalls`."""

from unittest.mock import AsyncMock, MagicMock


def fake_components(on_click: bool = False, installed: bool = True) -> MagicMock:
    """Whether a click installs what is missing, and how that install ends."""
    components = MagicMock()
    components.installs_on_click.return_value = on_click
    components.ensure = AsyncMock(return_value=installed)
    return components
