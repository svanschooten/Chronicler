# 087-H5_retry_repeats_saved_work

## Retrying an append import or a summary saves its result twice

### info

| | |
| --- | --- |
| importance | high |
| danger level | High: a transcript gets duplicated lines with no error shown. Change risk: medium, changes how tasks are retried. |
| reach | All modes. Append imports and summaries |
| effort | S |
| evidence | reproduced, by making the step after the save fail once |
| touches | `chronicler/core/processing/handlers/importing.py`, `chronicler/core/processing/handlers/summarizing.py`, `chronicler/core/services/task_service.py`, `chronicler/core/sqlite/summary_repository.py`, `tests/chronicler/core/processing/handlers/`, `docs/tasks.md` |

### description

Found in the review of `fb6d974` (after v1.2.2).

Both handlers commit their result, then update the chronicle's archive row in a separate
step: `importing.py:47` then `:63`, and `summarizing.py:64` then `:84`. When that second
step fails, for example on a locked workspace database, the worker retries the whole task
and saves the result again. With one failure injected into `reconcile`:

| Task | Result | Task status |
| ---- | ------ | ----------- |
| Append two lines to a one-line transcript | `old, hello, there, hello, there` | DONE |
| Summarize | Two summaries, and the model ran twice | DONE |

A crash between the commit and the final status write does the same, because recovery puts
the task back in the queue. So retrying `reconcile` alone would not be enough.

An overwriting import, a clean and a transcription replace what they wrote, so running one
again does no harm.

### proposed fix

1. Make a repeat recognisable from the project database, in the same transaction as the
   result. Deriving the ids from the task does it without a migration: `uuid5` of the task
   id and the line's index for lines, and of the task id for a summary.
2. When a task starts and its result is already there, skip to `reconcile`. For a summary,
   check before calling the model.
3. *Run again* reuses the task's id and is offered on DONE tasks too, where a second
   result is what the user asked for. Put a run number in the task's payload that
   `retry_task` raises for a DONE task only, and include it in the derived ids.

Done when a failure or a crash after the save leaves one copy of the lines or the summary, and *Run again* on a DONE summary still writes a new one.

### related tickets

- (BLOCKS) [090-M16_imports_folder_never_emptied](090-M16_imports_folder_never_emptied.md): deletes the staged file at the point this ticket defines as finished
- (RELATED) [009-C4_task_recovery](009-C4_task_recovery.md): recovery is the other way a task runs twice
- (RELATED) [040-S6_worker_and_handlers](040-S6_worker_and_handlers.md): made `reconcile` the shared last step
