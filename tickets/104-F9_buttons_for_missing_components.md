# 104-F9_buttons_for_missing_components

## Greyed-out buttons refer to Settings, or install at once

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Low: the tooltip names a terminal command that is no longer needed. Change risk: low. |
| reach | Record, Transcribe and Normalize, in releases and source installs |
| effort | S |
| evidence | read in code; the design is agreed |
| touches | `chronicler/desktop/views/transcript/sources.py`, `chronicler/desktop/views/transcript/view.py`, `chronicler/desktop/views/transcript/recording.py`, `chronicler/desktop/views/transcript/transcribe_dialog.py`, `chronicler/desktop/views/settings/view.py`, `chronicler/desktop/extras_prompt.py`, `chronicler/core/extras.py`, `chronicler/i18n/messages/`, `tests/chronicler/desktop/views/transcript/`, `docs/optional-extras.md` |

### description

Design: [components in Settings](../docs/superpowers/specs/2026-12-22-components-in-settings-design.md).

A greyed-out control does nothing when it is clicked; that is a rule of the interface. Its
tooltip is the only place to say what to do, and today that is a terminal command.

The buttons also do not agree with each other. In a source install, Record stays live and asks
to install, while Transcribe and Normalize are greyed out.

### proposed fix

One rule for all three, in releases and source installs:

| Component missing | "Install without asking" off | on |
| ----------------- | ---------------------------- | --- |
| Button | greyed out | works |
| Tooltip | "Transcription is not installed. You can install it in Settings, under Optional components." | the usual one |
| Click | nothing | installs, says so, then does what was clicked |

1. So Record in a source install is greyed out too while the switch is off. The question
   `ExtraInstaller` asks there goes away; it is only asked in Settings.
2. If the install fails, say why and do not start the action.
3. "Normalize audio before transcribing", in Settings and in the transcribe dialog, needs
   normalization and follows the same table. If it was already on and normalization is
   missing, transcribe without it, as now.
4. A thin client keeps saying that Transcribe and Normalize are not available on the server,
   whatever the switch says. It cannot install there.
5. A missing system library (PortAudio) is not something Settings can install. That tooltip
   keeps naming the package, and the switch does not make the button work.
6. The message of a task that fails for a missing component refers to Settings as well. A
   server still names the terminal command.

Done when every row of the table holds for all three buttons, and no text in the desktop app names `components install`.

### related tickets

- (BLOCKER) [103-F8_install_components_in_settings](103-F8_install_components_in_settings.md): the page the tooltip refers to, and the install itself
- (RELATED) [100-H7_component_install_replaces](100-H7_component_install_replaces.md): came from following the tooltip's command
