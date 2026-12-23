"""SQLite WAL database connection manager and versioned schema migrator."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Dict, Iterator, List, Optional
import yaml

from backend.core.config import get_config


class DatabaseManager:
    """Manages SQLite connections in WAL mode and runs SQL migrations."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path: Path = db_path or get_config().db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.RLock()
        self.migrations_dir = Path(__file__).resolve().parent / "migrations"
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=15000;")
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._write_lock:
            conn = self._connect()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def initialize(self) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at TEXT NOT NULL
                );
                """
            )
            applied = {
                int(row["version"])
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }

            sql_files = sorted(self.migrations_dir.glob("*.sql"))
            for sql_file in sql_files:
                prefix = sql_file.stem.split("_", 1)[0]
                if not prefix.isdigit():
                    continue
                ver = int(prefix)
                if ver in applied:
                    continue
                script = sql_file.read_text(encoding="utf-8")
                conn.executescript(script)
                conn.execute(
                    "INSERT OR REPLACE INTO schema_migrations(version, name, applied_at) VALUES (?, ?, ?)",
                    (ver, sql_file.name, datetime.now(timezone.utc).astimezone().isoformat()),
                )

            self._seed_default_scoring_profile(conn)

    def _seed_default_scoring_profile(self, conn: sqlite3.Connection) -> None:
        cfg_path = get_config().scoring_default_path
        if not cfg_path.exists():
            return
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        profile_id = raw.get("profile_id", "atropine_scoring_v1.0")
        exists = conn.execute(
            "SELECT 1 FROM scoring_profiles WHERE profile_id = ?", (profile_id,)
        ).fetchone()
        if exists:
            return
        conn.execute(
            """
            INSERT INTO scoring_profiles(
                profile_id, version, name, mqs_config_json, lps_config_json,
                scenarios_config_json, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                profile_id,
                str(raw.get("version", "1.0.0")),
                raw.get("name", "Atropine Standard Profile v1.0"),
                json.dumps(raw.get("mqs", {}), ensure_ascii=False),
                json.dumps(raw.get("lps", {}), ensure_ascii=False),
                json.dumps(raw.get("scenarios", {}), ensure_ascii=False),
                datetime.now(timezone.utc).astimezone().isoformat(),
            ),
        )

    def list_tables(self) -> List[str]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            return [str(r["name"]) for r in rows]

    def query_all(self, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def query_one(self, sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute(sql, params).fetchone()
            return dict(row) if row else None


_db_instance: Optional[DatabaseManager] = None
_db_lock = threading.Lock()


def get_db() -> DatabaseManager:
    global _db_instance
    with _db_lock:
        if _db_instance is None:
            _db_instance = DatabaseManager()
        return _db_instance


def reset_db_for_tests(db_path: Optional[Path] = None) -> DatabaseManager:
    global _db_instance
    with _db_lock:
        _db_instance = DatabaseManager(db_path=db_path)
        return _db_instance
