# 089-M15_server_stop_fails_transcription

## Stopping the server fails the transcription it is running

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: every restart of a server loses the transcription in progress. Change risk: medium, changes shutdown. |
| reach | Server mode |
| effort | S |
| evidence | reproduced with SIGINT and SIGTERM on Linux; the fix below was tried in a prototype |
| touches | `chronicler/server/main.py`, `chronicler/core/workers.py`, `tests/chronicler/server/test_main.py`, `tests/chronicler/core/test_workers.py`, `docs/tasks.md`, `docs/deployment-and-rpc.md` |

### description

Found in the review of `fb6d974` (after v1.2.2).

`docs/tasks.md` says a task whose worker is stopped goes back to PENDING without using an
attempt. On a server it does not. The task stays WORKING, and the next start counts that
as an interruption. A transcription has one attempt (`MAX_ATTEMPTS`, `task_service.py`),
so it ends as FAILED.

With a stand-in handler that works for 12 seconds in a thread, as faster-whisper does:

| Signal | Process exits after | Task afterwards |
| ------ | ------------------- | --------------- |
| SIGTERM (`systemctl stop`, `docker stop`) | 0.2 s | WORKING, then FAILED at the next start |
| SIGINT (Ctrl-C) | 12.3 s, when the work ends | WORKING, then FAILED at the next start |

Three causes:

- Uvicorn raises the signal again once it has shut down. For SIGTERM the default handler
  then ends the process, so none of Chronicler's own cleanup runs.
- `_serve_and_work` (`server/main.py:106`) uses `asyncio.gather`, which stops waiting for
  the worker as soon as the server side is cancelled. The worker is then cancelled a
  second time, in the middle of `_return_to_queue`.
- A cancelled worker does not set the task's `cancel_event`, so the transcription thread
  runs to its end and the process waits for it.

`run_server` also never calls `DatabaseManager.close_all`.

### proposed fix

1. Before serving, install handlers for SIGINT and SIGTERM that do nothing, so the signal
   Uvicorn raises again does not end the process.
2. Run the worker as its own task. When `serve()` returns, cancel it and wait for it, then
   call `close_all`.
3. Set `cancel_event` when the worker is cancelled (`workers.py:165`), so the transcriber
   stops at its next segment.

Without step 3 the task is requeued but the process still waits for the thread. With all
three, a prototype exited in 0.4 s for both signals with the task PENDING and no attempt
used. Step 3 also applies to closing the desktop app during a transcription, which was not
tested. Check Ctrl-C on Windows too.

Done when stopping a server during a transcription exits within a segment, and the next start runs that transcription again.

### related tickets

- (RELATED) [009-C4_task_recovery](009-C4_task_recovery.md): handles the crash this turns every stop into
- (RELATED) [064-F2_progress_and_cancel](064-F2_progress_and_cancel.md): added `cancel_event`
- (RELATED) [097-S19_one_service_list](097-S19_one_service_list.md): edits `server/main.py` too
