# 112-M19_import_dialog_pattern

## The import dialog folds non-ASCII speakers into the previous turn

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: text is attributed to the wrong person, with no warning. Change risk: very low. |
| reach | Every transcript imported through the dialog with its own pattern, with names such as `Jürgen`, `O'Neil` or `Mary-Ann` |
| effort | XS |
| evidence | reproduced |
| touches | `chronicler/core/processing/importers.py`, `chronicler/desktop/forms.py`, `tests/chronicler/desktop/test_forms.py` |

### description

Found while checking `HOWTO.md` for 110. Ticket 018 gave the importer a pattern that knows
names outside plain English letters. The import dialog has a copy of the old one,
`^([A-Za-z0-9 _]+)\s*:(.*)$`, fills it in and sends it along. So the importer's own pattern is
only used by someone who empties the field, and in the app 018 fixed nothing.

### proposed fix

One pattern, `DEFAULT_PATTERN` in `importers.py`, used by both.

Done when a transcript with `Jürgen:` gives Jürgen a turn of their own without touching the
dialog.

### related tickets

- (RELATED) [018-M2_unicode_speaker_names](018-M2_unicode_speaker_names.md): fixed the importer only
- (RELATED) [110-D6_shorter_readme](110-D6_shorter_readme.md): where it was found
