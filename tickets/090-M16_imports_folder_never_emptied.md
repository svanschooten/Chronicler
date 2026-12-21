# 090-M16_imports_folder_never_emptied

## Imported transcript files are never deleted

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: text a user deleted from Chronicler stays on disk, and the folder only grows. Change risk: low. |
| reach | All modes. Most on a server, where every upload lands there |
| effort | S |
| evidence | reproduced |
| touches | `chronicler/core/processing/handlers/importing.py`, `chronicler/core/database_manager.py`, `chronicler/core/rpc.py`, `chronicler/desktop/imports.py`, `chronicler/desktop/views/tasks.py`, `tests/chronicler/core/processing/handlers/test_importing.py`, `tests/chronicler/core/test_database_manager.py`, `docs/storage.md` |

### description

Found in the review of `fb6d974` (after v1.2.2).

Picking a file copies it into the workspace's `imports/` folder, or uploads it there from a
thin client. Audio is moved on to the chronicle's `sources/`. A transcript is read by
`handle_import` and then left behind, also after its chronicle is deleted.

Files also stay behind when:

- the user picks *Cancel* in the overwrite-or-append dialog, because `import_transcript`
  (`desktop/imports.py`) stages the file before it asks;
- an upload breaks off, because `/upload` (`rpc.py:310`) only removes the partial file on an
  `HTTPException`.

`exports/` already has this covered: `init_archive` empties it when the workspace opens.

### proposed fix

1. Delete the staged file once its import has succeeded. A failed import keeps it, because
   a retry reads it again.
2. In `import_transcript`, ask before staging.
3. In `/upload`, remove the partial file on any exception, a cancelled request included.
4. When the workspace opens, delete the files in `imports/` that no PENDING, WORKING, FAILED
   or CANCELLED task names. This also clears what earlier versions left. It has to run after
   the archive migrations and before the worker starts.
5. *Run again* on a DONE import has no file to read any more, so do not offer it.

Done when `imports/` is empty after a successful import and after a cancelled one, and a failed import can still be retried.

### related tickets

- (BLOCKER) [087-H5_retry_repeats_saved_work](087-H5_retry_repeats_saved_work.md): a retry must not need the file once the lines are saved
- (RELATED) [091-H6_restore_loses_running_write](091-H6_restore_loses_running_write.md): edits `database_manager.py` too
- (RELATED) [093-P7_file_copies_block_event_loop](093-P7_file_copies_block_event_loop.md): edits the same staging and upload code
- (RELATED) [053-L9_upload_size_cap](053-L9_upload_size_cap.md): wrote the upload's cleanup
