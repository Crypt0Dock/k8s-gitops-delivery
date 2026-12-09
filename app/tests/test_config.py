import pytest

from inventory_api.config import ConfigError, Settings


def test_defaults() -> None:
    settings = Settings.from_env({})
    assert settings == Settings()


def test_reads_inventory_prefixed_vars() -> None:
    settings = Settings.from_env(
        {
            "INVENTORY_DB_PATH": "/data/inventory.db",
            "INVENTORY_LOG_LEVEL": "debug",
            "INVENTORY_HOST": "0.0.0.0",  # noqa: S104 - container listen address
            "INVENTORY_PORT": "9000",
            "INVENTORY_SHUTDOWN_TIMEOUT": "5",
        }
    )
    assert settings.db_path == "/data/inventory.db"
    assert settings.log_level == "DEBUG"
    assert settings.port == 9000
    assert settings.shutdown_timeout == 5


@pytest.mark.parametrize(
    "env",
    [
        {"INVENTORY_PORT": "http"},
        {"INVENTORY_PORT": "70000"},
        {"INVENTORY_LOG_LEVEL": "verbose"},
        {"INVENTORY_SHUTDOWN_TIMEOUT": "soon"},
    ],
)
def test_invalid_values_raise(env: dict[str, str]) -> None:
    with pytest.raises(ConfigError):
        Settings.from_env(env)
