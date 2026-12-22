# Chronicler How-To Guides

This document provides practical guides for configuring and running Chronicler in various modes.

## Setting Up Chronicler

When you run Chronicler for the first time without a configuration file, a configuration wizard will start automatically. Which one you get depends on how you started it:

- **Desktop** (`python -m chronicler`, or double-clicking the packaged app) shows the setup wizard **in the window**. It covers the two modes a desktop window runs in — Full Stack and Thin Client — and asks for your language first, so the rest of the wizard is in it.
- **Server** (`python -m chronicler server`) is set up with flags or environment variables, so it can start under Docker or systemd. In a terminal it asks for a missing workspace.

The packaged desktop build is windowless and has no console to read from, which is why desktop setup happens on screen. To run a server from a release, first run `./Chronicler components install server`, then `./Chronicler server`. On Windows, use `Chronicler-cli.exe` for both.

### Running as Full Stack (Local)

1. Choose your language, then pick **Full Stack**.
2. Choose the folder where you want to store your workspace (default: `~/Documents/Chronicler`). **Browse** opens a native folder picker.
3. Accept the generated API key, replace it with your own, or **Skip** it if nothing else needs to reach this machine.
4. Chronicler opens straight into the app.
5. To transcribe, normalize or record audio, open **Settings** and click **Install** under **Optional components**. A new component works right away, without a restart. With **Install without asking** on, the buttons install what they need themselves. **Remove** takes a component away again at the next start. On Linux, recording also needs PortAudio from the system; Settings shows the command when it is missing.

### Running as a Server

Pass the setup as flags, or as environment variables for a container or service:

```bash
python -m chronicler server --workspace /srv/chronicler --api-key "$KEY"
CHRONICLER_WORKSPACE_PATH=/srv/chronicler CHRONICLER_API_KEY="$KEY" python -m chronicler server
```

1. The workspace is required. In a terminal, leaving it out asks for it; without one, the server exits and names the flag.
2. The API key is required by any Thin Client connecting to this server. Leave it out and one is generated and printed once.
3. Values from flags are saved; values from the environment are used but not written to the file.

