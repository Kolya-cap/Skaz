# Skaz

< English | [Русский](./README.ru.md) >

[![CI](https://github.com/Kolya-cap/Skaz/actions/workflows/ci.yml/badge.svg)](https://github.com/Kolya-cap/Skaz/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Local voice dictation. Press a hotkey, speak, and the text lands on your clipboard, ready to paste into any chat. Your speech is recognized on your own computer and never leaves it.

> **Status: early prototype.** On a Mac with Apple Silicon you can try dictation from the terminal, see [For developers](#for-developers). There is no app to install yet.

## How it will work

1. Press <kbd>⌥ Option</kbd> <kbd>⇧ Shift</kbd> <kbd>Space</kbd> and start speaking. On Windows and Linux the hotkey is <kbd>Ctrl</kbd> <kbd>Alt</kbd> <kbd>Space</kbd>.
2. A small widget shows that Skaz is listening. The recognized text appears in it phrase by phrase.
3. Press the hotkey again. The text is on your clipboard: paste it with <kbd>⌘ Cmd</kbd> <kbd>V</kbd>.

Press <kbd>Esc</kbd> to cancel. You can change the hotkey, or switch to hold mode, where Skaz listens while you hold the key.

Skaz lives in the menu bar. From there you pick the speech model and language, copy one of your last 10 texts again, and see your stats.

## Privacy

- Audio and text stay on your computer. Skaz goes online only to download the speech models you choose.
- No telemetry, analytics or crash reporting. Stats are plain numbers stored on your computer, and they never contain your text.
- Why we decided this: [ADR 0002](docs/adr/0002-nothing-leaves-the-computer.md).

## Platforms

macOS on Apple Silicon comes first. Windows and Linux follow later.

## Speech models

You will be able to download local speech models and switch between them. The candidates:

| Model | Expected strength |
|---|---|
| NVIDIA Parakeet TDT 0.6B v3 | Speed. 25 European languages, detects the language by itself |
| OpenAI Whisper large-v3-turbo | Russian mixed with English terms. About 99 languages |
| Sber GigaAM | Russian |

A benchmark on real voice samples will pick the default model. The app shows the languages of each model.

You can run the benchmark on your own voice. It needs a Mac with Apple Silicon and about 4 GB of disk space for the models:

```bash
uv run skaz-bench record   # read 20 phrases aloud, then say anything you like
uv run skaz-bench run      # compare the models, print a table of numbers
```

Recordings stay in `~/Skaz-samples` on your computer.

Later, an optional cleanup step will let a small local language model remove filler words and fix punctuation. It only rewrites the text: it cannot run commands or go online.

## Roadmap

1. Repository and docs (done)
2. Benchmark of speech models (done: Whisper large-v3-turbo is the default)
3. macOS app: menu bar, hotkey, widget, clipboard (now)
4. Model downloads, history, stats, live text
5. Cleanup with a local language model
6. macOS app bundle for testers
7. Windows and Linux

## For developers

You need [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Kolya-cap/Skaz.git
cd Skaz
uv sync
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest
```

Try dictation on a Mac with Apple Silicon. It runs in the terminal until the menu bar app is ready:

```bash
uv run skaz          # Option+Shift+Space to start, again to stop
uv run skaz --hold   # hold Option+Shift+Space while you speak
```

The text goes to the clipboard. The terminal shows only how many characters were copied, never the text.

- [CONTRIBUTING.md](CONTRIBUTING.md): how to send changes.
- [AGENTS.md](AGENTS.md): rules for AI coding agents. Useful for humans too.
- [GLOSSARY.md](GLOSSARY.md): the words we use.
- [docs/adr/](docs/adr/): decisions and the reasons behind them.
- Found a security or privacy problem? See [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). Speech models are downloaded separately and come with their own licenses.
