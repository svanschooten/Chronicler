# 115-H9_clean_deletes_answers

## Clean deletes answers that were given twice

### info

| | |
| --- | --- |
| importance | high |
| danger level | High: real dialogue disappears, and nothing shows that it did. The version before a clean can be restored. Change risk: low, more invented lines stay. |
| reach | Every clean with the default settings |
| effort | XS |
| evidence | reproduced, and measured on `examples/example_transcript_001.txt` |
| touches | `chronicler/core/processing/cleaners.py`, `docs/cleaning.md`, `chronicler/i18n/messages/` |

### description

`DropRepeats` drops a line when the same speaker said the same words in the last 200 seconds,
also when they said something else in between:

```text
A: Yes. / B: And the second one? / A: No. / B: Shall we? / A: Yes.     the last line is deleted
```

Its docstring says that it is about the speaker's *previous* line. Imports without
timestamps use the line number as the time, so there the window is 200 lines. On the example
transcript the rule drops 283 lines, of which 161 "Thank you" and 48 "Yeah".

### proposed fix

Compare with the speaker's previous line only. On the example transcript it then drops 139
lines. 47 "Yeah" stay, and so do 73 "Thank you", most of them invented. Two equal answers in a
row by one speaker are still seen as a repeat.

### related tickets

- none
