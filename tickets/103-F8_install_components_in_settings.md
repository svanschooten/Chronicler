# 103-F8_install_components_in_settings

## Install components in Settings

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Low: without it a terminal is needed. Change risk: low. |
| reach | Full stack mode, and recording in a thin client |
| effort | M |
| evidence | read in code; the design is agreed |
| touches | `chronicler/desktop/views/settings/view.py`, `chronicler/desktop/extras_prompt.py`, `chronicler/desktop/app.py`, `chronicler/i18n/messages/`, `tests/chronicler/desktop/`, `docs/optional-extras.md`, `docs/desktop.md`, `README.md`, `HOWTO.md` |

### description

Design: [components in Settings](../docs/superpowers/specs/2026-12-22-components-in-settings-design.md).

Since 1.2.4 a release has nothing optional inside, and `components install` in a terminal is
the only way to add it. Full stack mode should not need a terminal.

Settings already has a section "Optional components", with only the switch "Install without
asking". That switch does nothing in a release: `can_install()` is False there.

### proposed fix

1. List every component there with its size and state: an **Install** button, "Installing...",
   or "Installed". Transcription and normalization are separate rows.
2. Install asks first, with the size; with "Install without asking" on it starts at once.
3. It runs in the background, one at a time; others wait their turn. It must go on when the
   user leaves the settings page, and the page must show it again on return. So the state
   lives in the app and not in the view.
4. When it fails, show the reason and leave everything as it was.
5. When it is done, ask the service layer again what it can do (`refresh_models`), so the
   buttons elsewhere change without a restart.
6. In a source install the same list uses pip, as `extras.install` does. Where the environment
   cannot be written to, show the command instead of the button.
7. A thin client lists only Recording: the rest runs on the server.
8. On Linux, show the PortAudio command on the Recording row when the library is missing. The
   app cannot install a system package.
9. `README.md` and `HOWTO.md` name Settings first, and the terminal command for servers.

Done when on a fresh release build a user can install transcription and transcribe a track without a terminal or a restart.

### related tickets

- (BLOCKER) [102-S21_component_sets_in_the_app](102-S21_component_sets_in_the_app.md): the code this calls
- (BLOCKS) [104-F9_buttons_for_missing_components](104-F9_buttons_for_missing_components.md): the tooltips refer to this page
- (BLOCKS) [105-F10_remove_components](105-F10_remove_components.md): adds Remove to the same rows
