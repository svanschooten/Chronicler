# 099-M17_editor_keys_not_sent

## Esc and Alt+arrows do nothing in the transcript editor

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: an edit the user tried to discard with Esc is saved by the next click. Change risk: low. |
| reach | Reproduced in Flet's web client. The desktop client uses the same protocol, not tried |
| effort | XS |
| evidence | reproduced on `da003c5` with a real client |
| touches | `chronicler/desktop/views/transcript/editor.py`, `tests/chronicler/desktop/views/transcript/test_editor.py`, `docs/transcript-editing.md` |

### description

Found while checking 098 in Flet's web client. Open a chronicle, start editing, change a
line's text and press Esc: the field stays open, and the next click elsewhere saves the
text. Alt+Down and Alt+Up do nothing either.

`TranscriptEditor._listen_for_keys` sets `page.on_keyboard_event`, but nothing updates the
page. The client only sends keys once it knows the page has a handler, and updating the
editor or its rows does not include the page's own properties. The keys start working when
something else updates the whole page.

The unit tests call `key_pressed` themselves, so they could not see this.

### proposed fix

Update the page after installing the handler, and after handing it back.

Done when Esc discards an edit and Alt+arrows move between lines in a real client, straight after opening the editor.

### related tickets

- (RELATED) [082-F5_inline_transcript_editor](082-F5_inline_transcript_editor.md): added Esc
- (RELATED) [085-F7_editor_keyboard_flow](085-F7_editor_keyboard_flow.md): added Alt+arrows
- (RELATED) [098-S20_split_transcript_editor](098-S20_split_transcript_editor.md): found while checking it