The server listens on all interfaces over plain HTTP, so the key travels unencrypted. That
is fine on a network you trust. Anywhere else, bind it to loopback with
`--host 127.0.0.1` and put a TLS reverse proxy or a tunnel in front of it. See
[docs/security.md](docs/security.md#transport).

### Running as a Thin Client

1. Ensure you have a Chronicler Server running and you have its URL and API key.
2. Start Chronicler and pick **Thin Client** in the wizard.
3. Enter the Server URL (e.g., `http://192.168.1.10:8000`).
4. Enter the API key from the server. It must match the server's key, so it cannot be generated here — both fields are required.

---

## Configuration File Locations

Chronicler looks for configuration in the following locations:

1. `~/.chronicler_config.yaml` (Recommended)
2. OS-specific configuration directory (e.g., `~/.config/Chronicler/settings.yaml` on Linux).

You can manually edit these files to change your settings.

### Using a specific config file

To bypass that search entirely:

```bash
python -m chronicler --config /path/to/custom.yaml
```

`CHRONICLER_CONFIG_FILE=/path/to/custom.yaml` does the same thing, and is inherited by
subprocesses. Settings changed in the app are saved back to that file, and the wizard
writes there too — so `--config` gives you a fully self-contained instance.

Use it to keep more than one workspace on a machine (a work archive and a D&D archive, say)
without either one's settings overwriting the other's, or to run a throwaway instance
against a scratch workspace.

A config file named with `--config` that doesn't exist yet is treated as "no configuration"
rather than falling back to your normal one, so the wizard will run and create it. That is
deliberate: silently loading your real config would defeat the point of asking for a
specific file.

Individual settings can also be overridden by environment variables using the
`CHRONICLER_` prefix — `CHRONICLER_WORKSPACE_PATH`, `CHRONICLER_API_KEY` and so on. These
take precedence over the config file.

### Example `settings.yaml`

```yaml
workspace_path: /home/user/ChroniclerWorkspace
api_key: some-secret-key
server_url: null
app_name: Chronicler
mode: full_stack
dark_mode: true
```

`mode` is one of `full_stack`, `thin_client` or `server`, and is written by the wizard or by server setup.
The older spellings `desktop:full_stack` and `desktop:thin_client` still load. A config saved before `mode` existed still works — the
mode is inferred from whether a workspace path or a server URL is present.

Chronicler validates the configuration against the mode it is starting in. If you
hand-edit this file into an inconsistent state, the desktop wizard asks about the specific
gap, and the server names the flag that fills it.

---

## Enabling Optional Features

Five features need extra dependencies, so a default install stays small. Install the
ones you use, for example:

```bash
pip install -e ".[server,transcription]"
```

| Extra | Needed for |
| ----- | ---------- |
| `server` | `python -m chronicler server` (FastAPI, Uvicorn, multipart upload support) |
| `transcription` | `TRANSCRIBE` tasks (faster-whisper) |
| `normalization` | `NORMALIZE` tasks (PyAV and numpy; already present with `transcription`) |
| `llm` | Summaries with a local `.gguf` model (llama-cpp-python); not needed for a model server |
| `recording` | Recording a source in the app (sounddevice) |

Without an extra, the feature that needs it fails with an explanatory error rather than
crashing, and the desktop offers to install it where it can. The transcription model
itself is downloaded on the first real transcription, not at startup — so expect the
first one to take noticeably longer than later ones. See
[docs/optional-extras.md](docs/optional-extras.md).

---

## Importing a Transcript With a Custom Format

The transcript importer is regex-driven, so most exported formats can be read without
pre-processing. In the Import Transcript dialog:

* **Line Regex** — must match one transcript line, with capture groups for the parts you
  want. The default (`^([\w .'-]+?)\s*:(.*)$`) handles `Alice: hello`, including
  non-ASCII names like `Jürgen`. Lines before the first speaker are dropped and logged.
  Names may contain `.`, `'` and `-`, so a wrapped line like `Step 1. Do this: now`
  starts a new turn; use a custom pattern if your text wraps that way.
* **Speaker Group Index** / **Text Group Index** — which capture groups hold the speaker
  and the text.
* **Timestamp Group Index** — optional. Set it if your format carries a timestamp, e.g.
  group `1` for `^\[(\d\d:\d\d:\d\d)\] ([A-Za-z]+):\s*(.*)$` with speaker `2` and text
  `3`. Leave it blank and lines get sequential synthetic positions instead, which is why
  a text-imported Chronicle shows no duration.

Timestamps are accepted as `HH:MM:SS`, `MM:SS`, and with a fractional-seconds suffix.

Patterns are checked for catastrophic-backtracking shapes before a task is created, so a
pattern like `(a+)+$` is rejected up front rather than hanging a worker. Note this is a
static shape check, not a CPU-time limit.

### Importing a second transcript

Importing into a Chronicle that already has a transcript asks whether to **overwrite** or
**append**. Appending shifts the new file's line positions past the existing ones, so
ordering is preserved.

---

## Transcribing Audio

Importing audio and transcribing it are separate steps.

1. **Import Audio** (header menu, or a Chronicle card's import menu) stores the file in
   that Chronicle's `sources/` directory under its original name. Nothing is transcribed
   yet.
2. Open the Chronicle and use the **Sources** panel in the right-hand column. Each track
   has a transcribe button, which asks which speaker the track belongs to.

One audio source is treated as one speaker's track — there is no diarization yet.
Transcribing a track replaces only that speaker's existing lines, so other speakers'
already-transcribed tracks survive. Existing speaker names are offered as a hint; typing
one exactly reuses that speaker instead of creating a near-duplicate.

Because each track is assumed to be time-aligned with the others (as separate tracks from
one recording session are), segment timestamps are used as-is and the combined transcript
interleaves speakers correctly when sorted.

---

## Sharing or Relocating a Chronicle

Every Chronicle is a self-contained directory, so moving one is a filesystem operation:

* **Copy or archive** `chronicles/<chronicle-id>/` and it takes its transcript, speakers
  and audio sources with it. It will be migrated to the current schema the first time it
  is opened.
* **Link an existing Chronicle** with **Import → Link External Chronicle** and pick its
  `project.db`. Chronicler records the path rather than copying the file, and the
  Chronicle is titled after its containing directory.

A linked Chronicle's data stays where you put it — deleting it from Chronicler removes
the workspace's record of it and never touches the external file. Deleting a normal
Chronicle *does* remove its directory.

---

## Backing Up

There is nothing Chronicler-specific to do: copy the workspace directory. It contains
`chronicler.db` (the Chronicle index, task queue and tags) plus one directory per
Chronicle, and no absolute paths except in linked-Chronicle records.

`imports/` is scratch space — a staging area for files on their way in — and does not
need backing up.
