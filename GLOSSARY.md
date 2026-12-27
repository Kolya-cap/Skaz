# Skaz

Skaz is a local voice dictation app: you speak, your own computer turns the speech into text, and the text lands on the clipboard. Audio never leaves the computer.

## Language

### Dictation

**Dictation**:
One pass from starting to speak to having the Transcript on the clipboard.
_Avoid_: session, voice input

**Recording**:
The audio captured during one Dictation. It is discarded once the Transcript exists.
_Avoid_: clip, voice message

**Transcription**:
Turning a Recording into text with a Speech model.
_Avoid_: recognition, STT

**Transcript**:
The text a Dictation produces, after Cleanup if Cleanup is on.
_Avoid_: result, output

**Dictation language**:
The language a Speech model expects: either detected automatically for each Dictation, or locked to one language by the user.
_Avoid_: locale

### Models

**Speech model**:
A local model that turns speech into text, such as Whisper or Parakeet. Every Dictation needs one.
_Avoid_: LLM, AI model

**Cleanup**:
An optional single step that rewrites a Transcript with a Cleanup model: it removes filler words and fixes punctuation, and never translates. It is one text-in, text-out call, not an agent.
_Avoid_: post-processing, agent

**Cleanup model**:
A local language model used only for Cleanup.
_Avoid_: agent, assistant, Speech model

**Model catalog**:
The list of Speech models and Cleanup models the user can download, each shown with its size, speed and supported languages.
_Avoid_: model store, marketplace

**Sample**:
A saved voice clip with its known correct text, used only by the Benchmark. Unlike a Recording, it is kept on purpose.
_Avoid_: test recording

**Benchmark**:
A comparison of Speech models on a fixed set of Samples, scoring accuracy and speed.
_Avoid_: test, eval

### Interface

**Widget**:
The small floating panel shown on top of all windows only while a Dictation is in progress.
_Avoid_: overlay, popup, HUD

**Live text**:
The text shown in the Widget while the user is still speaking. It may change and never reaches the clipboard; the Transcript does.
_Avoid_: preview, partial transcript, subtitles

**History**:
The most recent Transcripts, kept only on this computer so they can be copied again.
_Avoid_: log, journal

**Stats**:
Numbers about past Dictations, such as durations, the Speech model used and errors, kept only on this computer. Stats never contain Transcript text.
_Avoid_: telemetry, analytics

**Diagnostics**:
A text with the settings, Stats and recent errors that the user copies and sends by hand when asking for help. It never contains Transcript text.
_Avoid_: crash report, telemetry

### Triggering

**Hotkey**:
The user-chosen global key combination that controls a Dictation.
_Avoid_: shortcut, keybinding

**Toggle mode**:
Pressing the Hotkey once starts a Dictation; pressing it again stops it.
_Avoid_: tap mode

**Hold mode**:
A Dictation lasts exactly as long as the Hotkey is held down.
_Avoid_: push-to-talk, PTT
