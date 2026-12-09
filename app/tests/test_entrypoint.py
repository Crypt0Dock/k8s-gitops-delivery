import json
import logging

import pytest

from inventory_api import __main__ as entrypoint
from inventory_api.logging_setup import setup_logging


def test_invalid_config_exits_with_code_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("INVENTORY_PORT", "not-a-port")
    assert entrypoint.main() == 2
    assert "INVENTORY_PORT" in capsys.readouterr().err


def test_main_hands_settings_to_uvicorn(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    monkeypatch.setattr(entrypoint.uvicorn, "run", lambda app, **kw: captured.update(kw))
    monkeypatch.setenv("INVENTORY_PORT", "9123")
    monkeypatch.setenv("INVENTORY_SHUTDOWN_TIMEOUT", "7")

    assert entrypoint.main() == 0
    assert captured["port"] == 9123
    assert captured["timeout_graceful_shutdown"] == 7
    assert captured["log_config"] is None


def test_setup_logging_emits_json(capsys: pytest.CaptureFixture[str]) -> None:
    setup_logging("INFO")
    logging.getLogger("uvicorn.error").info("hello")
    line = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert line["logger"] == "uvicorn.error"
    assert line["msg"] == "hello"
