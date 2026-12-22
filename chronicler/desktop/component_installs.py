"""
Installing optional components in the background. See docs/optional-extras.md.

The app holds this, not the settings page: an install goes on when the page is left, and the
page shows it again on return.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Hashable, Sequence
from dataclasses import dataclass
from enum import Enum, auto

from chronicler.core import extras
from chronicler.core.config import Mode, Settings
from chronicler.i18n import t

logger = logging.getLogger(__name__)

THIN_CLIENT_COMPONENTS = ("recording",)
"""The rest runs on the server, which has its own components."""


class State(Enum):
    CHECKING = auto()
    MISSING = auto()
    WAITING = auto()
    INSTALLING = auto()
    INSTALLED = auto()


@dataclass(frozen=True)
class Status:
    state: State
    error: str = ""
    """Why the last install failed."""
    lacks_library: bool = False
    """Whether the system library it also needs is missing, which the app cannot install."""


def listed_components(settings: Settings) -> tuple[str, ...]:
    if settings.desktop_mode is Mode.THIN_CLIENT:
        return THIN_CLIENT_COMPONENTS
    return extras.SETTINGS_COMPONENTS


def _probe(name: str) -> Status:
    """A real import, which can take seconds. Anything but an ImportError means it is there."""
    missing = isinstance(extras.import_error(name), ImportError)
    return Status(
        State.MISSING if missing else State.INSTALLED,
        lacks_library=extras.lacks_system_library(name),
    )


class ComponentInstalls:
    def __init__(
        self,
        settings: Settings,
        names: Sequence[str],
        on_installed: Callable[[], Awaitable[None]],
        notify: Callable[[str], None],
    ):
        self.settings = settings
        self.names = tuple(names)
        self.on_installed = on_installed
        self.notify = notify
        self._statuses = {name: Status(State.CHECKING) for name in self.names}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._one_at_a_time = asyncio.Lock()
        self._listeners: list[Callable[[], None]] = []
        self._waiting_clicks: set[Hashable] = set()

    def status(self, name: str) -> Status:
        return self._statuses[name]

    def listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Calls `listener` after every change, until the returned function is called."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def check(self) -> None:
        """Looks again at what is installed. A terminal may have changed it."""
        for name in self.names:
            before = self._statuses[name]
            found = await asyncio.to_thread(_probe, name)
            # An install that ran in the meantime knows better.
            if name not in self._tasks and self._statuses[name] is before:
                error = before.error if found.state is State.MISSING else ""
                self._set(name, Status(found.state, error, found.lacks_library))

    def start(self, name: str) -> asyncio.Task[None]:
        """Installs `name` in the background, after the ones that were started before it."""
        if name not in self._tasks:
            self._set(name, Status(State.WAITING))
            task = asyncio.create_task(self._install(name))
            self._tasks[name] = task
            task.add_done_callback(lambda _task: self._tasks.pop(name))
        return self._tasks[name]

    def installs_on_click(self, name: str) -> bool:
        """
        Whether a control that needs the missing `name` works all the same, because a click
        installs it. Otherwise the control is greyed out.
        """
        return (
            self.settings.extras.auto_install
            and name in self.names
            and extras.is_installable(name)
            and not extras.lacks_system_library(name)
        )

    async def ensure(self, name: str, key: Hashable | None = None) -> bool:
        """
        Whether what was clicked can go on: `name` is there, or it is now. Says why not.

        `key` stands for the button. A second click on it during the install returns False
        without a message, or its action would run twice afterwards.
        """
        error = await asyncio.to_thread(extras.import_error, name)
        if error is None:
            return True
        if not isinstance(error, ImportError) or not self.installs_on_click(name):
            self.notify(extras.unavailable_message(name, error))
            return False
        if key is not None and key in self._waiting_clicks:
            return False

        self._waiting_clicks.add(key)
        try:
            label = t(f"extras.names.{name}")
            self.notify(t("extras.installing", name=label, size=extras.download_estimate(name)))
            # The install goes on when the click does not.
            await asyncio.shield(self.start(name))
        finally:
            self._waiting_clicks.discard(key)
        return await asyncio.to_thread(extras.is_available, name)

    async def _install(self, name: str) -> None:
        async with self._one_at_a_time:
            self._set(name, Status(State.INSTALLING))
            try:
                result = await asyncio.to_thread(extras.install, name)
            except Exception as error:
                logger.exception(f"Installing {name} failed")
                result = extras.InstallResult(ok=False, output=str(error))
            found = await asyncio.to_thread(_probe, name)

        label = t(f"extras.names.{name}")
        if found.state is State.MISSING:
            self._set(name, Status(State.MISSING, result.output, found.lacks_library))
            # The last line is where pip gives its reason. The settings page shows all of it.
            reason = (result.output.strip().splitlines() or [""])[-1]
            self.notify(t("extras.install_failed", name=label, error=reason))
            return
        self._set(name, found)
        # Installed, but not usable yet: the system library it needs is missing.
        self.notify(t("extras.installed", name=label) if result.ok else result.output)
        # It can bring what another one needs, as transcription does for normalization.
        await self.check()
        await self.on_installed()

    def _set(self, name: str, status: Status) -> None:
        self._statuses[name] = status
        for listener in list(self._listeners):
            listener()
