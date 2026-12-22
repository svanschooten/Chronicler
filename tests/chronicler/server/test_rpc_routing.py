import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from chronicler import __version__
from chronicler.core.config import Settings
from chronicler.core.config_sections import ServerSettings
from chronicler.core.database_manager import DatabaseManager
from chronicler.core.models import Chronicle, TranscriptLine
from chronicler.core.rpc import RpcServer, TempFile, service
from chronicler.core.sqlite import (
    SQLiteChronicleRepository,
    SQLiteTaskRepository,
    SQLiteTranscriptRepository,
)
from chronicler.server.main import build_rpc_server

_PATH_PROBE_FILES: dict[str, Path] = {}


@service(expose=["kept", "handed_over"])
class _PathProbeService:
    """Test-only service returning a plain `Path` and a `TempFile`."""

    def __init__(self, repository: SQLiteTaskRepository):
        self.repository = repository

    async def kept(self) -> Path:
        return _PATH_PROBE_FILES["kept"]

    async def handed_over(self) -> TempFile:
        return TempFile(_PATH_PROBE_FILES["handed_over"])


@service(expose=["session_id"])
class _SessionIdProbeService:
    """
    Test-only service exposing which AsyncSession backs its repository, so tests can prove
    each request gets a fresh one rather than reaching into RpcServer internals.
    """

    def __init__(self, repository: SQLiteTaskRepository):
        self.repository = repository

    async def session_id(self) -> int:
        return id(self.repository.session)  # type: ignore[attr-defined]


def _probe_services(db_manager, service_cls, sessions=None):
    """
    The `new_services` for a probe service built on a task repository: each call opens a
    session of its own, which `close` returns, as `local_services` does.
    """

    def new_services():
        session = db_manager.get_archive_session()
        if sessions is not None:
            sessions.append(session)
        instance = service_cls(SQLiteTaskRepository(session))

        class _Set:
            def of(self, _cls):
                return instance

            close = staticmethod(session.close)

        return _Set()

    return new_services


def _build_server_app(tmp_path, api_key: str = "test-key", linked_chronicle_dirs=()):
    """The wiring `run_server` serves, from chronicler/server/main.py."""
    db_manager = DatabaseManager(tmp_path)
    settings = Settings(
        workspace_path=tmp_path,
        api_key=api_key,
        server=ServerSettings(linked_chronicle_dirs=list(linked_chronicle_dirs)),
    )
    return db_manager, build_rpc_server(db_manager, settings).build()


