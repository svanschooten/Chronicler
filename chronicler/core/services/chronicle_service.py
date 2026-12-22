import asyncio
import logging
import shutil
import threading
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from chronicler.core.audio_files import UnsupportedAudioError, require_audio_track
from chronicler.core.database_manager import DatabaseManager
from chronicler.core.file_staging import confine_to_directory, safe_display_name
from chronicler.core.models import SYSTEM_TAGS, Chronicle, Snapshot
from chronicler.core.rpc import service
from chronicler.core.schema import LinkRefusedError, check_linkable_project
from chronicler.core.services.transcript_service import TranscriptService
from chronicler.core.snapshots import SnapshotStore
from chronicler.core.sqlite import SQLiteChronicleRepository

logger = logging.getLogger(__name__)


class LinkPolicy:
    """
    Where a chronicle's project.db may live, when the caller names it.

    `None`, the default, allows anywhere: in the full-stack app the caller is the machine's
    own user. A server registers one built from `server.linked_chronicle_dirs`, so a remote
    caller cannot make it create folders, move uploads or run migrations wherever the
    server process can write. An empty list allows nowhere. See docs/security.md.
    """

    def __init__(self, allowed_dirs: Sequence[Path] | None = None):
        self.allowed_dirs = None if allowed_dirs is None else [Path(d) for d in allowed_dirs]

    def confine(self, project_path: str | Path) -> Path:
        """`project_path`, resolved, or LinkRefusedError("not_allowed")."""
        path = Path(project_path)
        if self.allowed_dirs is None:
            return path
        for root in self.allowed_dirs:
            try:
                return confine_to_directory(path, root, str(root))
            except ValueError:
                continue
        raise LinkRefusedError(path, "not_allowed")


