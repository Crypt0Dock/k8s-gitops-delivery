import json
import logging
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from inventory_api.config import Settings
from inventory_api.logging_setup import JsonFormatter
from inventory_api.main import create_app


def test_healthz(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}


def test_readyz_ok(client: TestClient) -> None:
    resp = client.get("/readyz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ready"}


def test_readyz_fails_when_database_disappears(client: TestClient, db_path: Path) -> None:
    db_path.unlink()
    resp = client.get("/readyz")
    assert resp.status_code == 503
    assert resp.json()["reason"] == "database"
    # liveness must not follow readiness: a restart would not bring the file back
    assert client.get("/healthz").status_code == 200


def test_app_starts_even_if_store_cannot_be_initialised(tmp_path: Path) -> None:
    missing_dir = tmp_path / "does-not-exist" / "inventory.db"
    with TestClient(create_app(Settings(db_path=str(missing_dir)))) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/readyz").status_code == 503


def test_metrics_use_route_template_not_raw_path(client: TestClient) -> None:
    client.get("/hosts/some-host-that-does-not-exist")
    body = client.get("/metrics").text
    assert 'http_requests_total{method="GET",route="/hosts/{hostname}",status="404"}' in body
    assert "some-host-that-does-not-exist" not in body
    assert "http_request_duration_seconds_bucket" in body


def test_unmatched_route_is_labelled(client: TestClient) -> None:
    client.get("/no/such/path")
    assert 'route="unmatched",status="404"' in client.get("/metrics").text


def test_json_formatter_includes_extra_fields() -> None:
    record = logging.makeLogRecord(
        {"name": "t", "levelname": "INFO", "msg": "request", "status": 201}
    )
    line = json.loads(JsonFormatter().format(record))
    assert line["msg"] == "request"
    assert line["status"] == 201
    assert "ts" in line


def test_json_formatter_drops_uvicorn_color_message() -> None:
    record = logging.makeLogRecord(
        {"msg": "Started server process", "color_message": "\x1b[36mStarted\x1b[0m"}
    )
    assert "color_message" not in json.loads(JsonFormatter().format(record))


def test_json_formatter_includes_exception() -> None:
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        record = logging.LogRecord("t", logging.ERROR, __file__, 1, "failed", None, None)
        record.exc_info = sys.exc_info()
    line = json.loads(JsonFormatter().format(record))
    assert "RuntimeError: boom" in line["exc"]


@pytest.mark.parametrize("path", ["/healthz", "/readyz", "/metrics"])
def test_ops_endpoints_hidden_from_openapi(client: TestClient, path: str) -> None:
    assert path not in client.get("/openapi.json").json()["paths"]
