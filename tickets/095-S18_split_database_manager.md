# 095-S18_split_database_manager

## Split DatabaseManager

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: maintenance cost only. Change risk: medium, moves the code that protects user data. |
| reach | Internal. No net change in lines |
| effort | M |
| evidence | read in code |
| touches | `chronicler/core/database_manager.py`, new modules in `chronicler/core/`, `chronicler/core/services/chronicle_service.py`, `chronicler/desktop/`, `chronicler/server/main.py`, `tests/chronicler/core/`, `docs/storage.md` |

### description

Found in the review of `fb6d974` (after v1.2.2).

`database_manager.py` is 620 lines and holds five topics: engines and sessions, migrations
and schema checks, checking a file before linking it, snapshots and restore, and the
workspace's folders. The desktop imports it for its exceptions alone (`NewerSchemaError` in
`editor.py` and `main.py`, `LinkRefusedError` in `imports.py`).

There is some repetition too. `_known_revisions` and `_head_revisions` build the same
Alembic config, as `_run_alembic_upgrade` does. `_vacuum_into` and `snapshot_project` build
the same statement. `_behind_head` and `check_linkable_project` open a file read-only and
read its revision in the same way.

### proposed fix

1. `core/schema.py`: the revisions, `_run_alembic_upgrade`, `NewerSchemaError`,
   `LinkRefusedError` and `check_linkable_project`, with one function that builds the config
   and one that reads a file's revision.
2. `core/snapshots.py`: a `SnapshotStore` that makes, lists, prunes and restores snapshots.
   It takes the `DatabaseManager`, which offers it one operation: replace this chronicle's
   file while nothing writes to it or opens it. The locks from 091 stay in
   `DatabaseManager`.
3. `DatabaseManager` keeps engines, sessions, transactions and paths.

Move code and change nothing else in the same commit, so the diff can be checked. Do not
leave aliases behind in `database_manager.py`.

Done when each module has one topic, no behaviour changed, and the restore and migration tests pass with only their imports and call targets changed.

### related tickets

- (BLOCKER) [091-H6_restore_loses_running_write](091-H6_restore_loses_running_write.md): changes the locking this moves
- (BLOCKER) [090-M16_imports_folder_never_emptied](090-M16_imports_folder_never_emptied.md): adds to `init_archive`
- (RELATED) [043-S16_split_transcript_service](043-S16_split_transcript_service.md): the same kind of split
