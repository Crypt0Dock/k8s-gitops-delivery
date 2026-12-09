"""Settings read from INVENTORY_* environment variables."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR"})


class ConfigError(ValueError):
    """Raised when an environment variable has an invalid value."""


def _int(env: Mapping[str, str], key: str, default: int) -> int:
    raw = env.get(key)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{key} must be an integer, got {raw!r}") from exc


@dataclass(frozen=True)
class Settings:
    db_path: str = "inventory.db"
    log_level: str = "INFO"
    host: str = "127.0.0.1"
    port: int = 8000
    shutdown_timeout: int = 20

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        log_level = env.get("INVENTORY_LOG_LEVEL", cls.log_level).upper()
        if log_level not in LOG_LEVELS:
            raise ConfigError(f"INVENTORY_LOG_LEVEL must be one of {sorted(LOG_LEVELS)}")
        port = _int(env, "INVENTORY_PORT", cls.port)
        if not 1 <= port <= 65535:
            raise ConfigError(f"INVENTORY_PORT out of range: {port}")
        return cls(
            db_path=env.get("INVENTORY_DB_PATH", cls.db_path),
            log_level=log_level,
            host=env.get("INVENTORY_HOST", cls.host),
            port=port,
            shutdown_timeout=_int(env, "INVENTORY_SHUTDOWN_TIMEOUT", cls.shutdown_timeout),
        )
