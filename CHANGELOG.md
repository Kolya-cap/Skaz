# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow [SemVer](https://semver.org/).

## [Unreleased]

## [0.1.0-beta.2] - 2026-12-28

### Fixed

- Whisper no longer writes "Thank you." or "Продолжение следует..." when you say nothing but there is some noise, such as a key click or breathing. Whispering still works from four words on.

## [0.1.0-beta.1] - 2026-12-28

The first version for testers.

### Added

- [Skaz on your Mac](docs/mac-app.md): how to install and use the app.
- The app asks for the microphone when it starts, not in the middle of your first Dictation. If macOS blocks the microphone, Skaz says so and opens the right page of System Settings. Before, it said "Heard only silence".
- The app can start when you log in. It is off until you turn it on in Settings.
- `mac/build.sh` builds Skaz.app and a disk image for macOS 15 and later on Apple Silicon: about 280 MB, 62 MB to download.
- Copy diagnostics in the menu: settings, Stats and recent errors as text you can send when something goes wrong. Errors are kept in a small file on this computer, also when Skaz crashes, and never contain your text.
- Only one Skaz runs at a time. Starting a second one says that Skaz is already in the menu bar.
- Stats in the menu: Dictations, time spoken, usual wait and failures for each Speech model. Only numbers, only on this computer.
- Model catalog in Settings: download, switch and delete Whisper large-v3-turbo, GigaAM v4 and Parakeet v3. GigaAM shows Live text word by word.
- Live text: the Widget shows what you have said so far while you speak. Dimmed words may still change. The clipboard still gets one full Transcription at the end. Turn it off in the menu.
- History: the last 10 Transcripts in the menu; click one to copy it again. Kept in a file only the user can read; Settings turn it off, Clear History deletes it.
- Dictation for macOS: `uv run skaz` records while you toggle or hold Option+Shift+Space, transcribes with Whisper large-v3-turbo and copies the Transcript to the clipboard. Esc cancels.
- Menu bar icon with Mode (Toggle or Hold) and Language (detect automatically, Russian, English). The choice is kept between launches. No Dock icon.
- Widget: a small panel at the top of the screen during a Dictation. It shows level bars, a timer and the microphone, then "Transcribing…" and "✓ Copied". Click it to stop, drag it to move it; Skaz remembers where.
- The menu and the terminal show which microphone records, following the system setting while Skaz runs.
- A key nobody types with, such as F13 to F20, can be the hotkey on its own, unless macOS already uses it.
- Settings window with your own hotkey: click the button and press the new keys. It needs ⌃ or ⌥, and Skaz refuses keys that apps or macOS already use, such as ⌘C or ⌃Space.
- Microphone menu: pick a microphone for Skaz only, or keep the system default. If the chosen one is not connected, Skaz uses the default.

### Changed

- If another app already uses the hotkey, Skaz starts anyway and opens Settings, instead of quitting.
- Whisper no longer keeps you waiting up to 10 s in a noisy place: usually 1 s, and as fast as before in a quiet one.
- Skaz takes less memory: about 2.0 GB instead of 3.2 with Whisper, 1.3 instead of 2.3 with GigaAM, 1.6 instead of 5.1 with Parakeet. The speed is the same.
- Whisper copies the Transcript about twice as fast for Recordings up to 30 s: about 0.5 s instead of 1 s on an M4 Pro.
- The Benchmark runs the same engines as the app and needs no extra packages. ONNX Runtime is no longer installed.
- PyTorch, numba and scipy are no longer installed: Skaz never used them. The development setup shrinks from about 1.7 GB to 0.8 GB, and Whisper loads sooner.

### Fixed

- People talking nearby no longer fill the Transcript with made-up words. Whisper now skips stretches where only others speak in another language, keeps to the languages you use, and no longer guesses when it is unsure. In a simulated cafe with Greek at the next table, word errors fell from 63-102% to 12-25%.
- If the Speech model fails during a Dictation, Skaz says so and keeps working.
- Skaz no longer freezes with the microphone on when a Dictation ends. PortAudio could deadlock while stopping.
- When Whisper gets stuck and repeats one word or syllable dozens of times, only three repeats are kept.
- A silent Recording no longer puts text Whisper invented, such as "Thank you.", on the clipboard.
- Benchmark: `skaz-bench record` and `skaz-bench run` compare Parakeet v3, Whisper large-v3-turbo and GigaAM v4 on your own voice.
- Tests with pytest, run in CI.
- Project docs: README in English and Russian, AGENTS.md, glossary, ADRs, contributing and security guides.
- CI on macOS, Windows and Linux: ruff and mypy.
- Issue forms, pull request template, CODEOWNERS and Dependabot.
