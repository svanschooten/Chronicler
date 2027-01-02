# Chronicler How-To Guides

This document provides practical guides for configuring and running Chronicler in various modes.

## Setting Up Chronicler

When you run Chronicler for the first time without a configuration file, a configuration wizard will start automatically. Which one you get depends on how you started it:

- **Desktop** (`python -m chronicler`, or double-clicking the packaged app) shows the setup wizard **in the window**. It covers the two modes a desktop window runs in — Full Stack and Thin Client — and asks for your language first, so the rest of the wizard is in it.
- **Server** (`python -m chronicler server`) is set up with flags or environment variables, so it can start under Docker or systemd. In a terminal it asks for a missing workspace.

The packaged desktop build is windowless and has no console to read from, which is why desktop setup happens on screen. To run a server from a release, first run `./Chronicler components install server`, then `./Chronicler server`. On Windows, use `Chronicler-cli.exe` for both. The commands below are written for a source install: with a release, put `./Chronicler` (on Windows `Chronicler-cli.exe`) where they say `python -m chronicler`.

### Running as Full Stack (Local)

1. Choose your language, then pick **Full Stack**.
2. Choose the folder where you want to store your workspace (default: `~/Documents/Chronicler`). **Browse** opens a native folder picker.
3. Accept the generated API key, replace it with your own, or **Skip** it if nothing else needs to reach this machine.
4. Chronicler opens straight into the app.
5. To transcribe, normalize or record audio, open **Settings** and click **Install** under **Optional components**. A new component works right away, without a restart. With **Install without asking** on, the buttons install what they need themselves. **Remove** takes a component away again at the next start. On Linux, recording also needs PortAudio from the system; Settings shows the command when it is missing.

### Sharing your workspace with another computer

This needs no terminal. Both computers have to be on the same network and run the same version of Chronicler.

1. On the computer with the chronicles, open **Settings** and turn on **Share this workspace** under **Connection**. The first time, it offers to install the **Server** component.
2. Windows may ask whether Chronicler, or Python, may use the network. Allow it for **private networks**.
3. On the other computer, open **Settings**, click **Change** under **Connection** and choose **Thin Client**.
4. Enter the **Server address** and **API key** that the first computer shows. The buttons beside them copy them.

Sharing works as long as Chronicler is open on the first computer; it may be minimized. If you close it, it asks first, and shares again the next time you open it. **New key** disconnects every other computer.

To share again after a restart of the computer without opening Chronicler yourself, turn on **Start with Windows**, under the same **Connection**. It opens Chronicler minimized when you sign in. After you moved or updated `Chronicler.exe`, open it once yourself.

If the other computer cannot connect:

- Pick another address when there are several: a VPN, WSL or Hyper-V has its own.
- Check that Windows treats the network as a private one, and that the firewall allows Chronicler or Python.

The connection is not encrypted, so only do this on a network you trust.

### Running as a Server

For a computer without a screen. On one with a screen, sharing from the app is easier.


Pass the setup as flags, or as environment variables for a container or service:

```bash
python -m chronicler server --workspace /srv/chronicler --api-key "$KEY"
CHRONICLER_WORKSPACE_PATH=/srv/chronicler CHRONICLER_API_KEY="$KEY" python -m chronicler server
```

1. The workspace is required. In a terminal, leaving it out asks for it; without one, the server exits and names the flag.
2. The API key is required by any Thin Client connecting to this server. Leave it out and one is generated and printed once.
3. Values from flags are saved; values from the environment are used but not written to the file.
4. It listens on port 8000, or the one given with `--port`.

