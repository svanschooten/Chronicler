"""Which schema a database file has, migrating it, and refusing files this version cannot open."""

import logging
import sqlite3
from contextlib import closing
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import inspect
from sqlalchemy.engine import Connection

if TYPE_CHECKING:
    from alembic.config import Config

logger = logging.getLogger(__name__)

_MIGRATIONS_ROOT = Path(__file__).resolve().parent.parent / "migrations"


class NewerSchemaError(RuntimeError):
    """
    A database that a newer Chronicler has already upgraded, so this one cannot open it.
    `kind` is "chronicle" or "workspace", so a client can say so in the user's language; the
    message itself is English, for logs and the server's console.
    """

    def __init__(self, chain: str):
        self.kind = "chronicle" if chain == "project" else "workspace"
        what = self.kind
        super().__init__(
            f"This {what} was made by a newer version of Chronicler. "
            "Update Chronicler to open it; the file is unchanged."
        )


def _alembic_config(chain: str) -> "Config":
    # Imported here: thin clients never migrate, and alembic costs about half a second.
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(_MIGRATIONS_ROOT / chain))
    return cfg


@cache
def _known_revisions(chain: str) -> frozenset[str]:
    """The revisions this version ships, read once: they cannot change while it runs."""
    from alembic.script import ScriptDirectory

    scripts = ScriptDirectory.from_config(_alembic_config(chain))
    return frozenset(script.revision for script in scripts.walk_revisions())


@cache
def _head_revisions(chain: str) -> frozenset[str]:
    """The revisions a database of this chain is stamped with once fully migrated."""
    from alembic.script import ScriptDirectory

    return frozenset(ScriptDirectory.from_config(_alembic_config(chain)).get_heads())


def _open_read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)


def _stamped_revisions(connection: sqlite3.Connection) -> set[str]:
    """The revisions a file says it is at. Raises sqlite3.Error if it has no such table."""
    return {row[0] for row in connection.execute("SELECT version_num FROM alembic_version")}


def behind_head(path: Path) -> bool:
    """
    Whether the project.db at `path` is stamped with a revision this version knows and
    would migrate. Read-only. False for anything else (missing, unreadable, newer, not a
    Chronicler file), which opening it reports better.
    """
    try:
        with closing(_open_read_only(path)) as connection:
            stamped = _stamped_revisions(connection)
    except sqlite3.Error:
        return False
    return (
        bool(stamped)
        and stamped <= _known_revisions("project")
        and (stamped != _head_revisions("project"))
    )


def _refuse_newer_schema(connection: Connection, chain: str) -> None:
    """
    Raises NewerSchemaError if the database is stamped with a revision this version does
    not have. Without it Alembic stops with "Can't locate revision identified by '...'",
    which tells the user nothing about what to do. A new database has no stamp yet.
    """
    if not inspect(connection).has_table("alembic_version"):
        return
    stamped = {
        row[0] for row in connection.exec_driver_sql("SELECT version_num FROM alembic_version")
    }
    if not stamped <= _known_revisions(chain):
        raise NewerSchemaError(chain)


def run_alembic_upgrade(connection: Connection, chain: str) -> None:
    """
    Run one migration chain ("archive" or "project") to head against an already-open sync
    connection - see chronicler/migrations/<chain>/env.py, which picks this connection up
    via config.attributes["connection"] instead of opening its own engine.

    Refuses a database that a newer Chronicler has upgraded, before touching it.
    """
    from alembic import command

    _refuse_newer_schema(connection, chain)
    logger.info(f"Running {chain} migrations")
    cfg = _alembic_config(chain)
    cfg.attributes["connection"] = connection
    command.upgrade(cfg, "head")


class LinkRefusedError(ValueError):
    """
    A file that cannot be linked as a chronicle. `reason` is one of `REASONS`, so a client
    can say why in its own language; `detail` is the underlying error, if any.
    """

    REASONS = {
        "not_found": "no such file",
        "not_chronicler": "not a Chronicler database",
        "newer_version": "made by a newer version of Chronicler",
        "not_allowed": "outside the folders this server allows chronicles in",
        "unreadable": "could not be read",
    }

    def __init__(self, path: Path | str, reason: str, detail: str = ""):
        self.path = str(path)
        self.reason = reason
        self.detail = detail
        suffix = f" ({detail})" if detail else ""
        super().__init__(f"Cannot link {path}: {self.REASONS[reason]}{suffix}")


def check_linkable_project(path: Path) -> None:
    """
    Raises LinkRefusedError unless `path` is a project.db this version of Chronicler can
    open. Read-only, and before anything is registered: opening a project runs its
    migrations, which would write Chronicler's tables into any SQLite file it was given.
    """
    if not path.is_file():
        raise LinkRefusedError(path, "not_found")
    try:
        connection = _open_read_only(path)
    except sqlite3.Error as error:
        raise LinkRefusedError(path, "unreadable", str(error)) from error
    try:
        with closing(connection):
            revisions = _stamped_revisions(connection)
    except sqlite3.DatabaseError as error:
        # "file is not a database", or "no such table" for a SQLite file of something else.
        if "locked" in str(error) or "busy" in str(error):
            raise LinkRefusedError(path, "unreadable", str(error)) from error
        raise LinkRefusedError(path, "not_chronicler") from error
    if not revisions:
        raise LinkRefusedError(path, "not_chronicler")
    if not revisions <= _known_revisions("project"):
        raise LinkRefusedError(path, "newer_version")
