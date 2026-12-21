# 091-H6_restore_loses_running_write

## Restoring a snapshot can lose a write that is still running

### info

| | |
| --- | --- |
| importance | high |
| danger level | High: an edit is reported as saved and is gone. The window is short. Change risk: medium, adds locking around every project write. |
| reach | All modes |
| effort | M |
| evidence | reproduced on Linux; the Windows behaviour is inferred |
| touches | `chronicler/core/database_manager.py`, `tests/chronicler/core/test_restore.py`, `docs/storage.md` |

### description

Found in the review of `fb6d974` (after v1.2.2).

`restore_project` (`database_manager.py:563`) holds the chronicle's lock while it closes the
engine and swaps the file. `_project_engine` takes the same lock, so nothing can *open* the
database during the swap. A session that is already open is not covered.

With a transaction that had written a line and not yet committed:

| Step | Result |
| ---- | ------ |
| Restore a snapshot | Reports success |
| Commit the transaction | Reports success |
| Read the transcript | The line is not there |

On Linux the open connection keeps writing to the file that was replaced. The safety
snapshot misses the line too, because it was not committed when that copy was made. A write
that starts after the swap on an older session fails instead, with "attempt to write a
readonly database". On Windows the open file should make the swap fail after its retries.

It takes a line edit, an import, a clean or a transcription saving at the moment of the
restore.

### proposed fix

1. Give each chronicle a write lock that `DatabaseManager.transaction` holds for the whole
   block. SQLite allows one writer at a time anyway, so this costs no concurrency.
2. Have `restore_project` take the write lock first and the existing chronicle lock second.
   `transaction` takes them in that order too, because it opens the engine inside, so the
   two cannot deadlock.
3. Check that no caller opens a second `transaction` on the same chronicle inside one. An
   `asyncio.Lock` cannot be taken twice by one task, so that would hang.
4. Test with two tasks. A restore called from inside the transaction would wait for itself.

Sessions that only read are left out: on Linux they finish on the old file, and on Windows
the retries cover them.

Done when a restore that starts during a write waits for it, and the safety snapshot contains that write.

### related tickets

- (BLOCKS) [095-S18_split_database_manager](095-S18_split_database_manager.md): moves this code, so fix it first
- (RELATED) [065-F3_restore_snapshots](065-F3_restore_snapshots.md): added the restore and its lock
- (RELATED) [032-S4_project_db_access](032-S4_project_db_access.md): made `transaction` the one way to write
