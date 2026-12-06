from __future__ import annotations
from datetime import datetime, timezone
from app.db import db, init_schema


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure_device_policy(conn) -> None:
    """每个端都有一格规钉，缺了就按全局规钉补一档。"""
    base = conn.execute("SELECT * FROM policy WHERE id=1").fetchone()
    defaults = (
        (_row(base, "ttl_sec", 300), _row(base, "auto_fire", "是"),
         _row(base, "void_on_reconnect", "否"), _row(base, "freeze", "否"),
         _row(base, "half_follow", "跟起抄快照"))
        if base is not None
        else (300, "是", "否", "否", "跟起抄快照")
    )
    dev_ids = [r["id"] for r in conn.execute("SELECT id FROM devices").fetchall()]
    have = {r["device_id"] for r in conn.execute("SELECT device_id FROM device_policy").fetchall()}
    for dev in dev_ids:
        if dev in have:
            continue
        conn.execute(
            "INSERT INTO device_policy(device_id, ttl_sec, auto_fire, void_on_reconnect, freeze, half_follow)"
            " VALUES (?,?,?,?,?,?)",
            (dev, *defaults),
        )


def _row(row_, key: str, fallback):
    try:
        return row_[key]
    except (KeyError, IndexError, TypeError):
        return fallback


def seed_if_empty() -> None:
    with db() as conn:
        init_schema(conn)
        n = conn.execute("SELECT COUNT(*) AS c FROM devices").fetchone()["c"]
        if not n:
            _seed_base(conn)
        _ensure_device_policy(conn)


def _seed_base(conn) -> None:
    t = now()
    conn.executemany(
        "INSERT INTO devices(id, name, site, active) VALUES (?,?,?,?)",
        [
            (1, "边端甲", "仓东", "是"),
            (2, "边端乙", "仓西", "是"),
            (3, "边端丙", "仓北", "是"),
        ],
    )
    conn.execute(
        "INSERT INTO policy(id, ttl_sec, auto_fire, void_on_reconnect, freeze, half_follow)"
        " VALUES (1, 300, '是', '否', '否', '跟起抄快照')"
    )
    conn.execute(
        "INSERT INTO sessions(id, device_id, client_id, state, attached_will_id, opened_at) VALUES (1, 1, 'cli-jia-01', '在线', NULL, ?)",
        (t,),
    )
    conn.execute(
        "INSERT INTO sessions(id, device_id, client_id, state, attached_will_id, opened_at) VALUES (2, 2, 'cli-yi-01', '在线', NULL, ?)",
        (t,),
    )
    conn.execute(
        "INSERT INTO wills(id, device_id, session_id, topic, payload, qos, retain, state, at) VALUES (1, 1, 1, 'edge/jia/lwt', 'offline-jia', 1, '否', '已附着', ?)",
        (t,),
    )
    conn.execute("UPDATE sessions SET attached_will_id=1 WHERE id=1")
    conn.execute(
        "INSERT INTO verify_proj(id, device_id, kind, projection, at) VALUES (1, 1, '会话册', '甲在线且遗言已附着', ?)",
        (t,),
    )
    conn.execute(
        "INSERT INTO events(device_id, kind, detail, at) VALUES (1, '种子', '会话甲附着遗言格1', ?)",
        (t,),
    )