@service(
    expose=[
        "add_audio_source",
        "create_chronicle",
        "delete_chronicle",
        "get_chronicle",
        "link_external_chronicle",
        "list_chronicles",
        "list_snapshots",
        "restore_snapshot",
        "search_chronicles",
        "edit_chronicle",
        "add_tag",
        "remove_tag",
    ]
)
class ChronicleService:
    def __init__(
        self,
        repository: SQLiteChronicleRepository,
        db_manager: DatabaseManager,
        transcripts: TranscriptService,
        link_policy: LinkPolicy | None = None,
    ):
        self.repository = repository
        self.db_manager = db_manager
        self.snapshots = SnapshotStore(db_manager)
        self.transcripts = transcripts
        self.link_policy = link_policy or LinkPolicy()

    async def list_chronicles(self) -> list[Chronicle]:
        return await self.repository.get_all()

    async def get_chronicle(self, chronicle_id: UUID) -> Chronicle | None:
        return await self.repository.get_by_id(chronicle_id)

    async def create_chronicle(self, title: str) -> Chronicle:
        """
        A new chronicle, its database in the workspace. A database elsewhere is only ever
        linked, through `link_external_chronicle`, which checks the file first: naming a
        path here let a caller have Chronicler's tables written into any SQLite file.
        """
        return await self.repository.create(Chronicle(title=title))

    async def link_external_chronicle(self, project_path: str) -> Chronicle:
        """
        Registers a project.db that lives outside the workspace, and reads what it can
        out of it.

        One service call rather than create-then-inspect from the client: a thin client
        would otherwise make four round trips, and a half-registered chronicle showing
        "Imported" with no speakers is the state this replaces. See docs/storage.md.
        """
        path = self.link_policy.confine(project_path)
        await asyncio.to_thread(check_linkable_project, path)
        chronicle = await self.repository.create(
            Chronicle(title=_title_for(path), project_path=str(path))
        )
        try:
            return await self.hydrate_from_project(chronicle.id)
        except Exception as error:
            # Leave nothing behind that opens onto the same error again. A failure to
            # clean up is logged, so it does not hide why the link failed.
            try:
                await self.delete_chronicle(chronicle.id)
            except Exception:
                logger.exception(f"Could not remove the failed link {chronicle.id}")
            detail = str(getattr(error, "orig", None) or error)
            raise LinkRefusedError(path, "unreadable", detail) from error

    async def hydrate_from_project(self, chronicle_id: UUID) -> Chronicle:
        """Fills in speaker count, duration and status from what the project db holds."""
        chronicle = await self.repository.get_by_id(chronicle_id)
        if chronicle is None:
            raise ValueError(f"No chronicle {chronicle_id}")
        await self.transcripts.reconcile_from_project(chronicle_id, timings=True)
        return await self.repository.get_by_id(chronicle_id) or chronicle

    async def edit_chronicle(
        self,
        chronicle_id: UUID,
        title: str | None = None,
        description: str | None = None,
        kind: str | None = None,
        duration: str | None = None,
    ) -> Chronicle:
        """
        Changes only the fields a user may edit, and only those given: `None` leaves a
        field as it is, so a caller holding an old copy cannot write back a duration or a
        status that a task has since changed. An empty string clears `description`,
        `kind` (back to "Unknown") and `duration`; an empty `title` is ignored, since a
        chronicle with no title is no use. Raises LookupError for an unknown chronicle.
        """
        chronicle = await self.repository.get_by_id(chronicle_id)
        if chronicle is None:
            raise LookupError(f"No chronicle {chronicle_id}")
        if title:
            chronicle.title = title
        if description is not None:
            chronicle.description = description or None
        if kind is not None:
            chronicle.kind = kind or "Unknown"
        if duration is not None:
            chronicle.duration = duration or None
        return await self.repository.update(chronicle)

    async def add_tag(self, chronicle_id: UUID, name: str) -> Chronicle:
        """
        Gives the chronicle a tag, creating it if no chronicle has it yet. Names match
        without regard to case, so typing "Product" reuses "product". A blank name changes
        nothing. Raises LookupError for an unknown chronicle.
        """
        if await self.repository.get_by_id(chronicle_id) is None:
            raise LookupError(f"No chronicle {chronicle_id}")
        name = " ".join(name.split())
        if name:
            await self.repository.add_tag(chronicle_id, name)
        return await self._stored(chronicle_id)

    async def remove_tag(self, chronicle_id: UUID, name: str) -> Chronicle:
        """
        Takes a tag off the chronicle. A tag no chronicle has any more is deleted. Raises
        LookupError for an unknown chronicle, and ValueError for a system tag (`SYSTEM_TAGS`),
        which follows the transcript and would come straight back.
        """
        if await self.repository.get_by_id(chronicle_id) is None:
            raise LookupError(f"No chronicle {chronicle_id}")
        if is_system_tag(name):
            raise ValueError(f"The {name} tag follows the chronicle's transcript")
        await self.repository.remove_tag(chronicle_id, name)
        return await self._stored(chronicle_id)

    async def _stored(self, chronicle_id: UUID) -> Chronicle:
        chronicle = await self.repository.get_by_id(chronicle_id)
        if chronicle is None:
            raise LookupError(f"No chronicle {chronicle_id}")
        return chronicle

    async def list_snapshots(self, chronicle_id: UUID) -> list[Snapshot]:
        """The copies kept from before a clean, an import, a re-transcription or a restore."""
        return await self.snapshots.list_snapshots(chronicle_id)

    async def restore_snapshot(self, chronicle_id: UUID, snapshot_name: str) -> Chronicle:
        """
        Puts one of the chronicle's snapshots back as its database, after saving the state it
        replaces. The speaker count, duration and status in the workspace are read from the
        restored file again. See docs/storage.md.
        """
        await self.snapshots.restore_project(chronicle_id, snapshot_name)
        return await self.hydrate_from_project(chronicle_id)

    async def update_chronicle(self, chronicle: Chronicle) -> Chronicle:
        """
        Saves a whole chronicle, for code in this process: it is not exposed over RPC, since
        it writes `status` and `speakers_count` too and so overwrites whatever a task set
        since the caller read its copy. `project_path` is kept: where its database lives is
        set when it is created or linked, and changing it here would move a chronicle past
        `LinkPolicy` and leave `DatabaseManager`'s cached location stale.
        """
        stored = await self.repository.get_by_id(chronicle.id)
        if stored is not None:
            chronicle = chronicle.model_copy(update={"project_path": stored.project_path})
        return await self.repository.update(chronicle)

    async def delete_chronicle(self, chronicle_id: UUID) -> None:
        """
        Removes a chronicle, and the files behind it unless they are only linked.

        The row goes first, then the project database is closed, then the files. In that
        order a task looking the chronicle up concurrently cannot cache the row again after
        `close_project` forgot it. No session may be open on the file when it is removed.
        See docs/storage.md.
        """
        chronicle = await self.repository.get_by_id(chronicle_id)
        await self.repository.delete(chronicle_id)
        await self.db_manager.close_project(str(chronicle_id))

        if chronicle and chronicle.project_path:
            logger.info(
                f"Unlinked chronicle {chronicle_id}; left {chronicle.project_path} in place"
            )
            return

        chronicle_dir = self.db_manager.workspace_path / "chronicles" / str(chronicle_id)
        if chronicle_dir.exists():
            await remove_directory(chronicle_dir)
            logger.info(f"Removed chronicle directory {chronicle_dir}")

    async def search_chronicles(self, query: str) -> list[Chronicle]:
        return await self.repository.search(query)

    async def add_audio_source(
        self, chronicle_id: UUID, file_path: str, original_name: str | None = None
    ) -> str:
        """
        Moves a staged file (see file_staging.py - staged under a throwaway UUID name,
        not the original one) into the chronicle's durable sources/ directory under its
        *original* name, so a later "which track is this?" listing (see
        TranscriptService.list_audio_sources) is actually readable.

        Refuses a file that is not audio with ``UnsupportedAudioError``: it would sit in
        sources/ and never be listed. See docs/audio-sources.md.
        """
        sources_dir = self.db_manager.ensure_sources_path_for(
            str(chronicle_id), await self.db_manager.project_path_for(chronicle_id)
        )
        resolved_source = confine_to_directory(
            file_path, self.db_manager.get_imports_path(), "the imports directory"
        )
        name = safe_display_name(original_name or resolved_source.name, resolved_source.name)
        try:
            require_audio_track(name)
        except UnsupportedAudioError:
            # Nothing else will take the staged file, and it would never be listed as a track.
            resolved_source.unlink(missing_ok=True)
            raise
        dest = await asyncio.to_thread(_move_into, sources_dir, resolved_source, name)
        logger.info(f"Added audio source '{dest.name}' for chronicle {chronicle_id}")
        return str(dest)


