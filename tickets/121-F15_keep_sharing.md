# 121-F15_keep_sharing

## Keep sharing after closing the window or restarting

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: other computers lose their connection when the app closes. Change risk: low. |
| reach | Everyone who shares a workspace |
| effort | S to M |
| evidence | Flet can stop a window from closing; starting with Windows is not tried yet |
| touches | `chronicler/desktop/`, `chronicler/core/config.py`, `chronicler/i18n/messages/`, `HOWTO.md` |

### description

Sharing stops when the app closes, and nothing says so to the user or to the other computer.
After a restart of the computer somebody has to open Chronicler first.

### proposed fix

1. While sharing is on, closing the window asks first: close and stop sharing, minimize, or
   cancel.
2. Remember that sharing was on, and turn it on again at the next start.
3. A switch **Start with Windows**, off by default. It starts the app minimized, for this user
   only, so it needs no administrator. Turning it off removes it. Find out first whether the
   entry still works after an update and when the exe has moved.
4. Add how to remove it to the uninstall instructions.

Not included: a Windows service, which needs an administrator, and an icon in the
notification area, which Flet does not have.

Done when a shared workspace is reachable again after a restart and signing in, with nothing
to click.

### related tickets

- (BLOCKER) [119-F13_share_this_workspace](119-F13_share_this_workspace.md): what is kept on
- (RELATED) [109-D5_uninstall_instructions](109-D5_uninstall_instructions.md): has to name what this adds
