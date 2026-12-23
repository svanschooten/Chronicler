# 117-M20_regex_default_phrases

## Regex matching reads the default phrases as patterns

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: "Yes" and "No." are deleted by a clean. The version before it can be restored. Change risk: low. |
| reach | Whoever sets phrase matching to `regex` and keeps the default phrases |
| effort | XS |
| evidence | reproduced |
| touches | `chronicler/core/processing/cleaners.py`, `docs/cleaning.md` |

### description

The default phrases include `.` and `...`. As patterns they match every line of one or three
characters.

### proposed fix

With `regex`, compare the default phrases as `normalized` and read only the others as patterns.

### related tickets

- (RELATED) [115-H9_clean_deletes_answers](115-H9_clean_deletes_answers.md): the other way a clean lost short lines
