# 102-S21_component_sets_in_the_app

## Move the component sets into the app

### info

| | |
| --- | --- |
| importance | low |
| danger level | None today, but the settings page cannot install without it. Change risk: medium, every release starts through this code. |
| reach | Release builds |
| effort | M |
| evidence | tested with the 1.2.4 locks: four components installed one after another into a running process all loaded |
| touches | `scripts/runtime/launcher.py`, `chronicler/core/components.py`, `chronicler/core/extras.py`, `tests/scripts/runtime/test_launcher.py`, `tests/chronicler/core/`, `docs/runtime-build.md`, `docs/optional-extras.md` |

### description

Design: [components in Settings](../docs/superpowers/specs/2026-12-22-components-in-settings-design.md).

`scripts/runtime/launcher.py` installs components, prints what it does and returns exit codes.
It is copied into the build and is not part of the package, so the app cannot use it.

It also cannot keep transcription and normalization apart. It tells what is installed from the
modules in the active set, and transcription brings all of normalization's (`av`, `numpy`).
They are separate steps and are to be separate components: installing one must not show the
other as installed.

### proposed fix

1. Move finding, naming, installing and activating a set to `chronicler/core/components.py`.
   Errors come back as values, with pip's output, instead of prints and exit codes. The
   `components` command stays as a thin layer over it.
2. Write down which components were asked for, next to the `active` pointer. That record says
   what is installed. A set from an earlier version has none: fall back to the modules, as
   `installed()` does now.
3. In a release, `extras.is_available(name)` also needs `name` to be in that record. In a
   source install there is no record, so there the imports keep deciding.
4. Keep sharing the packages. Adding normalization to a set that has transcription changes the
   record and downloads nothing (`without_covered`).
5. After an install, put the new set on the import path and drop the import caches, so it
   works without a restart.
6. Allow one install at a time, also between the app and a terminal: both would use the same
   staging folder. A second one gets a clear message.
7. On Windows, start pip without a console window; the desktop runs under `pythonw.exe`.

Done when the terminal command works as before, and with only transcription installed `is_available("normalization")` is False in a release.

### related tickets

- (BLOCKS) [103-F8_install_components_in_settings](103-F8_install_components_in_settings.md): uses it from the settings page
- (BLOCKS) [105-F10_remove_components](105-F10_remove_components.md): uses the record and the lock
- (RELATED) [100-H7_component_install_replaces](100-H7_component_install_replaces.md): added the check by modules
