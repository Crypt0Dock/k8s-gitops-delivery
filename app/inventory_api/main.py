"""FastAPI application: host CRUD plus the endpoints Kubernetes and Prometheus use."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from enum import StrEnum

from fastapi import FastAPI, HTTPException, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field, IPvAnyAddress

from . import __version__
from .config import Settings
from .metrics import observe_requests
from .store import HostExists, HostStore, StoreUnavailable

log = logging.getLogger("inventory_api")

HOSTNAME_PATTERN = r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$"


class Environment(StrEnum):
    dev = "dev"
    staging = "staging"
    prod = "prod"


class HostFields(BaseModel):
    ip: IPvAnyAddress
    environment: Environment
    role: str | None = Field(default=None, max_length=64)


class Host(HostFields):
    hostname: str = Field(pattern=HOSTNAME_PATTERN)


def create_app(settings: Settings) -> FastAPI:
    store = HostStore(settings.db_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            store.init_schema()
            log.info("store ready", extra={"db_path": settings.db_path})
        except StoreUnavailable:
            # Stay up: /readyz will report 503 and keep the pod out of the
            # Service, which is easier to debug than a crash loop.
            log.exception("store initialisation failed")
        yield
        # uvicorn has already stopped accepting connections and drained
        # in-flight requests by the time we get here (SIGTERM handling).
        log.info("shutdown complete")

    app = FastAPI(title="inventory-api", version=__version__, lifespan=lifespan)
    app.middleware("http")(observe_requests)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        # Liveness: the process answers HTTP. Deliberately no dependency check,
        # restarting the pod would not fix a broken database.
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readyz(response: Response) -> dict[str, str]:
        try:
            store.ping()
        except StoreUnavailable as exc:
            log.warning("readiness check failed", extra={"error": str(exc)})
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "unavailable", "reason": "database"}
        return {"status": "ready"}

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/hosts", response_model=list[Host])
    def list_hosts(environment: Environment | None = None) -> list[dict[str, str | None]]:
        return store.list(environment.value if environment else None)

    @app.post("/hosts", response_model=Host, status_code=status.HTTP_201_CREATED)
    def create_host(host: Host) -> dict[str, str | None]:
        row = host.model_dump(mode="json")
        try:
            store.create(row)
        except HostExists as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"{host.hostname} already exists"
            ) from exc
        log.info("host created", extra={"hostname": host.hostname})
        return row

    @app.get("/hosts/{hostname}", response_model=Host)
    def get_host(hostname: str) -> dict[str, str | None]:
        row = store.get(hostname)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{hostname} not found")
        return row

    @app.put("/hosts/{hostname}", response_model=Host)
    def update_host(hostname: str, fields: HostFields) -> dict[str, str | None]:
        row = fields.model_dump(mode="json")
        if not store.update(hostname, row):
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{hostname} not found")
        log.info("host updated", extra={"hostname": hostname})
        return {"hostname": hostname, **row}

    @app.delete("/hosts/{hostname}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_host(hostname: str) -> None:
        if not store.delete(hostname):
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{hostname} not found")
        log.info("host deleted", extra={"hostname": hostname})

    return app
