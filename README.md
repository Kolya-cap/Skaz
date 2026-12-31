# Skaz

< English | [Русский](./README.ru.md) >

[![CI](https://github.com/Kolya-cap/Skaz/actions/workflows/ci.yml/badge.svg)](https://github.com/Kolya-cap/Skaz/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Local voice dictation. Press a hotkey, speak, and the text lands on your clipboard, ready to paste into any chat. Your speech is recognized on your own computer and never leaves it.

> **Status: test version.** You can install the app on a Mac with Apple Silicon and macOS 15 or later. [Skaz on your Mac](docs/mac-app.md) shows how.

## How it will work

1. Press <kbd>⌥ Option</kbd> <kbd>⇧ Shift</kbd> <kbd>Space</kbd> and start speaking.
2. A small widget shows that Skaz is listening. The recognized text appears in it phrase by phrase.
3. Press the hotkey again. The text is on your clipboard: paste it with <kbd>⌘ Cmd</kbd> <kbd>V</kbd>.

Press <kbd>Esc</kbd> to cancel. You can change the hotkey, or switch to hold mode, where Skaz listens while you hold the key.

Skaz lives in the menu bar. From there you pick the speech model and language, copy one of your last 10 texts again, and see your stats. The app can also start when you log in: turn that on in Settings.

## Privacy

- Audio and text stay on your computer. Skaz goes online only to download speech models: the default one on first launch, others when you click Download.
- History keeps your last 10 texts so you can copy one again. It lives in a file only you can read, in `~/Library/Application Support/Skaz`. Clear it in the menu or turn it off in Settings.
- No telemetry, analytics or crash reporting. Stats are plain numbers in `~/Library/Application Support/Skaz`, and they never contain your text. See and clear them in the menu.
- Errors go to `errors.log` in the same folder, without your text. **Copy diagnostics** in the menu copies them with your settings and stats, so you can send them when you ask for help. Skaz itself sends nothing.
- Why we decided this: [ADR 0002](docs/adr/0002-nothing-leaves-the-computer.md).

## Platforms

Skaz runs only on Macs with Apple Silicon. On other computers try [Handy](https://github.com/cjpais/Handy): it is free, open source and works offline too. Why only Macs: [ADR 0005](docs/adr/0005-mac-only.md).

## Speech models

Pick a model in Settings: download it, switch to it, delete it. Only one is loaded at a time.

| Model | Good at | Languages | Download |
|---|---|---|---|
| OpenAI Whisper large-v3-turbo (default) | Accuracy, English terms in Russian speech | About 99 | 1.6 GB |
| Sber GigaAM v4 | Live text word by word, speed, voices in the background | Russian, English | 0.5 GB |
| NVIDIA Parakeet TDT 0.6B v3 | Speed, many languages | 25, with Greek and Slovak | 2.5 GB |

You can run the benchmark on your own voice. It needs a Mac with Apple Silicon and about 5 GB of disk space for the models:

```bash
uv run skaz-bench record   # read 20 phrases aloud, then say anything you like
uv run skaz-bench run      # compare the models, print a table of numbers
```

Recordings stay in `~/Skaz-samples` on your computer.

Later, an optional cleanup step will let a small local language model remove filler words and fix punctuation. It only rewrites the text: it cannot run commands or go online.

## Roadmap

1. Repository and docs (done)
2. Benchmark of speech models (done: Whisper large-v3-turbo is the default)
3. macOS app: menu bar, hotkey, widget, clipboard (done)
4. Model downloads, history, stats, live text (done)
5. Cleanup with a local language model (paused: the small model we tried missed too much)
6. macOS app for testers (now): 4-bit Whisper inside the app, unloading the model when idle, a build with the new macOS SDK
7. Glass widget on the current code, then we decide whether a Swift prototype is needed
8. The rest of the look: one style for the whole app ([#24](https://github.com/Kolya-cap/Skaz/issues/24)), settings in the window instead of the menu ([#17](https://github.com/Kolya-cap/Skaz/issues/17)), a widget that grows out of the menu bar ([#9](https://github.com/Kolya-cap/Skaz/issues/9))

## For developers

You need [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Kolya-cap/Skaz.git
cd Skaz
uv sync
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest
```

To try your changes on a Mac with Apple Silicon, quit the Skaz app if it runs and start Skaz from the terminal:

```bash
uv run skaz
```

Skaz appears in the menu bar as a ring. Press Option+Shift+Space, speak, and press it again: the text goes to the clipboard. While you speak, a small panel at the top of the screen shows the sound level and the text so far (Live text in the menu turns the text off); click it to stop, or drag it elsewhere. The menu shows which microphone records, and you can pick another one just for Skaz, for example the MacBook microphone while you listen on AirPods. There you can also switch to holding the keys while you speak and pick the language. To use another hotkey, open Settings… in the menu.

To build the app yourself, run this on a Mac with Apple Silicon. It writes `Skaz.app` and a disk image to `dist`:

```bash
mac/make-certificate.sh   # once; without it macOS asks for the microphone after every build
mac/build.sh
```

To keep Skaz running after you close the terminal, start it in the background instead. Quit it from its menu.

```bash
nohup uv run skaz > /tmp/skaz.log 2>&1 & disown
```

Only one Skaz runs at a time: a second one says so and quits. The terminal and the log show only how many characters were copied, never the text.

- [CONTRIBUTING.md](CONTRIBUTING.md): how to send changes.
- [AGENTS.md](AGENTS.md): rules for AI coding agents. Useful for humans too.
- [GLOSSARY.md](GLOSSARY.md): the words we use.
- [docs/adr/](docs/adr/): decisions and the reasons behind them.
- Found a security or privacy problem? See [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). Speech models are downloaded separately under their own licenses: Whisper by OpenAI (MIT), GigaAM by Sber (MIT), [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) by NVIDIA (CC-BY-4.0).
