# Components in Settings: design

Status: agreed 2026-12-22. Built by tickets 102-105 in wave 15 of
[tickets/README.md](../../../tickets/README.md).

## Why

In full stack mode nobody should need a terminal. Since 1.2.4 a release has no optional
features inside, and `components install` on a command line is the only way to add them.

## Goals

- See, install and remove components on the settings page.
- A greyed-out button says where to install what it needs.
- Installing needs no restart.

## What the user sees

Settings, "Optional components":

```
Transcription   ~120 MB                               [Install]
Normalization    ~50 MB   Installed                   [Remove]
Recording         ~1 MB   Installing...
Server           ~10 MB   Removed after a restart
Install without asking                                [ off ]
```

**Install without asking** (off by default) does two things:

| | Off | On |
| --- | --- | --- |
| Install in Settings | asks first, with the size | starts at once |
| A button whose component is missing | greyed out | works: installs, then does what was clicked |

**Greyed out means it does nothing.** The tooltip only refers to the settings: "Transcription
is not installed. You can install it in Settings, under Optional components."

This is one rule for releases and source installs. So with the switch off, *Record a new
source* in a source install becomes greyed out too, where it now opens a question.

**Installing** happens in the background, one at a time; the others wait their turn. It adds
to what is there. When it fails, the reason is shown and nothing changes.

**Removing** always asks first, also with the switch on, and takes effect at the next start:
a component that is loaded cannot be unloaded. Until then it can be undone by installing it
again.

- Only in a release. In a source install the components belong to the user's own Python
  environment, so there is no Remove button.

**Transcription and normalization are separate**, because they are separate steps. Installing
one does not show the other as installed, although transcription brings the packages that
normalization needs. Adding the second one is then instant, and removing one keeps what the
other needs. A source install cannot tell them apart: there, what can be imported counts as
installed.

**Thin client:** only Recording is listed. The rest runs on the server, and those tooltips
keep saying that it is not available there.

**Linux:** Recording needs PortAudio, a system package the app cannot install. Its row shows
the command when it is missing. This is the one thing that still takes a terminal.

## How

Tested on 2026-12-22 with the 1.2.4 locks: four components installed one after another into a
running process all loaded, also with numpy and av already in use from an earlier set.

- The code that installs a set moves from `scripts/runtime/launcher.py` into the app, as
  `chronicler/core/components.py`. The app and the terminal command both use it.
- A record next to the active set says which components were asked for. The packages in the
  set cannot say it, since transcription and normalization share them.
- After an install the new set is put on the import path and the app asks again what the
  service layer can do, so buttons change without a restart.
- Removing makes a set of what is left and makes that the active one.
- Every set is a full copy, up to about 400 MB, and the old ones are never deleted today.
  At startup, sets that are not active are deleted (105), but never one that another running
  Chronicler uses, such as a server on the same machine.

## Approaches

1. **Move the code into the app** (chosen). One implementation, errors come back as values,
   and it can be tested without a build. The terminal command stays as a thin layer.
2. **Let the app run its own terminal command.** Less to move, but progress and errors are
   then text to read back, and on Windows it starts a second program from a windowed one.
3. **Put everything back into the release.** No installing at all, but the download triples
   and 059 just retired that.

## Not in this

- Updating components, or choosing versions: they follow the release.
- Local `.gguf` models: `llama-cpp-python` has no wheels to pin.
- A progress bar. The row says that it is installing.
