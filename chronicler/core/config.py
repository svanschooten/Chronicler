import json
import locale
import logging
import os
import tempfile
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from platformdirs import user_config_dir
from pydantic import Field, ValidationError, field_validator
from pydantic.fields import FieldInfo
from pydantic_settings import (
    BaseSettings,
    DotEnvSettingsSource,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from chronicler.core.config_sections import (
    CleaningSettings,
    ExtrasSettings,
    LlmSettings,
    NormalizationSettings,
    ServerSettings,
    SummarySettings,
    TranscriptionSettings,
    UiSettings,
)
from chronicler.core.workspace_lock import probe_writable

SECTION_MODELS: dict[str, type] = {
    "transcription": TranscriptionSettings,
    "cleaning": CleaningSettings,
    "normalization": NormalizationSettings,
    "llm": LlmSettings,
    "summary": SummarySettings,
    "ui": UiSettings,
    "extras": ExtrasSettings,
    "server": ServerSettings,
}

logger = logging.getLogger(__name__)

CONFIG_FILE_ENV_VAR = "CHRONICLER_CONFIG_FILE"


def config_file_override() -> Path | None:
    """The explicitly requested config file, if there is one."""
    value = os.environ.get(CONFIG_FILE_ENV_VAR)
    return Path(value).expanduser() if value else None


def set_config_file_override(path: Path | str | None) -> None:
    """Requests a specific config file for this process."""
    if path is None:
        os.environ.pop(CONFIG_FILE_ENV_VAR, None)
    else:
        os.environ[CONFIG_FILE_ENV_VAR] = str(path)
    get_settings.cache_clear()


def _default_config_candidates() -> list[Path]:
    """Where to look when no config file was explicitly requested, in priority order."""
    config_dir = Path(user_config_dir("Chronicler"))
    return [
        Path.home() / ".chronicler_config.yaml",
        config_dir / "settings.yaml",
        config_dir / "settings.json",
    ]


def _read_config_text(path: Path) -> str:
    """
    The file's text as UTF-8, whatever the locale. A file that is not valid UTF-8 is read
    in the locale's encoding instead: on Windows, a file saved as "ANSI" by an older editor
    is in the code page, and it loaded before Chronicler read UTF-8. The next save rewrites
    it as UTF-8.
    """
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        fallback = locale.getpreferredencoding(False)
        if fallback.lower().replace("-", "") in ("utf8", "utf8sig"):
            raise
        logger.info("Config file %s is not UTF-8; reading it as %s", path, fallback)
        return raw.decode(fallback)


def _load_config(path: Path) -> dict[str, Any]:
    """Parses a config file. Raises when it cannot."""
    text = _read_config_text(path)
    loaded = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise ValueError("expected a mapping at the top level")
    return loaded


def _read_config(path: Path) -> dict[str, Any]:
    try:
        return _load_config(path)
    except Exception:
        logger.warning("Failed to parse config file %s", path, exc_info=True)
        return {}


def resolve_config_file() -> Path | None:
    """The config file Chronicler will actually read, or None if there isn't one yet."""
    explicit = config_file_override()
    if explicit is not None:
        if explicit.exists():
            return explicit
        logger.warning("Config file %s does not exist; using defaults", explicit)
        return None

    return next((path for path in _default_config_candidates() if path.exists()), None)


def _drop_invalid_sections(raw: dict[str, Any]) -> dict[str, Any]:
    """Replaces any section that fails validation with its defaults, warning about it."""
    cleaned = dict(raw)
    for name, model in SECTION_MODELS.items():
        if name not in cleaned:
            continue
        try:
            model(**(cleaned[name] or {}))
        except (ValidationError, TypeError):
            logger.warning("Ignoring invalid '%s' configuration section; using defaults", name)
            cleaned.pop(name)
    return cleaned


def _move_server_key(raw: dict[str, Any]) -> dict[str, Any]:
    """
    Up to 1.2.6 a thin client kept the key of its server in `api_key`, which is the key this
    computer hands out itself. Moves it, so it is never offered as this computer's own. A file
    that names `server_api_key`, even without a value, was saved since: its `api_key` is its own.
    """
    mode = raw.get("mode")
    mode = LEGACY_MODES.get(mode, mode) if isinstance(mode, str) else None
    thin = mode == Mode.THIN_CLIENT or (
        mode not in list(Mode) and raw.get("server_url") and not raw.get("workspace_path")
    )
    if not thin or not raw.get("api_key") or "server_api_key" in raw:
        return raw
    return {**raw, "server_api_key": raw["api_key"], "api_key": None}


def _environment_key(settings_cls: type[BaseSettings]) -> str | None:
    """CHRONICLER_API_KEY, which wins over the file's `api_key`. A `.env` file does not."""
    return EnvSettingsSource(settings_cls)().get("api_key")


def _write_owner_only(path: Path, data: bytes) -> None:
    """
    Writes `data` to a file only its owner can read: a backup of a config can hold API
    keys, whatever mode the original had. Windows has no such mode bits.
    """
    path.unlink(missing_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as f:
        f.write(data)


class FileConfigSettingsSource(PydanticBaseSettingsSource):
    def get_field_value(self, field: FieldInfo, field_name: str) -> tuple[Any, str, bool]:
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        path = resolve_config_file()
        if path is None:
            return {}
        raw = _drop_invalid_sections(_read_config(path))
        # Moved, the old key would win over the one in the environment that replaces it.
        return raw if _environment_key(self.settings_cls) else _move_server_key(raw)


def _deep_merge(target: dict[str, Any], extra: dict[str, Any]) -> None:
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_merge(target[key], value)
        else:
            target[key] = value


def _keep_file_values(
    values: dict[str, Any], environment: dict[str, Any], existing: dict[str, Any]
) -> None:
    """
    Replaces every value the environment set with what the file already had, or drops it
    when the file had nothing, recursing into sections such as `llm`.

    A file value equal to the environment's is dropped too: that is how an earlier
    version's save leaked environment secrets into the file, and the environment still
    supplies it.
    """
    for key, env_value in environment.items():
        current = values.get(key)
        if isinstance(env_value, dict) and isinstance(current, dict):
            previous = existing.get(key)
            _keep_file_values(current, env_value, previous if isinstance(previous, dict) else {})
        elif key in existing and existing[key] != env_value:
            values[key] = existing[key]
        else:
            values.pop(key, None)


class Mode(StrEnum):
    """How this installation runs. The one vocabulary for the CLI, the config and the UI."""

    FULL_STACK = "full_stack"
    THIN_CLIENT = "thin_client"
    SERVER = "server"


# Spellings earlier versions saved. `client:web` went with the web client and reads as
# unset, so the mode is inferred from the server URL and workspace.
LEGACY_MODES: dict[str, Mode | None] = {
    "desktop:full_stack": Mode.FULL_STACK,
    "desktop:thin_client": Mode.THIN_CLIENT,
    "client:web": None,
}


class Settings(BaseSettings):
    app_name: str = "Chronicler"
    workspace_path: Path | None = None
    server_url: str | None = None
    server_api_key: str | None = None
    """The key of the server a thin client connects to."""
    api_key: str | None = None
    """The key this computer asks of others when it is the server."""
    mode: Mode | None = None
    dark_mode: bool = True

    @field_validator("mode", mode="before")
    @classmethod
    def _read_stored_mode(cls, mode: Any) -> Any:
        """Accepts the old spellings, and reads a mode it does not know as unset."""
        if mode is None or isinstance(mode, Mode):
            return mode
        if mode in LEGACY_MODES:
            if LEGACY_MODES[mode] is None:
                logger.warning("The mode %r was removed; ignoring it in the config", mode)
            return LEGACY_MODES[mode]
        try:
            return Mode(mode)
        except ValueError:
            logger.warning("Ignoring unknown mode %r in the config", mode)
            return None

    transcription: TranscriptionSettings = Field(default_factory=TranscriptionSettings)
    cleaning: CleaningSettings = Field(default_factory=CleaningSettings)
    normalization: NormalizationSettings = Field(default_factory=NormalizationSettings)
    llm: LlmSettings = Field(default_factory=LlmSettings)
    summary: SummarySettings = Field(default_factory=SummarySettings)
    ui: UiSettings = Field(default_factory=UiSettings)
    extras: ExtrasSettings = Field(default_factory=ExtrasSettings)
    server: ServerSettings = Field(default_factory=ServerSettings)

    @property
    def config_dir(self) -> Path:
        return Path(user_config_dir(self.app_name))

    def is_workspace_valid(self) -> bool:
        if self.workspace_path is None:
            return False
        if not self.workspace_path.exists() or not self.workspace_path.is_dir():
            return False

        try:
            probe_writable(self.workspace_path)
        except OSError:
            return False
        return True

    @property
    def effective_mode(self) -> Mode:
        """The stored mode, or the one a config saved without it describes."""
        if self.mode is not None:
            return self.mode
        if self.server_url and not self.workspace_path:
            return Mode.THIN_CLIENT
        return Mode.FULL_STACK

    @property
    def desktop_mode(self) -> Mode:
        """
        The mode the desktop app runs in. A server's configuration opens its workspace as a
        full stack.
        """
        mode = self.effective_mode
        return Mode.FULL_STACK if mode is Mode.SERVER else mode

    @property
    def key_for_server(self) -> str | None:
        """
        What a thin client sends. Falls back to `api_key` because CHRONICLER_API_KEY used to
        be the way to give it one.
        """
        return self.server_api_key or self.api_key

    def validate_for_mode(self, mode: Mode) -> bool:
        """Whether the settings are complete enough to run in a given mode."""
        if mode is Mode.SERVER:
            return self.workspace_path is not None and bool(self.api_key)
        if mode is Mode.THIN_CLIENT:
            return bool(self.server_url) and bool(self.key_for_server)
        return self.workspace_path is not None

    def save(self) -> Path:
        """
        Writes the configuration, leaving out anything set through the environment or a
        `.env` file: those are usually secrets, and saving them would copy them into a
        plain file the first time anything changed. The file keeps whatever it already
        had for those settings. See docs/configuration.md.
        """
        config_file = self.save_path()
        # A symlinked config (say, from a dotfiles folder) is written where it points, so
        # swapping the new file in below does not replace the link with a plain file.
        target = config_file.resolve()
        target.parent.mkdir(parents=True, exist_ok=True)

        values = json.loads(self.model_dump_json())
        existing: dict[str, Any] = {}
        keeps_old_key = False
        if target.exists():
            try:
                raw = _load_config(target)
                existing = _move_server_key(raw)
            except Exception:
                backup = target.with_name(target.name + ".bak")
                logger.warning(
                    "Could not parse %s; keeping a copy at %s before replacing it",
                    target,
                    backup,
                    exc_info=True,
                )
                _write_owner_only(backup, target.read_bytes())
            else:
                # As long as the environment's key stands in for the old one, the file stays as
                # it was: moved here, the old key would win at the next start.
                keeps_old_key = (
                    existing is not raw
                    and self.effective_mode is Mode.THIN_CLIENT
                    and not self.server_api_key
                    and bool(_environment_key(type(self)))
                )
                if keeps_old_key:
                    existing = raw
        _keep_file_values(values, self._environment_values(), existing)
        if keeps_old_key:
            values.pop("server_api_key", None)
        else:
            # Always there, also when the environment has it: see `_move_server_key`.
            values.setdefault("server_api_key", None)

        # Written to a temp file beside the target, then swapped in, so a crash cannot leave a
        # truncated config. mkstemp creates it owner-only (600): the file can hold API keys.
        # Windows has no such mode bits. Synced before the swap, so a power cut cannot leave
        # the new name pointing at data that never reached the disk.
        descriptor, temp_name = tempfile.mkstemp(
            dir=target.parent, prefix=target.name + ".", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as f:
                yaml.dump(values, f, default_flow_style=False, allow_unicode=True)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_name, target)
        except BaseException:
            Path(temp_name).unlink(missing_ok=True)
            raise

        return config_file

    @classmethod
    def _environment_values(cls) -> dict[str, Any]:
        """What the environment and `.env` set, nested the way the settings are."""
        values: dict[str, Any] = {}
        for source in (DotEnvSettingsSource(cls), EnvSettingsSource(cls)):
            _deep_merge(values, source())
        return values

    @classmethod
    def is_from_environment(cls, name: str) -> bool:
        """Whether `save()` leaves this setting out, so that changing it does not last."""
        return name in cls._environment_values()

    def save_path(self) -> Path:
        """Where `save()` will write."""
        explicit = config_file_override()
        if explicit is not None:
            return explicit

        home_config = Path.home() / ".chronicler_config.yaml"
        if home_config.exists():
            return home_config
        return self.config_dir / "settings.yaml"

    model_config = SettingsConfigDict(
        env_prefix="CHRONICLER_",
        env_file=".env",
        extra="ignore",
        env_nested_delimiter="__",
        protected_namespaces=(),
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            FileConfigSettingsSource(settings_cls),
            dotenv_settings,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


def is_config_initialized() -> bool:
    config_file = resolve_config_file()
    if config_file is None:
        return False
    logger.info("Chronicler config loaded from %s", config_file)
    return True
