# 120-F14_connection_code

## Connect with a short code

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Low: without it an address and a key of 43 characters have to be copied over. Change risk: high, it hands out the key. |
| reach | Everyone who connects a computer to a shared workspace |
| effort | M |
| evidence | the layout was tried in a script: it fits and reads back |
| touches | `chronicler/core/rpc.py`, `chronicler/core/remote.py`, new `chronicler/core/pairing.py`, `chronicler/desktop/`, `chronicler/i18n/messages/`, `docs/security.md`, `docs/deployment-and-rpc.md`, `HOWTO.md` |

### description

To connect, a user needs the address and the key. Putting both in one text, as the header of
basic authentication does, gives about 80 characters. That works for copying, but not for
typing it over from another screen, which needs 16 at most.

A shorter key is not the answer: it stays valid, so it could be guessed.

### proposed fix

The code holds the address and a one-time secret. The app sends the secret to that address
and gets the real key back, which it saves. The user never sees the key.

It is 12 characters, shown as `R2M0-22HY-B85W`:

| Part | Bits |
| --- | --- |
| IPv4 address | 32 |
| Port, 8000 to 8007 | 3 |
| One-time secret | 20 |
| Check character, the rest modulo 29 | 5 |

1. Use the letters and digits of Crockford's base 32: no I, L, O or U. Read O as 0, and I and
   L as 1. Ignore case, spaces and dashes.
2. The check character finds over 99% of single typos and swapped neighbours, so the app can
   say "check the code" at once instead of waiting for an address that does not exist.
3. 20 bits is about a million secrets, so it depends on these limits: a code is valid for 10
   minutes, for one computer, and stops after 5 wrong tries from anyone. Compare it in
   constant time. Only one code is valid at a time, and only while it is on screen.
4. `POST /pair` is the only route without a key. It is there only while a code is valid, and
   takes only a small request. It answers with the key and the version.
5. Check the version before using up the code, and name the computer to update.
6. Settings > Connection of the sharing computer shows the code, the time left, and buttons
   to copy it and to make a new one. It says when a computer has connected.
7. The wizard and **Change connection** ask for the code first. "Enter an address and key"
   stays, for servers that run without a screen and for IPv6.
8. The key crosses the network unencrypted, as it does in every request now. Say so in
   `docs/security.md`.

Not included: finding the other computer by itself, which needs a new package. When the
sharing computer gets another address, the user has to enter a new code. The error screen of
118 leads there.

Done when a user can type the code over from another screen and is connected, and tests cover
a typo, an expired code, a used code, the sixth try and a different version.

### related tickets

- (BLOCKER) [118-F12_switch_mode_in_the_app](118-F12_switch_mode_in_the_app.md): the screen where the code is entered
- (BLOCKER) [119-F13_share_this_workspace](119-F13_share_this_workspace.md): the server that gives it out
