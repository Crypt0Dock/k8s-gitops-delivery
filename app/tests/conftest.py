from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from inventory_api.config import Settings
from inventory_api.main import create_app


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "inventory.db"


@pytest.fixture
def client(db_path: Path) -> Iterator[TestClient]:
    # The context manager runs the lifespan, so the schema gets created.
    with TestClient(create_app(Settings(db_path=str(db_path)))) as test_client:
        yield test_client
