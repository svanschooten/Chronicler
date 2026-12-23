# 114-L23_reader_full_screen

## Full screen in the reader enlarges the app, not the reader

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: nothing is lost, but the button does not do what it says. Change risk: low. |
| reach | Everyone who uses the reader's full-screen button |
| effort | XS |
| evidence | reported with a screenshot of 1.2.6 on Windows, read in code |
| touches | `chronicler/desktop/views/transcript/view.py`, `chronicler/desktop/views/transcript/reader.py`, `docs/transcript-editing.md` |

### description

The button makes the window full screen and then sizes the reader from `page.width`. The
window grows only after that, so the reader keeps the size it had: a small dialog in the
middle of a large screen. Closing the reader also leaves the window full screen, with no
button left to undo it.

### proposed fix

Full screen fills the window with the reader, which follows the window's resize event.
Closing it puts the window back as it was.

### related tickets

- none
