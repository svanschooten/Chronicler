# 094-S17_dead_code_and_stale_comments

## Remove dead code and comments that describe removed code

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: maintenance cost only. Change risk: very low. |
| reach | Internal. About 50 lines |
| effort | XS |
| evidence | scanned with vulture, each confirmed by search |
| touches | `chronicler/core/sqlite/task_repository.py`, `chronicler/core/services/chronicle_service.py`, `chronicler/core/services/services.py`, `chronicler/core/processing/normalizer.py`, `chronicler/core/models.py`, `tests/`, `docs/security.md`, `docs/storage.md`, `docs/services.md` |

### description

Found in the review of `fb6d974` (after v1.2.2).

No production caller:

- `SQLiteTaskRepository.get_pending`: no test uses it either.
- `ChronicleService.update_chronicle`: two desktop tests use it for setup, and
  `test_chronicle_service.py` tests the method itself. `docs/security.md` and
  `docs/storage.md` mention it.
- `measure_dbfs` (`normalizer.py:159`): only `test_normalizer.py` uses it, to check results.
- `ModelCheck.reachable` (`models.py:219`): only `test_app.py` reads it.

Comments that describe code that is gone:

- `services.py:1` says "The four services". There are seven. `docs/services.md:46` says
  four as well.
- `task_repository.py:21` explains `retry_delays` through the container 041 removed.
- `add_audio_source`'s docstring points to `TranscriptService.list_audio_sources`, which
  043 moved to `SourceService`.

Leave these: `WorkspaceLock.held`, which gives the lock's tests something public to assert
on, and `SystemService.ping`, which the runtime smoke test calls.

### proposed fix

Delete `get_pending`, `update_chronicle` and `reachable`, with the tests that only exercise
them. The two desktop tests can set up through the repository. Move `measure_dbfs` into the
tests. With the container gone, `retry_delays` can become a constructor argument; if it
does, update the tests that set it on the class. Correct the comments and docs above.

Done when vulture no longer reports the four, nothing outside history mentions the container, and the suite passes.

### related tickets

- (RELATED) [029-S1_remove_dead_code](029-S1_remove_dead_code.md): the previous round
- (RELATED) [041-S3_services_bundle](041-S3_services_bundle.md): removed the container
- (RELATED) [095-S18_split_database_manager](095-S18_split_database_manager.md): smaller files to move if this goes first
