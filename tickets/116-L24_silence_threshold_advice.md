# 116-L24_silence_threshold_advice

## The advice on the silence threshold is backwards

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: following it gives more invented lines. Change risk: none, text only. |
| reach | Everyone who changes the setting |
| effort | XS |
| evidence | read in the source of faster-whisper |
| touches | `chronicler/i18n/messages/`, `docs/transcription.md` |

### description

Settings says to raise the silence threshold when invented phrases appear. faster-whisper drops
a segment when its no-speech probability is *above* the threshold, so raising it keeps more of
them. All three languages say it.

The text about hallucinated phrases also does not say why a list with "Subtitles by the
Amara.org community" is there.

### proposed fix

Say to lower it, and explain in Settings where the phrases come from.

### related tickets

- none
