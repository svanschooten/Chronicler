# 105-F10_remove_components

## Remove components in Settings

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: what is installed stays, and every change leaves a copy of up to 400 MB behind. Change risk: medium, it deletes files. |
| reach | Release builds |
| effort | M |
| evidence | sizes measured with the 1.2.4 locks; the design is agreed |
| touches | `chronicler/core/components.py`, `chronicler/desktop/views/settings/view.py`, `scripts/runtime/launcher.py`, `chronicler/i18n/messages/`, `tests/chronicler/core/`, `tests/chronicler/desktop/views/settings/`, `docs/runtime-build.md` |

### description

Design: [components in Settings](../docs/superpowers/specs/2026-12-22-components-in-settings-design.md).

There is no way to remove a component except deleting the `components` folder by hand.

Every set is a full copy and no set is ever deleted. Installing the four components one by one
left four sets: 161, 387, 410 and 411 MB, 1.4 GB together, of which 411 MB is in use.

### proposed fix

1. A **Remove** button on an installed component. It always asks first, also with "Install
   without asking" on.
2. It makes a set of what is left, makes that the active one, and shows "Removed after a
   restart": loaded code cannot be unloaded. Until the restart, the same row can bring it
   back.
3. Transcription and normalization are removed separately. As long as one of them is there,
   the packages they share stay, so removing normalization next to transcription frees no
   space.
4. If making the new set fails, the old one stays active.
5. At startup, delete the sets that are not active and the leftovers of interrupted installs.
   Never one that another running Chronicler uses, such as a server on the same machine: it
   may still have to load a module from it. A lock file per running process, inside the set it
   uses, is enough to tell; `core/workspace_lock.py` has the locking for both platforms.
6. Not in a source install: those packages are in the user's own Python environment.
7. `components remove <name>...` in the terminal, for servers.

Done when a removed component is gone after a restart, and only the set in use is left on disk.

### related tickets

- (BLOCKER) [102-S21_component_sets_in_the_app](102-S21_component_sets_in_the_app.md): the record of what is installed
- (BLOCKER) [103-F8_install_components_in_settings](103-F8_install_components_in_settings.md): the rows this adds a button to
