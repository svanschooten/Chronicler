# The embedded-runtime build

`scripts/runtime/`, `.github/workflows/release-workflow.yml`

The release format for Linux and Windows. Instead of freezing everything into one binary, a
[PyApp](https://github.com/ofek/pyapp) launcher embeds a small, real Python installation
with only the base dependencies. Transcription, normalisation, recording and the server are
**components**: downloaded later, from PyPI, pinned by hash to exactly what this build was
tested with.

| Release asset | For |
| ------------- | --- |
| `Chronicler` | Linux: the desktop, `server` and `components` |
| `Chronicler.exe` | Windows: the desktop, without a console window |
| `Chronicler-cli.exe` | Windows: `server` and `components`, from a terminal |

The binary is about 59 MB on Linux. It unpacks once (~1.4 s) and then starts in ~0.05 s.

## The PyInstaller build it replaced

Up to 1.2.3 a release also held a PyInstaller build, under the names `Chronicler` and
`Chronicler.exe`; this one was called `Chronicler-modular`. It is gone since ticket 059.
Coming from it:

* Transcription, normalisation, recording and the server were inside it. Now they are
  [installed once](#components).
* On Linux it carried PortAudio. Now recording needs the system's own: `libportaudio2`.
* On Windows, `Chronicler.exe server` borrowed the terminal it was started from. Now
  `Chronicler-cli.exe server` does that job.

Loading packages into a PyInstaller build was considered and rejected. A frozen app only
contains the standard-library modules its analysis found, its own bundled modules shadow
anything added later, and a package built against a different interpreter fails in ways
that only show on a user's machine. PyInstaller's maintainers advise against it for exactly
these reasons. A standalone CPython is a normal interpreter, so none of that applies.

## What goes into the binary

`scripts/runtime/build.py`, in order:

1. The [python-build-standalone](https://github.com/astral-sh/python-build-standalone)
   CPython for the platform, `install_only_stripped`.
2. The base dependencies from `scripts/runtime/locks/<platform>/base.lock`, installed with
   `--require-hashes --no-deps --only-binary :all:`. No resolver runs and no build script
   executes.
3. The Chronicler wheel.
4. The Flet desktop client, so the first launch never downloads one. On Linux it is the
   `debian10` client, the lowest glibc Flet builds for, matching the `manylinux_2_28`
   wheels. `desktop.main.packaged_flet_client()` finds it under `sys.prefix/share`.
5. The component locks, under `share/chronicler/locks` - which is also how
   `extras.is_embedded_runtime()` recognises this build.
6. `scripts/runtime/launcher.py`, installed as the `chronicler_launcher` entry point.

Then it is trimmed (Tcl/Tk, IDLE, headers, and on Linux `libpython.so`, a duplicate of the
statically linked interpreter), archived as `tar.zst` at level 19 and compiled into the
launcher with `cargo`. Every download is pinned by URL and sha256 in
`scripts/runtime/pins.py`; a mismatch stops the build.

PyApp runs with `PYAPP_FULL_ISOLATION` and `PYAPP_SKIP_INSTALL`: the embedded runtime is
unpacked as-is and nothing is installed on first launch, which is what makes it work
offline.

## Locks

`scripts/runtime/locks.py` resolves everything together first, so a package shared by the
base and a component - or two components - gets one version everywhere. The base is then
locked against those versions, and each component lock holds only what the base does not
already provide.

```bash
python scripts/runtime/locks.py            # after a pyproject.toml change; keeps existing pins
python scripts/runtime/locks.py --upgrade  # move everything to the newest allowed versions
python scripts/runtime/locks.py --upgrade-package av==18.1.1  # move only this one; can be repeated
```

Nothing warns when a locked version is withdrawn from PyPI or gets a security advisory: pip
installs a hash-pinned version even when it is yanked, and Dependabot does not read these
locks. Update just that package then, to the version with the fix, so a fix release does not also change everything else.

The CI job *Runtime Locks Are Current* runs `--check` and fails when the committed locks no
longer match `pyproject.toml`. uv resolves for Windows from Linux, so one runner checks both.

Two more jobs test what the locks install, since the main test job installs no extras:

- *Tests With Every Extra* installs `base.lock` and every component lock, hash-checked and
  with `--no-deps`, into a fresh virtual environment on Linux (with PortAudio) and Windows, and runs the whole suite. It
  fails if a test is skipped with "requires the '…' extra", the reason every extra's skip
  gives through `tests.extras.require_extra` (see [testing.md](testing.md#extras-that-may-not-be-installed)).
- *… Imports On Its Own* installs `base.lock` and one component lock, and imports that
  component's modules with `scripts/import_component.py`. PortAudio failing to find an
  audio server on the runner counts as imported: the library loaded. A combined install hides a component missing a dependency of its
  own, as numpy reached normalization only through transcription (ticket 067).

`llama-cpp-python` is not a component and never will be here: PyPI has no wheels for it, so
a hash-pinned, binary-only install is impossible. Local `.gguf` models stay a source-install
feature; an OpenAI-compatible server such as Ollama needs nothing.

## Components

`chronicler/core/components.py` installs and activates components. The settings page
uses it ([optional-extras.md](optional-extras.md#the-settings-page)), and so does the command
line, a thin layer in `scripts/runtime/launcher.py`:

```bash
./Chronicler components install transcription normalization recording server
./Chronicler components remove server
./Chronicler components where
```

On Windows the same commands go to `Chronicler-cli.exe`.

`server` holds FastAPI, Uvicorn and python-multipart, which server mode
needs. Without it, server mode exits with the command to install it rather than a
traceback.

The command adds to what is installed: after `components install transcription`,
`components install server` leaves both, also after an update that brought newer locks.

Transcription and normalization are separate components, but transcription brings every
package normalization needs. So the packages cannot tell what the user asked for, and
`installed.json` next to the active set does (`components.installed()`). In a release
`extras.is_available()` follows it: with only transcription installed, normalization is not
available. Adding it then changes the record and downloads nothing, because a component that
another one covers is left out of the set.

A set from a version without that record (1.2.4 and earlier), or a record about another set,
is read by the modules each component is for. There transcription counts as having
normalization too.

### Removing

`components remove` and the settings page make a set of the components that are left and make
that the active one. When that fails, the old set stays active. Making it can download
packages again, when pip's own cache no longer has them.

A process that runs keeps the set it started with, since loaded code cannot be unloaded. There
`components.available()` still has the removed component, and it works until the restart.
Installing it again before then uses the old set and downloads nothing, unless there is no set
of exactly these components: after removing two and bringing back one, or after an update with
newer locks.

Transcription and normalization are removed separately. Removing normalization next to
transcription frees no space, because transcription needs the same packages.

### Cleaning up

Every set is a full copy, up to about 400 MB. At startup the launcher runs
`components.clean_up()` in the background. It deletes the sets that are not active, and what an
interrupted install or clean-up left.

- A set that another Chronicler uses stays, such as that of a server on the same machine. Each
  process keeps the `.in-use` file in its set open with a shared lock. On Windows the open file
  is enough: it keeps the folder from being renamed. 1.2.4 does not do this yet, so restart a
  1.2.4 that is still running after an update.
- A set is renamed before it is deleted. A set that is there is used as it is, so an
  interrupted deletion must not leave half of one under its own name.
- Nothing is cleaned up while an install runs.

The set of requested components is installed with pip `--target` into a staging directory
named after a hash of their locks, and only renamed into place when pip succeeded - so a
failed or interrupted install never leaves a half-populated directory behind. An `active`
pointer names the set in use, and the launcher appends it to `sys.path` before Chronicler
starts. Appending, not prepending: the runtime's own packages always win. An install does the
same in the running process, so a new component works without a restart.

One install runs at a time, also between the app and a terminal, since both would use the
same staging directory. A second one fails with a message. `.install.lock` in the
`components` folder is an OS lock, so it goes away with the process that holds it.

Because the directory is keyed by the locks rather than the app version, an update whose
locks did not change reuses what is already installed.

After an update with newer locks the old set stays in use, and `components.outdated()` is true:
installing the same components now would give another set. Settings then shows an **Update**
button, and `components where` the command. Installing or removing anything updates the whole
set too. A process that already uses the old set keeps those versions until it is started again
(`updated_after_restart()`).

Inside this build `extras.can_install()` is False and `missing_message()` names the
component command instead of pip: pip would work, but whatever it installed into the
runtime would be gone after the next update.

## Windows: two launchers

With `PYAPP_IS_GUI` PyApp starts `pythonw.exe` and exits immediately. That is right for a
double-clicked desktop app and wrong for anything whose output matters, so Windows gets
both variants. They are built from the same runtime archive and share one unpacked
installation, so what `Chronicler-cli.exe` installs is there for the desktop too.

PyApp's launcher is a console-subsystem executable even in its GUI mode, so a double-click
still opened a console window next to the app (CI reads the PE header to report this).
`build.py` therefore prepends `#![windows_subsystem = "windows"]` to PyApp's `main.rs` for
the GUI variant - the source is built here anyway, so a one-line patch beats a fork.

Linux needs only the console variant: there is no console window to hide, and the GUI mode
would detach `chronicler server` from the terminal that started it.

## Icon and version info

PyApp has no option for either, so `build.py` writes a resource script on Windows, compiles
it with `rc.exe` and hands the result to the linker:
`cargo rustc --release -- -C link-arg=<chronicler.res>`. Both variants get the icon and a
`VERSIONINFO` block with the product name and the version, without changing PyApp's source
or `Cargo.lock`. `rc.exe` comes with the Windows SDK; it is looked for on PATH, then in the
newest SDK under `Windows Kits\10\bin`. `smoke.py --subsystems` fails on an executable
without an icon or version info.

The icon is `chronicler/desktop/assets/icon.ico`, made from `assets/icon.png` at 16, 24, 32,
48, 64, 128 and 256 pixels. The wheel ships it, and `desktop.main.start()` gives it to the
window on Windows; without that the window and the taskbar show the icon of the Flet client.
The taskbar may still show Flet's for a moment at startup.

Explorer caches icons: rename a new build, or look at it in a new folder.

## Start with Windows

The switch in Settings writes one value, `Chronicler`, under
`HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`desktop/autostart.py`). It is for this user
only and needs no administrator. It runs the executable with `--minimized`, and with
`--config` when that was used.

The path has to be that of the launcher. `pythonw.exe` is in a folder that changes with every
version, so `build.py` sets `PYAPP_PASS_LOCATION`, and PyApp passes the path of the file that was
started in `PYAPP`. Releases up to 1.2.6 pass only `1`, and there the switch is not shown.
Nor is it from source, or from `Chronicler-cli.exe`, which would open a console window.

An update is a new file, and a user can move the old one. Windows then finds nothing at the
old path and says nothing, so every start corrects an existing entry. The new file has to be
opened once by hand.

There is one entry, for one configuration. A Chronicler with another `--config` shows the switch
off and does not touch the entry, until the user turns the switch on there.

## The desktop has no console

`pythonw.exe` has no `sys.stdin`, `sys.stdout` or `sys.stderr`, and a Linux binary started
from a file manager has no terminal either, so a setup that asks through `input()` cannot
serve a desktop launch. Desktop mode uses `desktop/views/wizard.py` instead, which asks its
questions inside the window that is already open. `__main__.main()` never calls
`configure_server` for the desktop; `desktop.main.start()` decides, with the same
`Settings.validate_for_mode` gate the other modes use.

That wizard covers only the two modes a desktop window can run in, full stack and thin
client. The server is configured with flags or environment variables (`configure_server` in
`core/wizard.py`).

## The Flet client

`flet` on its own cannot open a window: `flet-desktop` is an **extra**, `flet[desktop]` in
`pyproject.toml`, not a dependency. Without it `flet.run()` tries to pip install it, which
quietly works in a virtualenv and hides the gap on a developer's machine.

`flet-desktop` then downloads the client into `~/.flet` on the first run.
`use_bundled_flet_client()` in `desktop/main.py` prevents that by setting `FLET_VIEW_PATH`
to the client this build ships. It never overrides an `FLET_VIEW_PATH` that is already set.

## Known rough edges

* **The first launch on Windows unpacks for a while.** Measured for the same ~8,000 files: about
  1 s on Linux, 8-9 s on a CI runner with Defender real-time protection off, and about 20 s
  on a desktop with it on. Later launches take under a second. The GUI launcher shows
  nothing while it unpacks, so an impatient second double-click is likely. Fewer files (the
  standard library as a zip) or a first-run notice would help.
* **Windows asks before running an unsigned executable.**
* **The first Whisper model download can stall on Windows**, leaving an incomplete cached
  snapshot that fails the transcription; restarting the app and transcribing again works.
  Not yet reproduced or explained.

## Where it lives on disk

`<id>` is a number made from the runtime archive, so a build with another runtime gets
another one and unpacks into its own folder.

| What | Linux | Windows |
| ---- | ----- | ------- |
| The unpacked app | `~/.local/share/pyapp/chronicler/<id>/<version>` | `%LOCALAPPDATA%\pyapp\data\chronicler\<id>\<version>` |
| A copy of the runtime archive | `~/.cache/pyapp/distributions/<id>` | `%LOCALAPPDATA%\pyapp\cache\distributions\<id>` |
| PyApp's install lock, an empty file | `~/.cache/pyapp/locks/` | `%LOCALAPPDATA%\pyapp\cache\locks\` |
| Components | `~/.local/share/Chronicler/components` | `%LOCALAPPDATA%\Chronicler\components` |

The `pyapp` folders are shared with other PyApp applications.

Old versions are not yet removed after an update. Old component sets are, see
[Cleaning up](#cleaning-up).

`Chronicler self remove` (`Chronicler-cli.exe self remove`) is PyApp's own command. It
removes only the unpacked app of the build it is run with: not other versions, the archive
copy, the components or anything of the user's. To remove everything, see
[Uninstalling](../HOWTO.md#uninstalling).

## Building locally

```bash
uv run --no-project --python 3.12 --with zstandard python scripts/runtime/build.py
uv run --no-project --python 3.12 python scripts/runtime/smoke.py dist/runtime/Chronicler-console
```

Needs `uv` and `cargo` on PATH, on Windows also the Windows SDK, and has to run on the
platform it builds for.
`smoke.py` launches the binary, checks it found its Flet client, installs every component
and transcribes a pinned 16-second sample with the tiny Whisper model. It then starts
`server` on a free port, with a throwaway config and workspace, and waits for
`/system/ping` to answer. The release workflow runs the same script before attaching
anything.

## Releasing

The version is written in exactly one place, `chronicler/__init__.py`. Hatchling reads it
from there via `[tool.hatch.version]`, so the wheel filename, the package metadata and
`chronicler.__version__` — which the thin-client handshake compares across the wire — all
follow that single line.

1. Edit `__version__` in `chronicler/__init__.py` to the number you are about to tag. The
   handshake needs an exact match, so a source checkout with a stale value would refuse a
   server built from the tag.
2. Commit, tag, push the tag.
3. Publish the GitHub release for that tag. That fires `release-workflow.yml`, which
   builds the executables and attaches them to the release.

**Nothing is attached until the checks pass.** The workflow's `checks` job calls the CI
workflow (`continuous-integration-workflow.yml`, through `workflow_call`) on the tagged
commit, so a release runs every CI gate: Ruff, Ruff format and mypy, the tests on Ubuntu
and Windows, the extras jobs and the runtime lock check. The builds run at the same time,
because waiting nearly doubled the time a release takes. The `release` job, which attaches
the files, waits for both: if a check fails, the release exists but has no binaries. CI
itself only runs on `master` and pull requests, and a tag can point anywhere, so this is
the one place a tagged commit is certain to be tested.

Every job checks out the tag, also on a manual run (`workflow_dispatch`): the `tag` input
names both the release and the commit that is checked and built, whichever branch the run
was started from. Only the workflow files themselves come from that branch.

**The tag and the source must agree.** The workflow's `version` job checks out the tag,
strips a leading `v` if there is one (`v1.0.9` and `1.0.9` both mean `1.0.9`), and fails if
`__version__` is a different number. The build waits for it. If it fails, the release
exists but has no binaries: delete the release and its tag, set `__version__`, commit, and
tag again.

A tag that is not three dot-separated numbers after the `v` fails the job on purpose —
`tests/chronicler/test_basic.py` asserts `__version__` matches `\d+\.\d+\.\d+`, and the
handshake's version comparison assumes the same shape. Prereleases like `v2.0.0-rc1`
would need both of those loosened first.

`tests/chronicler/test_basic.py` fails if a second version literal is ever added back to
`pyproject.toml`, which is how this stayed in four files before.

Everything that reports a version — the handshake, `ServerInfo`, the sidebar — imports
`chronicler.__version__` rather than asking `importlib.metadata`. Metadata would be wrong
where it matters: an editable install bakes the number in at install time
and goes stale the moment you bump it.

## Testing

`tests/scripts/runtime/` covers lock parsing and rendering, the staleness check, the
committed locks themselves (every requirement hashed, no component repeating the base, the
locked `flet-desktop` matching the shipped client, no `llama-cpp-python`), the pins, the
PE subsystem and resource readers, the Windows resource script, and the smoke test's server
step run against a source install. The launcher build tests use real cargo; on Windows they
also check that the built executable got its icon and version info.
`tests/chronicler/core/test_extras.py` and `tests/chronicler/desktop/test_main.py` cover the embedded-runtime behaviour in the app.
