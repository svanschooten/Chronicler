# 098-S20_split_transcript_editor

## Split the transcript editor

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: maintenance cost only. Change risk: medium, the save rules are subtle. |
| reach | Internal. No net change in lines |
| effort | M |
| evidence | read in code |
| touches | `chronicler/desktop/views/transcript/editor.py`, new modules beside it, `tests/chronicler/desktop/views/transcript/test_editor.py`, `docs/transcript-editing.md` |

### description

Found in the review of `fb6d974` (after v1.2.2).

`editor.py` is 891 lines, the largest file in the application and the lowest scoring on
radon's maintainability index. It holds `LinePager`, `LineRow` and `TranscriptEditor`, and
that last class handles loading and paging, opening and closing a part of a line, the
speaker picker, the keyboard, and saving.

Saving is the difficult part. `_start_save`, `_finish_save`, `_settle` and `_Saves` keep
track of overlapping saves of one field and decide which value to put back when one fails.
That needs no window, but it can only be tested through the editor's controls now.

### proposed fix

1. Move the save tracking to a class with no Flet import. It takes the function that saves
   and a callback for a settled value, and offers "start a save" and "wait for all of them".
   Test overlapping saves, a failure followed by a success, and a cancelled save on it.
2. Move `LinePager` and `LineRow` to a module of their own. `LineRow` takes its colours and
   callbacks instead of the whole editor, so the two modules do not import each other.
3. Leave the keyboard and the picker in the editor. They depend on what is open.

One commit per move. Run the UI checks from 058 afterwards, because focus and blur order is
what the unit tests cannot see.

Done when the save rules are tested without a Flet control, and the editor's existing tests pass unchanged apart from imports.

### related tickets

- (RELATED) [082-F5_inline_transcript_editor](082-F5_inline_transcript_editor.md): wrote the current editor
- (RELATED) [056-P5_editor_windowing](056-P5_editor_windowing.md): introduced the save handling
- (RELATED) [058-T6_ui_rendering_checks](058-T6_ui_rendering_checks.md): the checks to run after the move
