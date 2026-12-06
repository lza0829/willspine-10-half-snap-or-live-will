from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from app.config import DB_PATH


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS devices (
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          site TEXT NOT NULL,
          active TEXT NOT NULL DEFAULT '是'
        );
        CREATE TABLE IF NOT EXISTS sessions (
          id INTEGER PRIMARY KEY,
          device_id INTEGER NOT NULL,
          client_id TEXT NOT NULL,
          state TEXT NOT NULL DEFAULT '在线',
          attached_will_id INTEGER,
          opened_at TEXT NOT NULL,
          closed_at TEXT
        );
        CREATE TABLE IF NOT EXISTS wills (
          id INTEGER PRIMARY KEY,
          device_id INTEGER NOT NULL,
          session_id INTEGER,
          topic TEXT NOT NULL,
          payload TEXT NOT NULL,
          qos INTEGER NOT NULL DEFAULT 1,
          retain TEXT NOT NULL DEFAULT '否',
          state TEXT NOT NULL DEFAULT '已附着',
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS deliveries (
          id INTEGER PRIMARY KEY,
          will_id INTEGER NOT NULL,
          session_id INTEGER NOT NULL,
          device_id INTEGER NOT NULL,
          topic TEXT NOT NULL,
          payload TEXT NOT NULL,
          state TEXT NOT NULL DEFAULT '待投',
          reason TEXT NOT NULL DEFAULT '',
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS receipts (
          id INTEGER PRIMARY KEY,
          delivery_id INTEGER NOT NULL,
          code TEXT NOT NULL,
          detail TEXT NOT NULL DEFAULT '',
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS policy (
          id INTEGER PRIMARY KEY CHECK (id = 1),
          ttl_sec INTEGER NOT NULL,
          auto_fire TEXT NOT NULL DEFAULT '是',
          void_on_reconnect TEXT NOT NULL DEFAULT '否',
          freeze TEXT NOT NULL DEFAULT '否',
          half_follow TEXT NOT NULL DEFAULT '跟起抄快照'
        );
        CREATE TABLE IF NOT EXISTS device_policy (
          device_id INTEGER PRIMARY KEY,
          ttl_sec INTEGER NOT NULL DEFAULT 300,
          auto_fire TEXT NOT NULL DEFAULT '是',
          void_on_reconnect TEXT NOT NULL DEFAULT '否',
          freeze TEXT NOT NULL DEFAULT '否',
          half_follow TEXT NOT NULL DEFAULT '跟起抄快照'
        );
        CREATE TABLE IF NOT EXISTS inflight (
          id INTEGER PRIMARY KEY,
          session_id INTEGER NOT NULL,
          kind TEXT NOT NULL,
          target TEXT NOT NULL,
          state TEXT NOT NULL,
          policy_snap TEXT NOT NULL DEFAULT '',
          device_id INTEGER NOT NULL DEFAULT 1,
          snap_auto TEXT NOT NULL DEFAULT '',
          live_auto TEXT NOT NULL DEFAULT '',
          follow_mode TEXT NOT NULL DEFAULT '',
          followed TEXT NOT NULL DEFAULT '',
          result_auto TEXT NOT NULL DEFAULT '',
          receipt_id INTEGER,
          updated_at TEXT NOT NULL DEFAULT '',
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY,
          device_id INTEGER NOT NULL,
          kind TEXT NOT NULL,
          detail TEXT NOT NULL DEFAULT '',
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS verify_proj (
          id INTEGER PRIMARY KEY,
          device_id INTEGER NOT NULL,
          kind TEXT NOT NULL,
          projection TEXT NOT NULL,
          at TEXT NOT NULL
        );
        """
    )
    _migrate(conn)


# 旧库升级：CREATE IF NOT EXISTS 不会补列，这里按需补齐半投跟钉相关列。
_MIGRATIONS = {
    "policy": [
        ("half_follow", "TEXT NOT NULL DEFAULT '跟起抄快照'"),
    ],
    "inflight": [
        ("device_id", "INTEGER NOT NULL DEFAULT 1"),
        ("snap_auto", "TEXT NOT NULL DEFAULT ''"),
        ("live_auto", "TEXT NOT NULL DEFAULT ''"),
        ("follow_mode", "TEXT NOT NULL DEFAULT ''"),
        ("followed", "TEXT NOT NULL DEFAULT ''"),
        ("result_auto", "TEXT NOT NULL DEFAULT ''"),
        ("receipt_id", "INTEGER"),
        ("updated_at", "TEXT NOT NULL DEFAULT ''"),
    ],
    "receipts": [
        ("follow_mode", "TEXT NOT NULL DEFAULT ''"),
        ("auto_fire", "TEXT NOT NULL DEFAULT ''"),
        ("inflight_id", "INTEGER"),
    ],
}


def _migrate(conn: sqlite3.Connection) -> None:
    for table, cols in _MIGRATIONS.items():
        existing = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        for name, decl in cols:
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
