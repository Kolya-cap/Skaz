# Contributing

Skaz is an early prototype. Small, focused pull requests are the easiest to review.

## Set up

1. Install [uv](https://docs.astral.sh/uv/).
2. Run `uv sync` in the repository folder.

## Before you open a pull request

Run the check. CI runs the same steps on macOS, Windows and Linux.

```bash
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest
```

To fix formatting, run `uv run ruff format`.

## Rules

- Code follows PEP 8. Ruff enforces it.
- Use the terms from [GLOSSARY.md](GLOSSARY.md).
- No network calls except model downloads, and no telemetry. See [ADR 0002](docs/adr/0002-nothing-leaves-the-computer.md).
- Never commit audio recordings or model files.
- A new dependency needs a reason in the pull request description.
- AI-assisted changes are welcome. You are responsible for what you submit. AI coding agents follow [AGENTS.md](AGENTS.md).

## Pull requests

- Branch from `main` and open the pull request against `main`. Changes reach `main` only through pull requests with a green CI.
- Fill in the pull request template.

## Commit style

Use conventional commits with a scope: `type(scope): description`.

```
feat(hotkey): add hold mode
fix(widget): keep position after restart
docs(readme): explain model choice
```

Common types: `feat` `fix` `docs` `chore` `refactor` `test` `ci` `perf`. The scope is the area you touched.

## Issues

Use the issue forms. Report security and privacy problems privately, as described in [SECURITY.md](SECURITY.md), not in public issues.
