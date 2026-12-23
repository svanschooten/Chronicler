# Tasks and the worker loop

`chronicler/core/workers.py`, `chronicler/core/worker_wiring.py`,
`chronicler/core/sqlite/task_repository.py`, `chronicler/core/task_events.py`

Long-running operations are persistent rows, not in-memory jobs. They belong to a
Chronicle, survive restarts, and carry a type plus a JSON payload.

## Lifecycle

```
PENDING ──claim_next()──> WORKING ──success──> DONE
   ^  ^                      │
   │  │                      └──failure or interruption──> attempts exhausted? ──> FAILED
   │  └──────────────────────────────────────────────────────────── no ──┘
   └──── worker stopped, no attempt used ──── WORKING
```

An interruption is a task found `WORKING` when the worker starts; see
[Interrupted tasks](#interrupted-tasks).

## Progress and cancelling

A transcription reports progress as it goes. faster-whisper yields segments lazily, so the
transcriber calls `on_progress(fraction)` with `segment.end / info.duration` after each one,
from its own thread. The handler hands each whole-percent step to the event loop with
`run_coroutine_threadsafe` and maps it onto 30-70% of the task's bar. The Tasks view
re-reads the list every 2 seconds while anything is queued or running, through the service,
so a thin client sees it move too.

`TaskService.cancel_task` sets the row to `CANCELLED`. A PENDING task is simply never
claimed. A WORKING one is stopped only for the types in `CANCELLABLE_WHILE_WORKING`
(transcription): the worker polls the row every second (`CANCEL_POLL_SECONDS`) and sets a
`threading.Event`, which the transcriber checks between segments through the context
variable in `chronicler/core/cancellation.py`. The task then ends within a segment, writes
no lines, and marks its source failed with "Cancelled". The row is the only channel, so a
cancel from another process works the same way.

A cancelled task is not a failure. `mark_failed_or_retry` leaves a `CANCELLED` row alone, so
the error that stopping it caused does not put it back in the queue, and recovery only
looks at WORKING rows. *Run again* works on it like on any finished task. Other types are
short, so cancelling one that is already running is refused instead of relabelling work
that carries on.

## Running a task twice

A handler commits its result to the chronicle's database, then updates the archive row, and
only then does the worker write DONE. A failure or a crash in between runs the task again
with its result already saved. Replacing work (a clean, a transcription) can simply be
repeated. An append import and a summary add to what is there, and any import deletes the
file it read, so they have to recognise their own result:

- `HandlerBase.result_id` is a `uuid5` of the task's id and its run number. A summary uses it
  as its own id. An import writes it to the `saved_results` table. Either way it
  commits in the same transaction as the result, so both are there or neither is.
- A task that finds its id in the project database skips to `reconcile`. A summary checks
  before it calls the model, and an import before it opens its file.
- An import does not look for its lines instead, because they can be gone before the retry:
  a clean can merge them into the line before, and a user can delete them. Restoring a
  snapshot from before the import takes the id away with the lines, so a retry adds them.

*Run again* on a DONE task does ask for a second result. `TaskService.retry_task` raises the
run number (`run` in the payload) for a DONE task only, which gives new ids. The Tasks view
does not offer it for a DONE import, whose file is gone (see
[storage.md](storage.md#staged-files)). On a FAILED or
CANCELLED task it stays the same, so whatever was already saved is still recognised.

## Listing and clearing finished tasks

`TaskService.list_tasks(include_finished=False)` returns only PENDING and WORKING tasks,
newest first, so the Tasks view's request does not grow with the history. With
`include_finished` the list is capped at `FINISHED_LIST_LIMIT` (200) newest tasks.
`clear_finished_tasks(include_failed=False)` deletes DONE tasks, and FAILED ones too when
the user chooses to: a failed task is the only record of why it failed. Nothing prunes
automatically; deleting a chronicle still removes its tasks.

## Atomic claiming

`claim_next()` selects the first due `PENDING` task, by priority and then age, and moves
it to `WORKING` in the same session. It is not a compare-and-swap: only one process can
open a workspace and one coroutine runs its worker, so nothing else claims at the same
time.

## Interrupted tasks

A task can be left `WORKING` with nothing running it: the process crashed or was killed, or
its final status write was still locked after `STATUS_WRITE_TIMEOUT`. Only one process can
open a workspace, so any `WORKING` row the worker finds when it starts is one of these.

`run_forever` first calls `recover_interrupted()`, and claims nothing until that has worked
once. Each such task goes back to `PENDING`, with "Interrupted before finishing" as its error.
This costs an attempt, so a task with none left becomes `FAILED`: one that takes the process
down every time would otherwise run on every start. For a task failed this way, its
`register_cleanup` hook runs, since its handler never saw the failure, and a
`TaskCompletedEvent` is published.

## Worker wiring

`build_worker_manager` is the one place that maps `TaskType` to handler methods. Both
entry points that run tasks — the desktop app in full-stack mode and the server — need
identical wiring, and a handler registered in only one of them is a task type that
silently never runs in the other.

`worker_id` identifies a `WorkerManager` instance for the `claimed_by` column, for
logs and debugging. Only one process can open a workspace at a time (see
[storage.md](storage.md#one-process-per-workspace)), so it never has to tell two live
workers apart.

## Stopping the worker

Closing the app or stopping the server cancels the worker, which puts its task back to
PENDING without using an attempt. It also sets the task's `cancel_event`: cancelling a
coroutine does not stop the thread it waits for, and the process cannot exit before that
thread does. A transcription checks the event between segments, so it ends within one.
A task cancelled just before the stop stays CANCELLED, and its source is marked failed.
Work that does not check it, such as a normalization or a model running inside the app,
still runs to its end first, but its task is already back in the queue. How the server
waits for all this is in
[deployment-and-rpc.md](deployment-and-rpc.md#stopping-the-server).

## Task events

`TaskEventBus` is in-process publish/subscribe, so a UI sharing the event loop with the
`WorkerManager` — desktop full-stack mode — can refresh live instead of only on the next
manual navigation.

`TaskCompletedEvent` is published once a task reaches a **terminal** state: `DONE`, or
`FAILED` with no retries left. A retry that returns a task to `PENDING` publishes
nothing; from a listener's point of view the task is not completed yet.

A broken listener must not stop other listeners from hearing the event, and must never
take down the worker loop that published it, so `publish` swallows and logs listener
exceptions.

It is deliberately a callback list rather than a message queue or external broker —
today's only real subscriber is the desktop UI in the same process. The shape is
transport-agnostic on purpose though: a future websocket or SSE-backed bus for
thin-client and web could implement the same interface and be handed to `WorkerManager`
unchanged. Today's RPC is request/response only and has no server-push mechanism to
build that on; this class does not solve that, it just avoids closing the door on it. The
design for that push is in [live-updates.md](live-updates.md).

The event bus is optional. Only the desktop app passes one; `None` is a legitimate
default in server mode and in tests.

## Task columns that are not what you would guess

`claimed_at` and `updated_at` already serve as "started" and "completed" — no separate
columns are needed. `updated_at` is bumped on every write to the row, so once a task has
reached a terminal state it is exactly the completion time.
