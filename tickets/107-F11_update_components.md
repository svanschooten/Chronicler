# 107-F11_update_components

## Say when an installed component is out of date, and update it

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: a component with a known fault stays in use and the app says "Installed". Change risk: low. |
| reach | Release builds, after an update that brings newer locks |
| effort | S |
| evidence | found in review; read in code |
| touches | `chronicler/core/components.py`, `chronicler/desktop/component_installs.py`, `chronicler/desktop/views/settings/components.py`, `chronicler/i18n/messages/`, `scripts/runtime/launcher.py`, `docs/runtime-build.md` |

### description

A set of components is named after a hash of the locks it came from. An update of Chronicler with
newer locks keeps using the old set, and nothing compares the two. Someone who installed
transcription with 1.2.4 keeps `av` 18.1.0, which can corrupt memory (101), and Settings shows
"Installed".

Only installing something else, or `components install` in a terminal, brings the new versions.

### proposed fix

1. A set is out of date when installing the same components now would give another one.
2. Settings then shows "Update available" and an **Update** button on every installed component. It
   asks first, unless "Install without asking" is on. All of them are updated together, since they
   are one set.
3. The old versions are loaded, so the row then says "Updated after a restart".
4. If it fails, the old set stays active and the row says why.
5. `components where` says it too, for servers.

Done when a component installed with older locks shows "Update available", and has the new version
after an update and a restart.

### related tickets

- (RELATED) [101-H8_withdrawn_av_in_locks](101-H8_withdrawn_av_in_locks.md): the fix that did not reach installed components
- (BLOCKER) [105-F10_remove_components](105-F10_remove_components.md): deletes the old set after the restart
