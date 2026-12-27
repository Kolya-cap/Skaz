"""Nothing leaves the computer (ADR 0002)."""

import ast
import socket
from pathlib import Path

import pytest

import skaz
from skaz import models

ONLINE = {
    "aiohttp",
    "asyncio",
    "ftplib",
    "http",
    "httpx",
    "huggingface_hub",
    "requests",
    "smtplib",
    "socket",
    "ssl",
    "urllib",
    "webbrowser",
}
ONLINE_QT = {"QtNetwork", "QtWebSockets", "QtWebEngineCore"}


def imported(source: str) -> set[str]:
    """Every name a module imports, split at the dots."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
                names.update(ONLINE_QT & set(alias.name.split(".")))
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
            parts = {*node.module.split("."), *(a.name for a in node.names)}
            names.update(ONLINE_QT & parts)
    return names


def test_only_the_models_module_can_go_online() -> None:
    package = Path(skaz.__file__).parent
    found = {
        file.name
        for file in package.rglob("*.py")
        if imported(file.read_text("utf-8")) & (ONLINE | ONLINE_QT)
    }
    assert found == {"models.py"}


def test_looking_for_downloaded_models_stays_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = []

    def refuse(*args: object, **_: object) -> None:
        attempts.append(args)
        raise OSError("no network in this test")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    for model in models.CATALOG.values():
        models.find(model)
    assert attempts == []
