# 118-F12_switch_mode_in_the_app

## Switch between Full Stack and Thin Client in the app

### info

| | |
| --- | --- |
| importance | high |
| danger level | Medium: a thin client whose server is off cannot be used or changed without editing a file. Change risk: medium, it closes and reopens everything the app holds. |
| reach | Everyone who wants the other mode, and every thin client whose server is off or has moved |
| effort | S |
| evidence | reproduced in a throwaway prototype on Linux: switching to a server and back worked in the same window |
| touches | `chronicler/desktop/main.py`, `chronicler/desktop/app.py`, `chronicler/desktop/views/wizard.py`, `chronicler/desktop/views/settings/view.py`, `chronicler/core/config.py`, `chronicler/i18n/messages/`, `docs/configuration.md`, `docs/desktop.md`, `HOWTO.md`, `ROADMAP.md` |

### description

Settings > Connection shows the mode and cannot change it. The setup wizard only comes back
when the configuration is incomplete. So the way to switch is editing the configuration file.

A thin client that cannot reach its server shows an error that says to check that file. There
is nothing to click, also when the other computer is only switched off.

### proposed fix

1. A **Change** button in Settings > Connection opens the mode step of the wizard, without
   the language step and with a way to cancel. The current values are filled in.
2. Check the new connection before saving it. When it fails, say why and keep the old one.
3. Then close the old services and open the new ones in the same window, without a restart.
4. The start-up error of a thin client gets **Try again** and **Change connection**.
5. Keep what belongs to the other mode, so switching back needs no typing. The wizard now
   clears the workspace folder or the server address. `api_key` is one field for two things:
   the key this computer hands out and the key of the server it connects to. Give the second
   its own field. For an existing thin client, move the old key there and empty `api_key`:
   it is the other server's key, and 119 would otherwise show it as this computer's own.
6. Settings decides what to show by whether there is a server address. With both kept it has
   to look at the mode.
7. When a task or a recording is running, ask first. A task goes back in the queue and runs
   when this workspace is opened again.
8. Say in the dialog that switching does not move chronicles.

Done when a user can go to a server and back without a file, a terminal or a restart, and a
thin client whose server is off can get back to its own workspace.

### related tickets

- (RELATED) [119-F13_share_this_workspace](119-F13_share_this_workspace.md): the computer it connects to
