"""Entry point: `python -m inventory_api`."""

from __future__ import annotations

import logging
import sys

import uvicorn

from .config import ConfigError, Settings
from .logging_setup import setup_logging
from .main import create_app


def main() -> int:
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    setup_logging(settings.log_level)
    logging.getLogger("inventory_api").info(
        "starting", extra={"port": settings.port, "log_level": settings.log_level}
    )
    # uvicorn traps SIGTERM: it stops accepting connections, waits up to
    # timeout_graceful_shutdown for in-flight requests, then runs the lifespan exit.
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_config=None,
        access_log=False,
        timeout_graceful_shutdown=settings.shutdown_timeout,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
