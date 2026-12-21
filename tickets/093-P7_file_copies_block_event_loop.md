# 093-P7_file_copies_block_event_loop

## Copying a large audio file freezes the app

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: the window or the server stops responding during a copy. Change risk: low. |
| reach | All modes. Large files, and slow or network disks |
| effort | S |
| evidence | reproduced for staging; the others read in code |
| touches | `chronicler/core/file_staging.py`, `chronicler/core/services/chronicle_service.py`, `chronicler/core/rpc.py`, `tests/chronicler/core/test_file_staging.py`, `tests/chronicler/core/services/test_chronicle_service.py` |

### description

Found in the review of `fb6d974` (after v1.2.2).

These run on the event loop, which the desktop's window or all of a server's clients share:

- `LocalFileStager.stage` copies the picked file with `shutil.copyfile`. A 1 GiB file
  stalled the loop for 0.4 s on a fast local disk. A slow or network disk takes as long as
  the copy does.
- `add_audio_source` (`chronicle_service.py`) uses `shutil.move`. Inside the workspace that
  is a rename. For a linked chronicle on another disk it is a full copy.
- `remove_directory` in the same file deletes a chronicle's audio with `shutil.rmtree`.
- `/upload` (`rpc.py`) writes each 1 MiB chunk directly.
- `RemoteFileStager.stage` lets httpx read the file on the loop. Its comment says so.

### proposed fix

Wrap the first four in `asyncio.to_thread`, as the exports already are. For the last, pass
httpx a file whose reads happen in a thread, or leave it and keep the comment: each read is
small.

In `add_audio_source`, choosing a free name and moving the file must stay one step, or two
imports of the same name can pick the same destination. Put both in the same thread call,
under a lock.

Done when staging a 1 GiB file does not stall the event loop for more than about 50 ms, and two files with the same name imported at once are both kept.

### related tickets

- (RELATED) [028-P1_exports_off_event_loop](028-P1_exports_off_event_loop.md): the same fix for exports
- (RELATED) [039-P4_extras_check_off_event_loop](039-P4_extras_check_off_event_loop.md): the same fix for the extras check
- (RELATED) [090-M16_imports_folder_never_emptied](090-M16_imports_folder_never_emptied.md): edits the same staging and upload code