_move_lock = threading.Lock()


def _move_into(directory: Path, source: Path, name: str) -> Path:
    """
    Moves `source` into `directory` as `name`, or as "name (1)" and so on if that is taken.
    Between disks this is a full copy, so run it in a thread. It arrives under a hidden name,
    which is never listed as a track, and gets its own once it is complete.
    """
    stem, suffix = Path(name).stem, Path(name).suffix
    arriving = directory / f".{source.name}.part"
    try:
        shutil.move(source, arriving)
        # One at a time: choosing a free name and taking it are two steps, and two files
        # with one name could otherwise both get it.
        with _move_lock:
            dest = directory / name
            counter = 1
            while dest.exists():
                dest = directory / f"{stem} ({counter}){suffix}"
                counter += 1
            arriving.rename(dest)
    except BaseException:
        arriving.unlink(missing_ok=True)
        raise
    return dest


REMOVAL_ATTEMPTS = 5
REMOVAL_BACKOFF_SECONDS = 0.1


async def remove_directory(path: Path) -> None:
    """
    Removes `path`, retrying briefly before giving up.

    Closing the database releases the handle Chronicler itself was holding, but on
    Windows a virus scanner or the search indexer can still have one of these files open
    for a moment after it was last written, and that is reported as a hard failure rather
    than waited out. A few retries turn a crash into a pause.
    """
    for attempt in range(REMOVAL_ATTEMPTS):
        try:
            await asyncio.to_thread(shutil.rmtree, path)
            return
        except OSError as error:
            if attempt == REMOVAL_ATTEMPTS - 1:
                raise
            logger.debug(f"Could not remove {path} yet ({error}); retrying")
            await asyncio.sleep(REMOVAL_BACKOFF_SECONDS * (attempt + 1))


def _title_for(project_path: Path) -> str:
    """A linked chronicle is named after its own folder, not after "project.db"."""
    title = project_path.parent.name
    if title in ("", "chronicles"):
        return project_path.stem
    return title


def is_system_tag(name: str) -> bool:
    """Whether `name` is one of `SYSTEM_TAGS`, in any case."""
    return name.casefold() in {tag.casefold() for tag in SYSTEM_TAGS}
