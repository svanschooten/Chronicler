# 096-L21_sources_panel_empty_when_busy

## The sources panel says there is no audio when the database is busy

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: tracks seem to have disappeared until the panel is loaded again. Change risk: low. |
| reach | All modes |
| effort | S |
| evidence | reproduced in the service; the panel read in code |
| touches | `chronicler/core/services/source_service.py`, `chronicler/core/sqlite/audio_source_repository.py`, `chronicler/desktop/views/transcript/sources.py`, `chronicler/i18n/messages/`, `tests/chronicler/core/services/test_audio_sources.py`, `tests/chronicler/desktop/views/transcript/test_sources.py`, `docs/audio-sources.md` |

### description

Found in the review of `fb6d974` (after v1.2.2).

`list_audio_sources` compares the files on disk with the recorded rows on every call, which
is by design (`docs/audio-sources.md`). It does so in one write transaction. While another
connection was writing to the chronicle:

| Files on disk | Result |
| ------------- | ------ |
| Unchanged | The list |
| One new or changed | `database is locked`, after the busy timeout |

`SourcesPanel.load` (`sources.py`) turns any error into an empty list and shows "no audio
sources". So a failure to record one new track hides all of them.

Each file also costs two queries, although one query could read every row.

### proposed fix

1. Read all the rows in a read-only session and compare them with the disk there.
2. Open a transaction only for rows to add, refresh or drop. If the database is locked, log
   it and return the list anyway, with a new track shown as not yet recorded. The next load
   records it.
3. In the panel, show the error as an error, not as an empty list.

Done when the panel lists every track on disk while another task writes, and a failed load does not look like an empty chronicle.

### related tickets

- (RELATED) [048-L4_audio_file_filter](048-L4_audio_file_filter.md): decides which files count as tracks
- (RELATED) [091-H6_restore_loses_running_write](091-H6_restore_loses_running_write.md): its write lock makes this rarer inside one process, because a write waits its turn
