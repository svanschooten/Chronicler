# Contributing

How to run Chronicler from source and work on it. To only use it, see the
[README](README.md).

## Install from source

You need Python 3.12 or newer.

```bash
git clone https://github.com/svanschooten/Chronicler.git
cd Chronicler
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev,server]"
```

`dev` holds the test and check tools. The other extras add features and are imported only
when used; [HOWTO.md](HOWTO.md#enabling-optional-features) lists them.

## Run

```bash
python -m chronicler           # the desktop app
python -m chronicler server    # a server
```

See [Command line](HOWTO.md#command-line) for the options. `--config PATH` keeps a test
instance apart from your own settings and workspace.

## Checks and tests

Run Ruff (lint and format), mypy and pytest before you push. The commands are in
[docs/testing.md](docs/testing.md#gates), which also describes the test layout, the shared
fixtures and the rendered UI tests.

## Locks

Releases install their components from hash-pinned locks, and CI fails when they no longer
match `pyproject.toml`. After you change dependencies, regenerate them (needs `uv`):

```bash
python scripts/runtime/locks.py
```

See [docs/runtime-build.md](docs/runtime-build.md#locks), also to
[build a release locally](docs/runtime-build.md#building-locally).

## Version number

The version is written only in `chronicler/__init__.py`; Hatchling reads it from there. See
[Releasing](docs/runtime-build.md#releasing).

## Built with

| Component | Technology |
| --------- | ---------- |
| Language | Python 3.12+ |
| UI | Flet |
| Database | SQLite (via aiosqlite), SQLAlchemy 2 (async), Alembic migrations |
| Models | Pydantic 2 |
| Server and client | FastAPI, Uvicorn, httpx |
| Transcription | faster-whisper (optional) |
| Build | Hatchling, PyApp |
| Checks and CI | Ruff, mypy, pytest, GitHub Actions |

## Where to look

- [tickets/README.md](tickets/README.md): the open work, its order and how to claim it
- [ARCHITECTURE.md](ARCHITECTURE.md): the design at a high level
- [docs/](docs/README.md): how each part works and why