The server listens on all interfaces over plain HTTP, so the key travels unencrypted. That
is fine on a network you trust. Anywhere else, bind it to loopback with
`--host 127.0.0.1` and put a TLS reverse proxy or a tunnel in front of it. See
[docs/security.md](docs/security.md#transport).

### Running as a Thin Client

1. Have the address and API key ready. A computer that shares its workspace shows both in **Settings**.
2. Start Chronicler and pick **Thin Client** in the wizard.
3. Enter the Server URL (e.g., `http://192.168.1.10:8000`).
4. Enter the API key from the server. It must match the server's key, so it cannot be generated here — both fields are required.

### Switching between Full Stack and Thin Client

1. Open **Settings** and click **Change** under **Connection**.
2. Pick the other mode. What you filled in before is still there.
3. Click **Finish**. Chronicler tries the new connection first, and keeps the old one if it does not work.

Your chronicles are not moved: they stay on the computer where they were made. If the server cannot be reached when Chronicler starts, use **Try again** or **Change connection** on that screen.

---

## Configuration File Locations

Settings are kept apart from your Chronicles. Chronicler reads the first of these that
exists:

1. `.chronicler_config.yaml` in your home directory.
2. `settings.yaml` in the system's configuration directory: `~/.config/Chronicler/` on Linux,
   `%LOCALAPPDATA%\Chronicler\Chronicler\` on Windows.
3. `settings.json` in that same directory, from old versions.

Changes are saved to `.chronicler_config.yaml` if it exists, and otherwise to `settings.yaml`.
You can edit these files by hand.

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
server_api_key: null
app_name: Chronicler
mode: full_stack
dark_mode: true
```

`api_key` is the key this computer asks of others; `server_api_key` is the key of the server in `server_url`.

`mode` is one of `full_stack`, `thin_client` or `server`, and is written by the wizard or by server setup.
The older spellings `desktop:full_stack` and `desktop:thin_client` still load. A config saved before `mode` existed still works — the
mode is inferred from whether a workspace path or a server URL is present.

Chronicler checks the configuration against the mode it is starting in. If something the
mode needs is missing, the desktop shows the setup wizard again, filled in with what it has,
and the server asks for the workspace or names the flag that fills the gap.

---

## Command Line

```bash
python -m chronicler [desktop|server] [options]
```

The mode is `desktop` when you leave it out. The desktop starts as Full Stack or Thin Client,
depending on the configuration.

| Option | What it does |
| ------ | ------------ |
| `-h`, `--help` | Show the help message |
| `-v`, `--verbose` | Log debug messages |
| `--config PATH` | Read and write the configuration at `PATH`; see [Using a specific config file](#using-a-specific-config-file) |
| `--host HOST` | Server only: the address to listen on (default `0.0.0.0`) |
| `--port PORT` | Server only: the port to listen on (default `8000`) |
| `--workspace PATH` | Server only: the workspace folder; saved to the configuration |
| `--api-key KEY` | Server only: the key Thin Clients must send; saved to the configuration |

---

## Enabling Optional Features

Some features need extra packages, so that the basic app stays small. Without them, the
button for the feature is greyed out and its tooltip says what is missing.

**A release** installs them as *components*: under **Settings > Optional components**, where
you can also remove them. For a server, or without a window, use the command line:

```bash
./Chronicler components install transcription normalization server
./Chronicler components remove normalization
./Chronicler components where
```

On Windows use `Chronicler-cli.exe` instead of `./Chronicler`. The components are
`transcription`, `normalization`, `recording` and `server`.

**A source install** uses pip extras, for example:

```bash
pip install -e ".[server,transcription]"
```

| Extra | Needed for |
| ----- | ---------- |
| `server` | Running as a server (FastAPI, Uvicorn, multipart upload support) |
| `transcription` | `TRANSCRIBE` tasks (faster-whisper) |
| `normalization` | `NORMALIZE` tasks (PyAV and numpy; already present with `transcription`) |
| `llm` | Summaries with a local `.gguf` model (llama-cpp-python); not needed for a model server |
| `recording` | Recording a source in the app (sounddevice) |

`llm` is for source installs only. Recording on Linux also needs PortAudio from the system:
`sudo apt install libportaudio2`. The transcription model itself is downloaded on the first
real transcription, not at startup, so expect the first one to take noticeably longer than
later ones. See [docs/optional-extras.md](docs/optional-extras.md).

---

## Importing a Transcript With a Custom Format

The transcript importer is regex-driven, so most exported formats can be read without
pre-processing. In the Import Transcript dialog:

* **Line pattern** — must match one transcript line, with capture groups for the parts you
  want. The dialog fills in `^([\w .'-]+?)\s*:(.*)$`, which handles `Alice: hello`, including
  names like `Jürgen`. A line that does not match continues the turn above it, and lines
  before the first speaker are dropped and logged. Names may contain `.`, `'` and `-`, so a
  wrapped line like `Step 1. Do this: now` starts a new turn; use your own pattern if your
  text wraps that way.
* **Speaker group index** / **Text group index** — which capture groups hold the speaker
  and the text.
* **Timestamp group index** — optional. Set it if your format carries a timestamp, e.g.
  group `1` for `^\[(\d\d:\d\d:\d\d)\] ([A-Za-z]+):\s*(.*)$` with speaker `2` and text
  `3`. Leave it blank and lines only get their order, so the transcript cannot be exported
  as subtitles.

Timestamps are accepted as `HH:MM:SS` or `MM:SS`, also with a fraction of a second. An
import does not set the Chronicle's duration; you can type it with **Edit chronicle**.

A pattern that is not valid, or longer than 500 characters, is refused. A pattern that takes
more than 5 seconds on one line, or 60 seconds over the whole file, makes the import task
fail. See [docs/security.md](docs/security.md#regex-safety).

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
Transcribing a track again replaces only that track's lines, so other tracks survive, also
those of the same speaker. Existing speaker names are offered; typing one, in any
capitalisation, reuses that speaker instead of creating a near-duplicate.

Silence is skipped, which prevents invented text. If very quiet speech is missing
from a track, turn off **Skip silence** in the transcribe dialog and transcribe it again. If no
speech is found at all, the lines the track already had are kept.

Tracks are assumed to start at the same moment, as separate tracks of one recording do. If one
started later, enter how many seconds later under **Start offset** in the transcribe dialog.
The combined transcript then has the speakers in the right order.

---

## Sharing or Relocating a Chronicle

Chronicler stores plain files and folders and has no sync or backup of its own, so use what
you already trust: Dropbox, OneDrive, Nextcloud or ownCloud, a network share, a NAS, an
external drive or manual copies. A whole workspace can live in a synced folder, but read the
[warnings in the README](README.md#before-you-share-a-workspace) first.

Every Chronicle is a self-contained directory, so you can share one without the rest of the
workspace:

* **Export** it as a **Chronicle archive (.zip)**, also while Chronicler is open. Audio is left
  out unless you tick **Include the audio sources**. Whoever gets it unpacks it and links the
  `project.db` inside, as described below. The title comes from the folder name. The
  description, kind and tags are only in `chronicle.json`, which Chronicler does not read yet.
* **Copy or archive** `chronicles/<chronicle-id>/`, with Chronicler closed, and it takes its transcript, speakers
  and audio sources with it. It will be migrated to the current schema the first time it
  is opened.
* **Link an existing Chronicle** with **Import → Link External Chronicle** and pick its
  `project.db`. Chronicler records the path rather than copying the file, and the
  Chronicle is titled after its containing directory. A Thin Client does not offer this.

A linked Chronicle's data stays where you put it — deleting it from Chronicler removes
the workspace's record of it and never touches the external file. Deleting a normal
Chronicle *does* remove its directory.

---

## Backing Up

Close Chronicler, and any server that uses the workspace, then copy the workspace directory. It contains
`chronicler.db` (the Chronicle index, task queue and tags) plus one directory per
Chronicle, and no absolute paths except in linked-Chronicle records.

`imports/` is scratch space — a staging area for files on their way in — and does not
need backing up.

---

## Uninstalling

Deleting the Chronicler file is not enough: it leaves hundreds of MB behind. The steps
below remove them. Do them in this order.

On Windows, paste a path into the address bar of File Explorer and press Enter. If Windows
says it cannot find the folder, there is nothing to remove there. On Linux, run the commands
in a terminal. "No such file or directory" means the same.

### Before you start

1. Open **Settings** and write down the folder under **Local workspace**. That is your
   workspace, where your Chronicles are. Uninstalling does not remove it. For a server, it is
   the `--workspace` it is started with, or `workspace_path` in its settings file. A thin
   client has none: the Chronicles are on the server. Each `--config` file can have its own.
2. If the workspace is inside `AppData`, `.local`, `.config`, `.cache` or a source clone,
   **stop and move it somewhere else first**, or these steps may delete it.
3. On Windows, turn off **Start with Windows** in **Settings**, if it is on.
4. Close Chronicler, and stop any Chronicler server (Ctrl+C in its terminal).

If you have set `XDG_DATA_HOME`, `XDG_CACHE_HOME`, `XDG_CONFIG_HOME` or `HF_HOME`, look in
those places instead of the ones named below.

### Remove the app

The `pyapp` folders are shared with other programs. Delete only what is named here, never
the whole `pyapp` folder.

**1. The copies of the downloaded app.** First see which are Chronicler's. Each folder name
is a long number.

* Windows: open `%LOCALAPPDATA%\pyapp\data\chronicler` and write down the folder names.
  Then open `%LOCALAPPDATA%\pyapp\cache\distributions` and delete the files with those names.
  In `%LOCALAPPDATA%\pyapp\cache\locks`, delete the files whose name starts with
  `installation-chronicler-`.
* Linux: list the numbers, then remove each one, putting it in place of `NUMBER`:

  ```bash
  ls ~/.local/share/pyapp/chronicler
  rm ~/.cache/pyapp/distributions/NUMBER
  rm ~/.cache/pyapp/locks/installation-chronicler-*
  ```

**2. The unpacked app.**

* Windows: open `%LOCALAPPDATA%\pyapp\data` and delete the folder `chronicler`.
* Linux:

  ```bash
  rm -r ~/.local/share/pyapp/chronicler
  ```

**3. The components.**

* Windows: open `%LOCALAPPDATA%\Chronicler` and delete the folder `components`.
* Linux:

  ```bash
  rm -r ~/.local/share/Chronicler/components
  rmdir ~/.local/share/Chronicler
  ```

**4. The program itself.** Delete the file you downloaded: `Chronicler.exe` and
`Chronicler-cli.exe` on Windows, `Chronicler` on Linux. Delete any shortcuts you made.

If you deleted it while **Start with Windows** was still on, Windows keeps an entry that no
longer does anything. This removes it, in a Command Prompt:

```bat
reg delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v Chronicler /f
```

### Settings (optional)

Keep these if you may install Chronicler again. They hold your **API key**, and keys for
model servers you added, so delete them before you give the machine to someone else.

* Windows: open `%LOCALAPPDATA%\Chronicler\Chronicler` and delete `settings.yaml`,
  `settings.yaml.bak` and `settings.json`, if they are there. (This is not the `Chronicler`
  folder in Documents, which holds your Chronicles.) Delete this folder, and the one above
  it, only if they are empty. Then open `%USERPROFILE%` and delete `.chronicler_config.yaml`
  and `.chronicler_config.yaml.bak`, if they are there.
* Linux (`rmdir` removes the folder only if it is empty):

  ```bash
  rm -f ~/.config/Chronicler/settings.yaml ~/.config/Chronicler/settings.yaml.bak
  rm -f ~/.config/Chronicler/settings.json
  rmdir ~/.config/Chronicler
  rm -f ~/.chronicler_config.yaml ~/.chronicler_config.yaml.bak
  ```

If you used `--config` or `CHRONICLER_CONFIG_FILE`, delete that file too, and the file beside it
with the same name plus `.bak`, if it is there. It can hold the same keys.

### Downloaded models and packages (optional)

These folders are shared with other programs.

**Whisper models** are used for transcription. Delete only the folders that start with
`models--` and have `faster-whisper` in their name. Another program that transcribes may use
the same ones, and would then download them again.

* Windows: open `%USERPROFILE%\.cache\huggingface\hub` and delete those folders.
* Linux: list them, then remove each one by its full name:

  ```bash
  ls ~/.cache/huggingface/hub
  rm -r ~/.cache/huggingface/hub/models--Systran--faster-whisper-base
  ```

**pip's cache** keeps a copy of the packages that components were installed from. It is safe
to delete: Python programs download what they need again. If you use Python yourself, you
may want to keep it.

* Windows: open `%LOCALAPPDATA%\pip` and delete the folder `cache`.
* Linux:

  ```bash
  rm -r ~/.cache/pip
  ```

### Your Chronicles

> **Warning: the workspace holds every Chronicle, with its transcripts and recordings.
> Deleting them cannot be undone.** You do not need to delete them to uninstall Chronicler.

If you are sure you no longer want any of it, [copy what you want to keep](#backing-up).
The workspace may be a folder that holds other files too, such as Documents, so **delete
only what Chronicler put there**, not the whole folder:

* the folders `chronicles`, `imports` and `exports`
* the files `chronicler.db` and `.chronicler.lock`, and `chronicler.db-journal` if it is there

Then delete the workspace folder itself, only if it is now empty. Linked Chronicles are in
their own folders and stay where they are, unless you put one inside the folders above. If
you keep files of your own in folders with those names, move them out first.

On Linux, put your workspace in place of `/path/to/workspace`:

```bash
cd "/path/to/workspace" && rm -rf chronicles imports exports chronicler.db chronicler.db-journal .chronicler.lock
cd ~ && rmdir "/path/to/workspace"
```

`rmdir` says "Directory not empty" when other files are left, and leaves them alone.

### A source install

There are no `pyapp` or `components` folders. Delete the clone and its virtual environment,
after checking that your workspace is not inside them. Then follow the steps for settings,
models and your Chronicles above. The window program that Flet downloaded is in `.flet` in
your home folder; other Flet programs use that folder too.