@pytest.mark.asyncio
async def test_server_builds_without_error(tmp_path):
    db_manager, app = _build_server_app(tmp_path)
    try:
        await db_manager.init_archive()
        assert app is not None
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_server_routes_reject_missing_key(tmp_path):
    db_manager, app = _build_server_app(tmp_path)
    try:
        await db_manager.init_archive()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/chronicle/list_chronicles", json={})
            assert resp.status_code == 401

            resp = await client.post("/summary/list_summaries", json={"chronicle_id": ""})
            assert resp.status_code == 401

            resp = await client.post("/task/list_tasks", json={})
            assert resp.status_code == 401
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_server_routes_respond_with_valid_key(tmp_path):
    db_manager, app = _build_server_app(tmp_path, api_key="valid-key")
    try:
        await db_manager.init_archive()

        headers = {"X-API-Key": "valid-key"}
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/chronicle/list_chronicles", json={}, headers=headers)
            assert resp.status_code == 200
            assert resp.json() == []

            resp = await client.post("/task/list_tasks", json={}, headers=headers)
            assert resp.status_code == 200
            assert resp.json() == []

            resp = await client.post("/task/search_tasks", json={"query": ""}, headers=headers)
            assert resp.status_code == 200
            assert resp.json() == []

            resp = await client.post(
                "/chronicle/search_chronicles", json={"query": ""}, headers=headers
            )
            assert resp.status_code == 200
            assert resp.json() == []
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_each_request_gets_a_fresh_session(tmp_path):
    """
    Before this sprint, RpcServer resolved each service once at build() time, so every
    request shared one AsyncSession for the server's entire lifetime - unsafe under
    concurrent use.
    """
    db_manager = DatabaseManager(tmp_path)
    try:
        await db_manager.init_archive()

        # Keep every session alive, so a freed one cannot pass its id() to the next.
        sessions: list[AsyncSession] = []

        server = RpcServer(
            _probe_services(db_manager, _SessionIdProbeService, sessions),
            db_manager,
            services=[_SessionIdProbeService],
            api_key="probe-key",
        )
        app = server.build()

        headers = {"X-API-Key": "probe-key"}
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp1 = await client.post("/_sessionidprobe/session_id", json={}, headers=headers)
            resp2 = await client.post("/_sessionidprobe/session_id", json={}, headers=headers)
            assert resp1.status_code == 200
            assert resp2.status_code == 200
            assert resp1.json() != resp2.json()
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_request_scoped_session_is_closed_after_request(tmp_path, monkeypatch):
    db_manager = DatabaseManager(tmp_path)
    try:
        await db_manager.init_archive()

        server = RpcServer(
            _probe_services(db_manager, _SessionIdProbeService),
            db_manager,
            services=[_SessionIdProbeService],
            api_key="probe-key",
        )
        app = server.build()

        close_calls = 0
        original_close = AsyncSession.close

        async def counting_close(self):
            nonlocal close_calls
            close_calls += 1
            await original_close(self)

        monkeypatch.setattr(AsyncSession, "close", counting_close)

        headers = {"X-API-Key": "probe-key"}
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/_sessionidprobe/session_id", json={}, headers=headers)
            assert resp.status_code == 200

        assert close_calls == 1
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_transcript_reachable_over_rpc(tmp_path):
    """
    TranscriptService wasn't registered as an RPC service at all before this sprint - there
    was no way to reach it remotely, which is why Thin Client transcript viewing didn't
    work.
    """
    db_manager, app = _build_server_app(tmp_path, api_key="valid-key")
    try:
        await db_manager.init_archive()

        archive_session = db_manager.get_archive_session()
        async with archive_session:
            chronicle = await SQLiteChronicleRepository(archive_session).create(
                Chronicle(title="Remote Session")
            )

        project_session = await db_manager.get_project_session(str(chronicle.id))
        async with project_session:
            repo = SQLiteTranscriptRepository(project_session)
            speaker = await repo.get_or_create_speaker("Alice")
            await repo.add_lines(
                [TranscriptLine(speaker_id=speaker.id, start_time=0.0, end_time=1.0, text="Hi")]
            )
            await project_session.commit()

        headers = {"X-API-Key": "valid-key"}
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/transcript/get_transcript",
                json={"chronicle_id": str(chronicle.id)},
                headers=headers,
            )
            assert resp.status_code == 200
            data = resp.json()
            assert len(data) == 1
            assert data[0]["text"] == "Hi"
            assert data[0]["speaker_name"] == "Alice"
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_thin_client_full_flow_via_remote_container(tmp_path):
    """
    End-to-end thin-client story through remote_services specifically (not raw HTTP): create
    a chronicle, queue a task, let the server's own WorkerManager pick it up, then read it
    back - exactly the flow a live smoke test against a real running server exercised, which
    is what surfaced two real bugs this covers as regressions: RemoteServiceProxy failing to
    serialize UUID arguments at all (test_remote.py), and queue_import/queue_clean missing
    return type annotations, which silently made remote service callers get a raw dict back
    instead of a Task (fixed in task_service.py).
    """
    from chronicler.core.services.services import remote_services
    from chronicler.core.worker_wiring import build_worker_manager

    db_manager, app = _build_server_app(tmp_path, api_key="valid-key")
    try:
        await db_manager.init_archive()
        worker_manager = build_worker_manager(db_manager)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            remote = remote_services("http://test", "valid-key", client)
            chronicle_service = remote.chronicles
            task_service = remote.tasks

            chronicle = await chronicle_service.create_chronicle("Thin Client Flow")
            assert isinstance(chronicle, Chronicle)

            task = await task_service.queue_clean(chronicle.id)
            assert task.status.value == "PENDING"

            await worker_manager.process_tasks()

            tasks = await task_service.list_tasks(include_finished=True)
            (updated_task,) = [t for t in tasks if t.id == task.id]
            assert updated_task.status.value == "DONE"
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handshake_succeeds_against_a_real_server(tmp_path):
    from chronicler.core.handshake import perform_handshake
    from chronicler.core.services.services import remote_services

    db_manager, app = _build_server_app(tmp_path, api_key="valid-key")
    try:
        await db_manager.init_archive()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            remote = remote_services("http://test", "valid-key", client)
            await remote.chronicles.create_chronicle("Existing")

            info = await perform_handshake(remote.system)

            assert info.version == __version__
            assert info.chronicle_count == 1
            assert "import" in info.capabilities
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handshake_refuses_a_mismatched_server_version(tmp_path):
    from chronicler.core.handshake import HandshakeError, perform_handshake
    from chronicler.core.services.services import remote_services

    db_manager, app = _build_server_app(tmp_path, api_key="valid-key")
    try:
        await db_manager.init_archive()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            remote = remote_services("http://test", "valid-key", client)

            with patch("chronicler.core.services.system_service.__version__", "9.9.9"):
                with pytest.raises(HandshakeError, match="9.9.9"):
                    await perform_handshake(remote.system)
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handshake_reports_an_unreachable_server(tmp_path):
    from chronicler.core.handshake import HandshakeError, perform_handshake
    from chronicler.core.services.services import remote_services

    remote = remote_services("http://127.0.0.1:9", "valid-key", AsyncClient())

    with pytest.raises(HandshakeError):
        await perform_handshake(remote.system)


