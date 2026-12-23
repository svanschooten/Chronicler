<p align="center">
  <img src="assets/icon.png" alt="Chronicler icon" width="128">
</p>

# Chronicler

![CI](https://github.com/svanschooten/Chronicler/actions/workflows/continuous-integration-workflow.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![License](https://img.shields.io/github/license/svanschooten/Chronicler)
![Version](https://img.shields.io/github/v/tag/svanschooten/Chronicler?label=version)
![Status](https://img.shields.io/badge/status-alpha-blue)

> Preserve conversations. Discover knowledge.

Chronicler is a local-first transcript management application for importing, generating, processing, editing, searching, and exporting transcripts.

A single recorded conversation is called a **Chronicle**.

Chronicler is designed for:

* Work meetings
* Interviews
* Lectures
* D&D campaigns
* Personal recordings
* Any situation where spoken conversations need to become searchable knowledge

A Chronicle is a portable project containing everything related to a conversation, including transcripts, recordings, metadata, exports, and future analysis.

## Concepts

### Chronicle

A Chronicle is a self-contained record of a conversation or recording.

Examples include:

* A weekly work meeting
* A D&D session
* An interview
* A lecture

A Chronicle can contain:

* Metadata
* Tags
* Speakers
* Transcript
* Audio recordings
* Generated exports
* AI-generated content and analysis

Every Chronicle is stored independently, making it easy to archive, copy, back up, or share without requiring the rest of the workspace.

### Chronicler

Chronicler is the application used to create, manage, and process Chronicles.

The application is built around a shared service layer. Whether running locally or remotely, the same application services perform the work.

## Deployment modes

Chronicler supports three deployment modes.

The active mode is determined by the application configuration and the command used to start the application.

### Full Stack

A complete local installation containing:

* Flet user interface
* Application services
* Local storage
* Background processing
* Local AI models

Everything runs on the local machine.

### Server

A headless Chronicler instance providing:

* HTTP API
* Chronicle storage
* Database management
* Background processing
* GPU accelerated processing

The server is a complete Chronicler instance, not only a transcription server.

### Thin Client

A lightweight client containing:

* Flet user interface
* Remote service access

All processing, storage, and AI models remain on the server.

```mermaid
flowchart LR

subgraph Full Stack
    UI1[Flet UI]
    S1[Application Services]
    DB1[Workspace]
    UI1 --> S1
    S1 --> DB1
end

subgraph Server
    API[Generated HTTP API]
    S2[Application Services]
    DB2[Workspace]

    API --> S2
    S2 --> DB2
end

subgraph Thin Client
    UI2[Flet UI]
    Proxy[Generated Service Proxy]
    UI2 --> Proxy
end

Proxy --> API
```

## Storage

Chronicler separates application configuration from user data.

### Configuration

Application configuration contains machine-specific settings such as:

* Workspace location
* Deployment mode
* Remote server configuration
* API key for authentication
* Provider configuration
* User preferences

Configuration is stored in the operating system's user configuration directory.

Example:

```text
~/.chronicler_config.yaml
```

The configuration determines whether `python -m chronicler` starts a local Full Stack instance or a Thin Client connected to a remote server.

### Automatic Configuration Validation

Chronicler automatically validates your configuration based on the mode you are running. If required settings (like a workspace path for a server or a remote URL for a thin client) are missing, Chronicler will automatically launch the relevant steps of the configuration wizard to help you set it up.

### Workspace

A workspace contains application data together with one or more Chronicles.

```text
ChroniclerWorkspace/
│
├── chronicler.db          Workspace database
│
├── imports/               Staging area for picked or uploaded files
│
└── chronicles/
    ├── <chronicle-id>/
    │   ├── project.db     This Chronicle's own database
    │   └── sources/       Imported audio tracks
    └── ...
```

The workspace database stores application-level information, including:

* Chronicle index
* Task queue
* Tags

Each Chronicle contains its own database and files, holding the content that makes it
large and worth keeping portable:

* Transcript
* Speakers
* Imported audio sources
* Generated content

Tags are shared across the workspace rather than owned by a single Chronicle, so they
live in the workspace database. Add or remove a Chronicle's tags in its details panel, and
narrow the archive to one tag with the tag filter beside the search box. Typing a tag in
different case reuses the existing one, and a tag no Chronicle has any more is deleted.

### Designed for existing storage solutions

Chronicler intentionally stores data as normal files and directories instead of introducing a custom synchronization or backup mechanism.

This allows users to continue using the tools they already trust.

Examples include:

* Dropbox
* OneDrive
* Nextcloud / ownCloud
* Network shares
* NAS storage
* External drives
* Manual backups

Examples:

* Store an entire workspace inside Dropbox to synchronize between machines.
* Archive a workspace to an external drive.
* Share a single Chronicle with someone else using FTP, Nextcloud, or any other file sharing solution.

Because every Chronicle is self-contained, projects can be shared independently without exposing the rest of the workspace.

> **Open a synced workspace on one machine at a time.** Chronicler locks a workspace so a
> second app or server on the same machine cannot open it, but that lock does not travel
> through Dropbox or other sync tools. Two machines working in one synced workspace at once
> can corrupt its databases. Close Chronicler on one machine and let the sync finish before
> opening it on another.

> **Opening a Chronicle upgrades it.** A Chronicle that a newer version of Chronicler has
> opened cannot be opened by an older one, which says so and asks you to update. Keep
> everyone sharing Chronicles on the same release.

## Background processing

Long-running operations are represented as persistent tasks.

Tasks belong to a Chronicle, survive application restarts, and are executed by a
background worker loop. They carry a task type and a JSON payload holding
task-specific configuration. A running transcription reports its progress and can be
cancelled.

| Task type    | What it does                                                        |
| ------------ | ------------------------------------------------------------------- |
| `IMPORT`     | Parses a formatted text transcript into a Chronicle                 |
| `NORMALIZE`  | Evens out the loudness of an audio track before transcription       |
| `TRANSCRIBE` | Transcribes one imported audio track with faster-whisper            |
| `CLEAN`      | Re-runs the transcript cleaner over a Chronicle's existing lines     |
| `SUMMARIZE`  | Summarizes a transcript with a local or remote language model       |

Recording is not a task: it runs in the app, on the machine with the microphone. Exports
are not tasks either. Plain text, subtitles, HTML, PDF and a portable Chronicle archive
are service calls that return the document. See [docs/tasks.md](docs/tasks.md).

## Processing pipeline

A Chronicle can move through several processing stages.

Not every Chronicle requires every stage.

```text
Import
    │
Pre-processing
    │
Transcription
    │
Post-processing
    │
Editing
    │
Export
```

Example workflows:

**Audio**

```text
Audio
    │
Import
    │
Normalize
    │
Transcribe
    │
Speaker identification
    │
Cleanup
    │
Export
```

**Formatted text**

```text
Import
    │
Chronicle
    │
Export
```

## Search

The archive search box finds Chronicles by title, description and tags, and by what was
said in them: under *Said in*, each Chronicle whose transcript has a line containing
every word typed, with those lines. Inside a Chronicle, *Find in transcript* shows only
the matching lines. Matching ignores case and accents, and the last word matches as you
type it. See [docs/search.md](docs/search.md).

## Documentation

The README provides a general overview.

More detailed documentation is available in:

* **[ARCHITECTURE.md](ARCHITECTURE.md)** – service architecture, storage model, task system, deployment modes, and extension points.
* **[HOWTO.md](HOWTO.md)** – practical guides for configuring providers, remote servers, GPU support, backups, and future integrations.
* **[CHANGELOG.md](CHANGELOG.md)** – what has landed.
* **[ROADMAP.md](ROADMAP.md)** – where Chronicler goes next, and the [tickets](tickets/README.md) for open work.

## Technology stack

| Component  | Technology                    |
| ---------- | ----------------------------- |
| Language   | Python 3.12+                  |
| UI         | Flet                          |
| Database   | SQLite (via aiosqlite)        |
| ORM        | SQLAlchemy 2 (async)          |
| Migrations | Alembic                       |
| Models     | Pydantic 2                    |
| API        | FastAPI                       |
| ASGI       | Uvicorn                       |
| HTTP client| httpx                         |
| Transcription | faster-whisper (optional extra) |
| Build      | Hatchling                     |
| Lint/types | Ruff, mypy                    |
| Tests      | pytest, pytest-asyncio, pytest-cov |
| CI/CD      | GitHub Actions                |

The release workflow publishes a standalone build for Linux (`Chronicler`) and Windows
(`Chronicler.exe`, and `Chronicler-cli.exe` for the terminal). Transcription,
normalization, recording and the server are components. Install the ones you want in the app,
under **Settings > Optional components**, where you can also remove them. For a server, or
without a window, there is a
command:

```bash
./Chronicler components install transcription normalization server
./Chronicler components remove normalization
```

On Windows use `Chronicler-cli.exe` instead of `./Chronicler`. On Linux, recording also
needs PortAudio from the system: `sudo apt install libportaudio2`. See
[docs/runtime-build.md](docs/runtime-build.md), also for building one locally and for
cutting a release.

Deleting the downloaded file leaves other files behind. See
[Uninstalling](HOWTO.md#uninstalling).

The release number lives in `chronicler/__init__.py` and nowhere else — Hatchling reads it
from there, so a version bump is that one line.

## Development

### Install

```bash
git clone git@github.com:svanschooten/Chronicler.git
```

```bash
python -m venv .venv && source .venv/bin/activate
```

```bash
pip install -e ".[dev,server]"
```

Optional extras, each absent by default and imported lazily:

| Extra | Provides | Needed for |
| ----- | -------- | ---------- |
| `server` | FastAPI, Uvicorn | Running as a server |
| `transcription` | faster-whisper | `TRANSCRIBE` tasks |
| `normalization` | PyAV | `NORMALIZE` tasks (already present with `transcription`) |
| `llm` | llama-cpp-python | Running a local `.gguf`; not needed for a model server |
| `recording` | sounddevice | Recording a source in the app |

```bash
pip install -e ".[dev,server,transcription,normalization]"
```

The faster-whisper model is downloaded lazily on the first real transcription, not at
startup.

### Run

The startup mode depends on how you launch the application and your configuration.

#### Desktop Application (Full Stack or Thin Client)

```bash
python -m chronicler desktop
```

or simply:

```bash
python -m chronicler
```

* If a local workspace is configured → **Full Stack**
* If a remote server is configured → **Thin Client**

#### Server

```bash
python -m chronicler server
```

The server exposes the generated HTTP API and runs the background worker loop on the
same event loop, so tasks queued by any client are actually executed.

### Command Line Options

Chronicler supports several command-line options:

```bash
python -m chronicler [mode] [-v|--verbose] [--config PATH] [--help]
```

- `mode`: The run mode. One of `desktop` or `server`.
- `-v`, `--verbose`: Enable debug logging (sets log level to DEBUG).
- `--config PATH`: Read *and write* configuration at `PATH` instead of the default
  location. Use it to run an isolated instance, or to keep several workspaces on one
  machine. Equivalent to exporting `CHRONICLER_CONFIG_FILE`.
- `--help`: Show the help message.

### Quality checks

The four checks CI's main job runs, in the order it runs them:

```bash
ruff check chronicler tests
```

```bash
ruff format --check chronicler tests
```

```bash
mypy chronicler tests
```

```bash
pytest --cov=chronicler --cov-report=term --cov-fail-under=80
```

All four are blocking gates with no per-module exemptions — if you need to
suppress something, prefer a narrow `# type: ignore[code]` with a comment explaining why
over widening the configuration.

CI also runs the tests with every extra installed from the runtime locks, imports each
component on its own, and checks that the locks still match `pyproject.toml`. After
changing dependencies, regenerate the locks (needs `uv`):

```bash
python scripts/runtime/locks.py
```

See [docs/runtime-build.md](docs/runtime-build.md#locks).

### Test layout

`tests/chronicler/` mirrors the package tree module for module, so the tests for
`chronicler/core/processing/handlers/importing.py` live in
`tests/chronicler/core/processing/handlers/test_importing.py`. The directories are real
packages (`__init__.py`) because the mirrored layout repeats module names.

Shared fixtures:

| Fixture | Defined in | Purpose |
| ------- | ---------- | ------- |
| `async_session` | `tests/conftest.py` | An in-memory workspace database session |
| `mock_flet_app` | `tests/conftest.py` | Autouse; stops anything from opening a real window |
| `attach_page` | `tests/chronicler/desktop/conftest.py` | Gives a Flet control a stand-in `page`, since `Control.page` is a read-only property that raises when unattached |

`tests/paths.py` holds repo-relative paths for fixture files, and
`tests/chronicler/desktop/controls.py` has helpers for asserting against a built Flet
control tree.

Views are tested by building them and inspecting the controls they produced; nothing
renders. Logic worth testing without a page attached is deliberately kept out of the
views — `ImportCoordinator` is the clearest example.

## Future goals

### Near future

* Speaker diarization
* Audio playback synchronization
* Additional import and export formats

### Future

* Additional transcription providers
* AI analysis beyond summaries
* Semantic search
* Remote collaboration
* Additional client applications
* External integrations

## License

Chronicler is licensed under the terms described in the [LICENSE](LICENSE) file.
