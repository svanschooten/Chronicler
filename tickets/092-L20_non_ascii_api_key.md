# 092-L20_non_ascii_api_key

## An API key with a non-ASCII character gives a 500

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: a confusing error, and access is still refused. Change risk: very low. |
| reach | Server mode, and thin clients |
| effort | XS |
| evidence | reproduced |
| touches | `chronicler/core/rpc.py`, `tests/chronicler/server/test_rpc_routing.py` |

### description

Found in the review of `fb6d974` (after v1.2.2).

`verify_api_key` (`rpc.py:273`) passes two strings to `secrets.compare_digest`, which raises
`TypeError` when either has a non-ASCII character. Sending the key `bé` to `/system/ping`
returns 500 and writes a traceback to the server's log, where a wrong ASCII key returns 403.

It follows that a server *configured* with such a key answers 500 to every call, whatever
key the client sends. `_UploadGuard` (`rpc.py:125`) compares bytes and does not have the
problem.

### proposed fix

Compare bytes in both places through one helper: the raw header bytes against the
configured key encoded as UTF-8. Check what httpx sends for a non-ASCII key, so a client and
a server given the same key agree. If they cannot, refuse such a key in `configure_server`
and in the desktop wizard.

Done when a wrong key returns 403 whatever characters it has, on every route.

### related tickets

- (RELATED) [053-L9_upload_size_cap](053-L9_upload_size_cap.md): added the check in `_UploadGuard`
- (RELATED) [090-M16_imports_folder_never_emptied](090-M16_imports_folder_never_emptied.md): edits `/upload` in the same file