@pytest.mark.asyncio
async def test_handshake_rejects_a_wrong_api_key(tmp_path):
    from chronicler.core.handshake import HandshakeError, perform_handshake
    from chronicler.core.services.services import remote_services

    db_manager, app = _build_server_app(tmp_path, api_key="valid-key")
    try:
        await db_manager.init_archive()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            remote = remote_services("http://test", "wrong-key", client)

            with pytest.raises(HandshakeError):
                await perform_handshake(remote.system)
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_document_exports_reach_a_thin_client(tmp_path, monkeypatch):
    """
    HTML, PDF and the Chronicle archive were unreachable remotely: they return documents,
    JSON cannot carry bytes, and an unexposed method is not even installed on the proxy -
    so a thin client's Export menu raised AttributeError instead of exporting. Binary
    returns now travel as octet-stream. See docs/deployment-and-rpc.md.
    """
    import tempfile
    import zipfile
    from pathlib import Path

    from chronicler.core.services.services import remote_services

    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    db_manager, app = _build_server_app(tmp_path, api_key="valid-key")
    try:
        await db_manager.init_archive()

        async with db_manager.get_archive_session() as archive_session:
            chronicle = await SQLiteChronicleRepository(archive_session).create(
                Chronicle(title="Remote Exports")
            )

        async with await db_manager.get_project_session(str(chronicle.id)) as project_session:
            repo = SQLiteTranscriptRepository(project_session)
            speaker = await repo.get_or_create_speaker("Alice")
            await repo.add_lines(
                [TranscriptLine(speaker_id=speaker.id, start_time=0.0, end_time=1.0, text="Hi")]
            )
            await project_session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            remote = remote_services("http://test", "valid-key", client)
            exports = remote.exports

            html = await exports.export_html(chronicle.id, "Remote Exports")
            pdf = await exports.export_pdf(chronicle.id, "Remote Exports")
            archive = await exports.export_zip(chronicle.id)

        assert "Alice" in html
        assert bytes(pdf).startswith(b"%PDF")
        assert isinstance(archive, Path)
        with zipfile.ZipFile(archive) as bundle:
            assert "Remote Exports/project.db" in bundle.namelist()
            assert bundle.read("Remote Exports/project.db").startswith(b"SQLite format 3")
        # The server's copy is gone once sent; only the client's download is left.
        assert list(scratch.iterdir()) == [archive]
        archive.unlink()
    finally:
        await db_manager.close_all()


