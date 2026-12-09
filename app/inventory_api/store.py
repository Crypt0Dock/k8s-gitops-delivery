"""SQLite-backed host store.

A new connection per call keeps this safe with FastAPI's threadpool without
any locking of our own; SQLite connections are cheap for a local file.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS hosts (
    hostname    TEXT PRIMARY KEY,
    ip          TEXT NOT NULL,
    environment TEXT NOT NULL,
    role        TEXT
)
"""
_COLUMNS = ("hostname", "ip", "environment", "role")


class StoreUnavailable(RuntimeError):
    """The database file cannot be opened or queried."""


class HostExists(Exception):
    """A host with this hostname is already registered."""


class HostStore:
    def __init__(self, path: str) -> None:
        self._path = Path(path).resolve()

    @contextmanager
    def _connect(self, create: bool = False) -> Iterator[sqlite3.Connection]:
        # mode=rw refuses to create a missing file: if the volume disappears we
        # want readiness to fail, not to silently start over with an empty DB.
        mode = "rwc" if create else "rw"
        try:
            conn = sqlite3.connect(f"{self._path.as_uri()}?mode={mode}", uri=True, timeout=5)
        except sqlite3.Error as exc:
            raise StoreUnavailable(f"cannot open {self._path}: {exc}") from exc
        conn.row_factory = sqlite3.Row
        with closing(conn), conn:
            yield conn

    def init_schema(self) -> None:
        try:
            with self._connect(create=True) as conn:
                conn.execute(_SCHEMA)
        except sqlite3.Error as exc:
            raise StoreUnavailable(f"cannot initialise {self._path}: {exc}") from exc

    def ping(self) -> None:
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1 FROM hosts LIMIT 1").fetchall()
        except sqlite3.Error as exc:
            raise StoreUnavailable(str(exc)) from exc

    def list(self, environment: str | None = None) -> list[dict[str, Any]]:
        query, params = "SELECT * FROM hosts", ()
        if environment is not None:
            query, params = query + " WHERE environment = ?", (environment,)
        with self._connect() as conn:
            return [dict(row) for row in conn.execute(query + " ORDER BY hostname", params)]

    def get(self, hostname: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM hosts WHERE hostname = ?", (hostname,)).fetchone()
        return dict(row) if row else None

    def create(self, host: dict[str, Any]) -> None:
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO hosts (hostname, ip, environment, role) VALUES (?, ?, ?, ?)",
                    tuple(host.get(col) for col in _COLUMNS),
                )
        except sqlite3.IntegrityError as exc:
            raise HostExists(host["hostname"]) from exc

    def update(self, hostname: str, host: dict[str, Any]) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE hosts SET ip = ?, environment = ?, role = ? WHERE hostname = ?",
                (host["ip"], host["environment"], host.get("role"), hostname),
            )
        return cur.rowcount == 1

    def delete(self, hostname: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM hosts WHERE hostname = ?", (hostname,))
        return cur.rowcount == 1
