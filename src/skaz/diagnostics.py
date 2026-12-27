"""The error log, and the text "Copy diagnostics" puts on the clipboard.

Both stay on this computer until the user sends them. Never put Transcript
text here (AGENTS.md).
"""

import faulthandler
import logging
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

from skaz.stats import Summary

NAME = "errors.log"
SHOWN = 4000  # characters of the log in the diagnostics, the newest ones
# Their messages come from the system and from MLX. Any other message could
# quote dictated text, as the one of KeyError does, so it is left out.
SAFE = (OSError, RuntimeError, MemoryError)

_log = logging.getLogger("skaz.errors")
_log.propagate = False
_log.addHandler(logging.NullHandler())


def record(what: str, error: BaseException) -> None:
    """Write down where in the code an error happened."""
    kind = type(error).__name__
    if isinstance(error, SAFE) or kind == "PortAudioError":
        kind += f": {error}"
    frames = "".join(traceback.format_tb(error.__traceback__))
    _log.error("%s: %s\n%s", what, kind, frames)


def start(folder: Path) -> None:
    """Log every error nobody handles, and crashes of native code."""
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        folder / NAME, maxBytes=100_000, backupCount=1, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    _log.addHandler(handler)

    # A native crash ends Python at once, so faulthandler writes to a file
    # of its own and the next start moves it to the log.
    crash = folder / "crash.log"
    if crash.exists() and (text := crash.read_text("utf-8", "replace")):
        # The rest is a long list of every compiled module.
        text = text.partition("Extension modules:")[0]
        _log.error("Skaz crashed the last time\n%s", text)
    faulthandler.enable(crash.open("w", encoding="utf-8"))

    show, show_in_thread = sys.excepthook, threading.excepthook

    def on_error(
        kind: type[BaseException],
        error: BaseException,
        trace: TracebackType | None,
    ) -> None:
        record("Unexpected error", error)
        show(kind, error, trace)

    def on_thread_error(args: threading.ExceptHookArgs) -> None:
        if args.exc_value:
            record("Unexpected error in a thread", args.exc_value)
        show_in_thread(args)

    sys.excepthook, threading.excepthook = on_error, on_thread_error


def report(facts: list[str], stats: list[Summary], folder: Path) -> str:
    """Everything a developer needs to help, for the user to send by hand."""
    lines = [*facts, "", "Stats:"]
    lines += [
        f"{row.model}: {row.dictations} Dictations, {row.speech:.0f} s spoken,"
        f" usual wait {row.wait:.1f} s, {row.nothing} empty,"
        f" {row.failed} failed"
        for row in stats
    ] or ["none"]
    try:
        log = (folder / NAME).read_text("utf-8", "replace")[-SHOWN:].strip()
    except OSError:
        log = ""
    lines += ["", "Errors:", log or "none"]
    # Paths would show the name of the user.
    return "\n".join(lines).replace(str(Path.home()), "~")