def _project_db(path):
    """A project.db at the current schema, as Link accepts."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine

    from chronicler.core.database_manager import _MIGRATIONS_ROOT

    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as connection:
        cfg = Config()
        cfg.set_main_option("script_location", str(_MIGRATIONS_ROOT / "project"))
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, "head")
    engine.dispose()
    return path


@pytest.mark.asyncio
async def test_a_remote_caller_can_link_a_project_path_only_in_an_allowed_folder(tmp_path):
    """Ticket 076: a server confines `project_path` to `server.linked_chronicle_dirs`."""
    workspace = tmp_path / "workspace"
    shared = tmp_path / "shared"
    outside = _project_db(tmp_path / "elsewhere" / "project.db")
    inside = _project_db(shared / "project.db")
    db_manager, app = _build_server_app(workspace, linked_chronicle_dirs=[shared])
    try:
        await db_manager.init_archive()
        headers = {"X-API-Key": "test-key"}
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            refused = await client.post(
                "/chronicle/link_external_chronicle",
                json={"project_path": str(outside)},
                headers=headers,
            )
            allowed = await client.post(
                "/chronicle/link_external_chronicle",
                json={"project_path": str(inside)},
                headers=headers,
            )
            listed = await client.post("/chronicle/list_chronicles", json={}, headers=headers)

        assert refused.status_code >= 400
        assert allowed.status_code == 200
        assert [chronicle["project_path"] for chronicle in listed.json()] == [str(inside.resolve())]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_create_chronicle_cannot_name_a_database_elsewhere(tmp_path):
    """
    Only Link, which checks the file first, places a chronicle's database outside the
    workspace. Create used to take a `project_path` that skipped that check, so any SQLite
    file in an allowed folder could get Chronicler's tables written into it.
    """
    shared = tmp_path / "shared"
    foreign = shared / "someone-elses.db"
    shared.mkdir()
    with closing(sqlite3.connect(foreign)) as connection, connection:
        connection.execute("CREATE TABLE notes (body TEXT)")
    db_manager, app = _build_server_app(tmp_path / "workspace", linked_chronicle_dirs=[shared])
    try:
        await db_manager.init_archive()
        headers = {"X-API-Key": "test-key"}
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            created = await client.post(
                "/chronicle/create_chronicle",
                json={"title": "Sneaky", "project_path": str(foreign)},
                headers=headers,
            )

        assert created.status_code == 200
        assert created.json()["project_path"] is None
        with closing(sqlite3.connect(foreign)) as connection:
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
        assert tables == {"notes"}
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_thin_client_finds_a_spoken_phrase(tmp_path):
    """
    Ticket 063 end to end over RPC: upload a transcript, import it on the server, then find
    the chronicle and the line from the thin client, as typed results.
    """
    import io

    from chronicler.core.models import TranscriptMatch
    from chronicler.core.services.services import remote_services
    from chronicler.core.worker_wiring import build_worker_manager

    db_manager, app = _build_server_app(tmp_path, api_key="valid-key")
    try:
        await db_manager.init_archive()
        worker_manager = build_worker_manager(db_manager)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            remote = remote_services("http://test", "valid-key", client)
            chronicles = remote.chronicles
            tasks = remote.tasks
            transcripts = remote.transcripts

            chronicle = await chronicles.create_chronicle("Quarterly planning")
            transcript = b"Alice: Good morning everyone\nBob: Let's go over the budget for Q3\n"
            uploaded = await client.post(
                "/upload",
                files={"file": ("meeting.txt", io.BytesIO(transcript), "text/plain")},
                headers={"X-API-Key": "valid-key"},
            )
            await tasks.queue_import(chronicle.id, uploaded.json()["file_path"])
            await worker_manager.process_tasks()

            [match] = await transcripts.search_transcripts("budget for q3")
            lines = await transcripts.search_transcript(chronicle.id, "good morning")

        assert isinstance(match, TranscriptMatch)
        assert match.chronicle.title == "Quarterly planning"
        assert [(line.speaker_name, line.text) for line in match.lines] == [
            ("Bob", "Let's go over the budget for Q3")
        ]
        assert [line.text for line in lines] == ["Good morning everyone"]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_refusal_reaches_a_thin_client_as_the_same_exception_and_message(tmp_path):
    from uuid import uuid4

    from chronicler.core.processing.regex_guard import UnsafePatternError
    from chronicler.core.services.services import remote_services

    db_manager, app = _build_server_app(tmp_path, api_key="valid-key")
    try:
        await db_manager.init_archive()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            remote = remote_services("http://test", "valid-key", client)
            chronicle = await remote.chronicles.create_chronicle("Refusals")

            with pytest.raises(UnsafePatternError, match="Invalid regular expression"):
                await remote.tasks.queue_import(chronicle.id, "/imports/x.txt", regex="(unclosed")

            unknown = uuid4()
            with pytest.raises(LookupError, match=str(unknown)):
                await remote.transcripts.get_transcript(unknown)
    finally:
        await db_manager.close_all()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (LookupError("no such chronicle"), ("LookupError", 404)),
        (KeyError("secret-key"), None),
        (IndexError("3"), None),
        (RuntimeError("/srv/workspace/x.db is locked"), None),
        (FileNotFoundError("/srv/workspace/x.db"), None),
    ],
)
def test_only_errors_meant_for_the_user_are_explained(error, expected):
    from chronicler.core.rpc import refusal_for

    assert refusal_for(error) == expected


def test_a_subtitle_refusal_is_explained_as_unprocessable():
    from chronicler.core.formatting import NoRealTimestampsError
    from chronicler.core.rpc import refusal_for

    assert refusal_for(NoRealTimestampsError("no timings")) == ("NoRealTimestampsError", 422)


@pytest.mark.asyncio
async def test_only_a_temp_file_is_streamed_and_deleted(tmp_path):
    """
    A method returning a plain `Path`, such as one naming a chronicle's audio, must never have
    that file deleted for being sent: only a `TempFile` is handed over.
    """
    db_manager = DatabaseManager(tmp_path)
    try:
        await db_manager.init_archive()
        kept = tmp_path / "recording.wav"
        kept.write_bytes(b"RIFF")
        handed_over = tmp_path / "export.zip"
        handed_over.write_bytes(b"PK")
        _PATH_PROBE_FILES.update(kept=kept, handed_over=handed_over)

        app = RpcServer(
            _probe_services(db_manager, _PathProbeService),
            db_manager,
            services=[_PathProbeService],
            api_key="probe-key",
        ).build()

        headers = {"X-API-Key": "probe-key"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            plain = await client.post("/_pathprobe/kept", json={}, headers=headers)
            streamed = await client.post("/_pathprobe/handed_over", json={}, headers=headers)

        assert plain.json() == str(kept)
        assert kept.exists()
        assert streamed.content == b"PK"
        assert not handed_over.exists()
    finally:
        await db_manager.close_all()


def test_a_file_that_is_not_audio_is_explained_as_unprocessable():
    from chronicler.core.audio_files import UnsupportedAudioError
    from chronicler.core.rpc import refusal_for

    assert refusal_for(UnsupportedAudioError("x")) == ("UnsupportedAudioError", 422)


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/system/ping", "/upload"])
async def test_a_wrong_key_is_refused_whatever_characters_it_has(tmp_path, path):
    """Ticket 092: a key with a non-ASCII character answered 500."""
    db_manager, app = _build_server_app(tmp_path, api_key="valid-key")
    try:
        await db_manager.init_archive()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            for key in ("bé".encode(), "bé".encode("latin-1"), b"\xff\xfe"):
                resp = await client.post(path, json={}, headers={b"X-API-Key": key})
                assert resp.status_code == 403, key
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_client_and_a_server_agree_on_a_non_ascii_key(tmp_path):
    from chronicler.core.file_staging import RemoteFileStager
    from chronicler.core.services.services import remote_services

    db_manager, app = _build_server_app(tmp_path / "workspace", api_key="sleutel-é-鍵")
    picked = tmp_path / "notes.txt"
    picked.write_text("Alice: hi\n")
    try:
        await db_manager.init_archive()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            remote = remote_services("http://test", "sleutel-é-鍵", client)
            assert await remote.chronicles.list_chronicles() == []

            stager = RemoteFileStager("http://test", "sleutel-é-鍵", client=client)
            assert Path(await stager.stage(str(picked))).is_file()
    finally:
        await db_manager.close_all()
