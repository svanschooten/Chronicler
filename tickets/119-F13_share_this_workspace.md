# 119-F13_share_this_workspace

## Share this workspace from the desktop app

### info

| | |
| --- | --- |
| importance | high |
| danger level | Low: without it a server needs a terminal. Change risk: medium, it opens a port on the network. |
| reach | Everyone who wants to use one workspace from two computers |
| effort | M |
| evidence | reproduced in a throwaway prototype on Linux: the running app served its workspace, and another process created a chronicle in it |
| touches | `chronicler/server/main.py`, `chronicler/desktop/`, `chronicler/core/config.py`, `chronicler/i18n/messages/`, `docs/deployment-and-rpc.md`, `docs/security.md`, `HOWTO.md` |

### description

Running a server takes a terminal, the `server` component, a key and the address of the
computer. It also locks the workspace, so the app cannot have it open at the same time.

The desktop app already has the workspace open and a worker running. It can serve both to
others itself, next to its own window.

### proposed fix

1. Settings > Connection gets the switch **Share this workspace**, in full stack mode only.
   It installs the `server` component first when that is missing, as other buttons do.
2. The app then runs `build_rpc_server` on its own database manager and event loop, with no
   second worker. Uvicorn must not take over the stop signals of the app.
3. Use port 8000, or the next free one, and keep using that one.
4. Make a key when there is none. Show the address and the key, each with a copy button. The
   user enters them on the other computer, in the wizard or with **Change connection** (118).
5. A computer can have several addresses (VPN, WSL, Hyper-V). Show the one of the network it
   uses for the internet, and let the user pick another.
6. **New key** disconnects every other computer.
7. Show in the side bar that sharing is on. Closing the app stops the server cleanly.
8. Say next to the switch that the connection is not encrypted, so it is for a home network
   only, and that Windows may ask whether to allow it: choose private networks.
9. What a connected computer changes has to show up here: refresh the view when it is opened,
   and when a task finishes, as now.
10. The wizard says that a server is set up from a terminal. Point to this switch instead.
    The `server` command stays for computers without a screen.

Done when, on two Windows computers with a fresh release build, one can share and the other
can connect without a terminal. Note what the firewall asks, under which name, and whether it
asks again after an update. This cannot be tested in CI.

### related tickets

- (RELATED) [118-F12_switch_mode_in_the_app](118-F12_switch_mode_in_the_app.md): where the address and key are entered
- (BLOCKS) [120-F14_keep_sharing](120-F14_keep_sharing.md): keeps it on
