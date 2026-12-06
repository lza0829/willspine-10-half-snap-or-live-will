from __future__ import annotations
from app.db import db
from app.services.common import now, row, rows

FOLLOW_SNAP = "跟起抄快照"
FOLLOW_LIVE = "跟现钉"
FOLLOW_MODES = (FOLLOW_SNAP, FOLLOW_LIVE)
_FOLLOW_LABEL = {FOLLOW_SNAP: "起抄快照", FOLLOW_LIVE: "现钉"}


def _device_policy(conn, device_id: int) -> dict:
    """取某端的规钉；缺格就按全局规钉补一档，保证半投跟钉口径每端独立。"""
    r = conn.execute(
        "SELECT * FROM device_policy WHERE device_id=?", (device_id,)
    ).fetchone()
    if r is None:
        g = conn.execute("SELECT * FROM policy WHERE id=1").fetchone()
        base = (
            (g["ttl_sec"], g["auto_fire"], g["void_on_reconnect"], g["freeze"], g["half_follow"])
            if g is not None
            else (300, "是", "否", "否", FOLLOW_SNAP)
        )
        conn.execute(
            "INSERT INTO device_policy(device_id, ttl_sec, auto_fire, void_on_reconnect, freeze, half_follow)"
            " VALUES (?,?,?,?,?,?)",
            (device_id, *base),
        )
        r = conn.execute(
            "SELECT * FROM device_policy WHERE device_id=?", (device_id,)
        ).fetchone()
    return row(r)


def _follow_label(mode: str) -> str:
    return _FOLLOW_LABEL.get(mode, mode or "-")


def overview(device_id: int = 1) -> dict:
    with db() as conn:
        d = row(conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone())
        pol = _device_policy(conn, device_id)
        online = conn.execute(
            "SELECT COUNT(*) AS c FROM sessions WHERE device_id=? AND state='在线'",
            (device_id,),
        ).fetchone()["c"]
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state='待投'",
            (device_id,),
        ).fetchone()["c"]
        wills = conn.execute(
            "SELECT COUNT(*) AS c FROM wills WHERE device_id=? AND state='已附着'",
            (device_id,),
        ).fetchone()["c"]
        return {
            "端": d,
            "规钉": pol,
            "在线会话": online,
            "待投条数": pending,
            "附着遗言": wills,
        }


def list_devices() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM devices ORDER BY id").fetchall())


def list_sessions(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 60").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM sessions WHERE device_id=? ORDER BY id DESC LIMIT 60",
                (device_id,),
            ).fetchall()
        )


def open_session(device_id: int, client_id: str) -> dict:
    with db() as conn:
        pol = _device_policy(conn, device_id)
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒开", "说明": "规钉冻结中"}
        cur = conn.execute(
            "INSERT INTO sessions(device_id, client_id, state, attached_will_id, opened_at) VALUES (?,?,?,?,?)",
            (device_id, client_id, "在线", None, now()),
        )
        sid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "开会话", f"{client_id}#{sid}", now()),
        )
        return row(conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone())


def list_wills(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM wills ORDER BY id DESC LIMIT 60").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM wills WHERE device_id=? ORDER BY id DESC LIMIT 60",
                (device_id,),
            ).fetchall()
        )


def attach_will(session_id: int, topic: str, payload: str, qos: int = 1, retain: str = "否") -> dict:
    with db() as conn:
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在"}
        pol = _device_policy(conn, sess["device_id"])
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒附", "说明": "规钉冻结中"}
        if sess["state"] != "在线":
            return {"结果": "拒附", "说明": "仅在线会话可附着遗言"}
        cur = conn.execute(
            "INSERT INTO wills(device_id, session_id, topic, payload, qos, retain, state, at) VALUES (?,?,?,?,?,?,?,?)",
            (sess["device_id"], session_id, topic, payload, qos, retain, "已附着", now()),
        )
        wid = cur.lastrowid
        conn.execute("UPDATE sessions SET attached_will_id=? WHERE id=?", (wid, session_id))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "附着", f"会话{session_id}->遗言{wid}:{topic}", now()),
        )
        return row(conn.execute("SELECT * FROM wills WHERE id=?", (wid,)).fetchone())


def mark_offline(session_id: int, abnormal: bool = True) -> dict:
    with db() as conn:
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在"}
        pol = _device_policy(conn, sess["device_id"])
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒断", "说明": "规钉冻结中"}
        if sess["state"] != "在线":
            return {"结果": "已离线", "会话": sess}
        reason = "异常断开" if abnormal else "主动卸线"
        conn.execute(
            "UPDATE sessions SET state=?, closed_at=? WHERE id=?",
            ("离线", now(), session_id),
        )
        delivery = None
        if abnormal and pol.get("auto_fire") == "是" and sess.get("attached_will_id"):
            will = row(
                conn.execute("SELECT * FROM wills WHERE id=?", (sess["attached_will_id"],)).fetchone()
            )
            if will and will["state"] == "已附着":
                cur = conn.execute(
                    "INSERT INTO deliveries(will_id, session_id, device_id, topic, payload, state, reason, at) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        will["id"],
                        session_id,
                        sess["device_id"],
                        will["topic"],
                        will["payload"],
                        "待投",
                        reason,
                        now(),
                    ),
                )
                did = cur.lastrowid
                conn.execute(
                    "UPDATE wills SET state=? WHERE id=?",
                    ("待投", will["id"]),
                )
                delivery = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
        elif not abnormal and sess.get("attached_will_id"):
            conn.execute(
                "UPDATE wills SET state=? WHERE id=?",
                ("卸线作废", sess["attached_will_id"]),
            )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "离线", f"会话{session_id}:{reason}", now()),
        )
        sess2 = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        return {"结果": "已离线", "会话": sess2, "投递": delivery, "原因": reason}


def list_deliveries(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM deliveries ORDER BY id DESC LIMIT 80").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM deliveries WHERE device_id=? ORDER BY id DESC LIMIT 80",
                (device_id,),
            ).fetchall()
        )


def flush_delivery(delivery_id: int) -> dict:
    """整趟冲投。半投进行中的投递不能在此直接冲成功，须先到半投途收口。"""
    with db() as conn:
        d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        if not d:
            return {"结果": "无投递", "说明": f"投递{delivery_id}不存在"}
        pol = _device_policy(conn, d["device_id"])
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒投", "说明": "规钉冻结中"}
        live = row(
            conn.execute(
                "SELECT * FROM inflight WHERE target=? AND state='进行中' ORDER BY id DESC LIMIT 1",
                (f"delivery:{delivery_id}",),
            ).fetchone()
        )
        if d["state"] == "半投" or live:
            return {
                "结果": "半投未收口",
                "说明": "投递在半投途进行中，须先收口或放弃，不能整冲",
                "半投": live,
                "投递": d,
            }
        if d["state"] != "待投":
            return {"结果": "不可投", "投递": d}
        conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("已投", delivery_id))
        conn.execute(
            "UPDATE wills SET state=? WHERE id=?",
            ("已投", d["will_id"]),
        )
        cur = conn.execute(
            "INSERT INTO receipts(delivery_id, code, detail, at) VALUES (?,?,?,?)",
            (delivery_id, "OK", f"主题{d['topic']}", now()),
        )
        rid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (d["device_id"], "投递", f"投递{delivery_id}->收条{rid}", now()),
        )
        return {
            "结果": "已投",
            "投递": row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()),
            "收条": row(conn.execute("SELECT * FROM receipts WHERE id=?", (rid,)).fetchone()),
        }


def void_delivery(delivery_id: int, reason: str = "作废") -> dict:
    with db() as conn:
        d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        if not d:
            return {"结果": "无投递"}
        if d["state"] not in ("待投", "半投"):
            return {"结果": "不可作废", "投递": d}
        conn.execute(
            "UPDATE deliveries SET state=?, reason=? WHERE id=?",
            ("作废", reason, delivery_id),
        )
        conn.execute("UPDATE wills SET state=? WHERE id=?", ("作废", d["will_id"]))
        # 若这条投递还挂在进行中的半投，一并落空，不留半截。
        conn.execute(
            "UPDATE inflight SET state='放弃', snap_auto='', live_auto='', follow_mode='',"
            " followed='', result_auto='', updated_at=?"
            " WHERE target=? AND state='进行中'",
            (now(), f"delivery:{delivery_id}"),
        )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (d["device_id"], "作废投递", f"投递{delivery_id}:{reason}", now()),
        )
        return {
            "结果": "已作废",
            "投递": row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()),
        }


def list_receipts(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(
                conn.execute(
                    """
                    SELECT r.* FROM receipts r
                    JOIN deliveries d ON d.id = r.delivery_id
                    ORDER BY r.id DESC LIMIT 80
                    """
                ).fetchall()
            )
        return rows(
            conn.execute(
                """
                SELECT r.* FROM receipts r
                JOIN deliveries d ON d.id = r.delivery_id
                WHERE d.device_id=?
                ORDER BY r.id DESC LIMIT 80
                """,
                (device_id,),
            ).fetchall()
        )


def reconnect(session_id: int, new_client_id: str | None = None) -> dict:
    with db() as conn:
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话"}
        pol = _device_policy(conn, sess["device_id"])
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒连", "说明": "规钉冻结中"}
        void_flag = pol.get("void_on_reconnect") == "是"
        pending = rows(
            conn.execute(
                "SELECT * FROM deliveries WHERE session_id=? AND state='待投'",
                (session_id,),
            ).fetchall()
        )
        actions = []
        if void_flag:
            for p in pending:
                conn.execute(
                    "UPDATE deliveries SET state=?, reason=? WHERE id=?",
                    ("作废", "重连作废", p["id"]),
                )
                conn.execute("UPDATE wills SET state=? WHERE id=?", ("作废", p["will_id"]))
                actions.append({"投递ID": p["id"], "动作": "作废"})
        else:
            for p in pending:
                actions.append({"投递ID": p["id"], "动作": "仍待投"})
        cid = new_client_id or sess["client_id"]
        cur = conn.execute(
            "INSERT INTO sessions(device_id, client_id, state, attached_will_id, opened_at) VALUES (?,?,?,?,?)",
            (sess["device_id"], cid, "在线", None, now()),
        )
        new_sid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (
                sess["device_id"],
                "重连",
                f"旧{session_id}->新{new_sid};void={void_flag};pending={len(pending)}",
                now(),
            ),
        )
        return {
            "结果": "已重连",
            "旧会话": session_id,
            "新会话": row(conn.execute("SELECT * FROM sessions WHERE id=?", (new_sid,)).fetchone()),
            "规钉作废": "是" if void_flag else "否",
            "待投处置": actions,
        }


def get_policy(device_id: int = 1) -> dict:
    with db() as conn:
        return _device_policy(conn, device_id)


def set_policy(device_id: int = 1, **kwargs) -> dict:
    allowed = {"ttl_sec", "auto_fire", "void_on_reconnect", "freeze", "half_follow"}
    fields = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
    if "half_follow" in fields and fields["half_follow"] not in FOLLOW_MODES:
        # 半投跟钉只收两档，混用一律拒存，避免收口口径乱掉。
        return {"结果": "拒存", "说明": "半投跟钉只可「跟起抄快照」或「跟现钉」，不能两档兼收"}
    with db() as conn:
        _device_policy(conn, device_id)  # 确保该端有格
        if fields:
            sets = ", ".join(f"{k}=?" for k in fields)
            conn.execute(
                f"UPDATE device_policy SET {sets} WHERE device_id=?",
                (*fields.values(), device_id),
            )
        pol = row(
            conn.execute(
                "SELECT * FROM device_policy WHERE device_id=?", (device_id,)
            ).fetchone()
        )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "规钉", f"端{device_id}:{fields}", now()),
        )
        return pol


def _inflight_view(conn, hid: int) -> dict:
    inf = row(conn.execute("SELECT * FROM inflight WHERE id=?", (hid,)).fetchone())
    if not inf:
        return {}
    pol = _device_policy(conn, inf["device_id"])
    inf["起抄钉"] = inf.get("snap_auto", "")
    inf["现钉"] = inf.get("live_auto", "")
    inf["现规钉"] = pol.get("auto_fire", "")
    inf["跟钉口径"] = pol.get("half_follow", "")
    return inf


def list_inflight_view(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        return [_inflight_view(conn, r["id"]) for r in _inflight_raw(conn, device_id)]


def _inflight_raw(conn, device_id: int | None = None):
    if device_id is None:
        return conn.execute("SELECT id FROM inflight ORDER BY id DESC LIMIT 40").fetchall()
    return conn.execute(
        "SELECT id FROM inflight WHERE device_id=? ORDER BY id DESC LIMIT 40",
        (device_id,),
    ).fetchall()


def list_inflight(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM inflight ORDER BY id DESC LIMIT 40").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM inflight WHERE device_id=? ORDER BY id DESC LIMIT 40",
                (device_id,),
            ).fetchall()
        )


def half_start(
    session_id: int | None = None,
    kind: str = "投递",
    delivery_id: int | None = None,
    device_id: int | None = None,
) -> dict:
    with db() as conn:
        delivery = None
        if delivery_id is not None:
            delivery = row(
                conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()
            )
            if not delivery:
                return {"结果": "无投递", "说明": f"投递{delivery_id}不存在"}
            session_id = delivery["session_id"]
            device_id = delivery["device_id"]
            live0 = row(
                conn.execute(
                    "SELECT * FROM inflight WHERE target=? AND state='进行中' ORDER BY id DESC LIMIT 1",
                    (f"delivery:{delivery_id}",),
                ).fetchone()
            )
            if live0:
                return {
                    "结果": "半投重叠",
                    "说明": f"目标delivery:{delivery_id}已有一趟进行中半投{live0['id']}，不能叠第二趟",
                    "半投": _inflight_view(conn, live0["id"]),
                }
            if delivery["state"] != "待投":
                return {"结果": "不可半投", "说明": f"投递{delivery_id}当前为{delivery['state']}", "投递": delivery}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在"}
        device_id = device_id or sess["device_id"]
        pol = _device_policy(conn, device_id)
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒半投", "说明": "规钉冻结中"}
        if delivery is None:
            delivery = row(
                conn.execute(
                    "SELECT * FROM deliveries WHERE session_id=? AND state='待投' ORDER BY id LIMIT 1",
                    (session_id,),
                ).fetchone()
            )
        target = f"delivery:{delivery['id']}" if delivery else f"session:{session_id}"
        live = row(
            conn.execute(
                "SELECT * FROM inflight WHERE target=? AND state='进行中' ORDER BY id DESC LIMIT 1",
                (target,),
            ).fetchone()
        )
        if live:
            return {
                "结果": "半投重叠",
                "说明": f"目标{target}已有一趟进行中半投{live['id']}，不能叠第二趟",
                "半投": live,
            }
        snap_auto = pol.get("auto_fire", "")
        policy_snap = (
            f"ttl={pol['ttl_sec']};auto={snap_auto};void={pol['void_on_reconnect']};"
            f"follow={pol.get('half_follow', '')}"
        )
        cur = conn.execute(
            "INSERT INTO inflight(session_id, kind, target, state, policy_snap, device_id,"
            " snap_auto, live_auto, follow_mode, followed, result_auto, receipt_id, updated_at, at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                session_id,
                kind,
                target,
                "进行中",
                policy_snap,
                device_id,
                snap_auto,
                "",
                "",
                "",
                "",
                None,
                now(),
                now(),
            ),
        )
        hid = cur.lastrowid
        if delivery:
            conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("半投", delivery["id"]))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "半投起", f"inflight{hid}:{target} 起抄钉={snap_auto}", now()),
        )
        return _inflight_view(conn, hid)


def half_recite(inflight_id: int) -> dict:
    """抄现钉：把当前已存规钉的自动投递取值原样抄进第二格。"""
    with db() as conn:
        inf = row(conn.execute("SELECT * FROM inflight WHERE id=?", (inflight_id,)).fetchone())
        if not inf:
            return {"结果": "无半投"}
        if inf["state"] != "进行中":
            return {"结果": "不可抄", "半投": inf}
        pol = _device_policy(conn, inf["device_id"])
        live_auto = pol.get("auto_fire", "")
        conn.execute(
            "UPDATE inflight SET live_auto=?, updated_at=? WHERE id=?",
            (live_auto, now(), inflight_id),
        )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (inf["device_id"], "半投抄现钉", f"inflight{inflight_id} 现钉={live_auto}", now()),
        )
        return _inflight_view(conn, inflight_id)


def half_finish(inflight_id: int, success: bool = True, live_value: str | None = None) -> dict:
    """收口裁决：只认当前规钉的「半投跟钉」一档；起抄快照锁死，现钉须与已存规钉一致。"""
    with db() as conn:
        inf = row(conn.execute("SELECT * FROM inflight WHERE id=?", (inflight_id,)).fetchone())
        if not inf:
            return {"结果": "无半投"}
        if inf["state"] != "进行中":
            return {"结果": "不可收", "半投": inf}
        pol = _device_policy(conn, inf["device_id"])
        follow_mode = pol.get("half_follow", FOLLOW_SNAP)
        saved_auto = pol.get("auto_fire", "")
        # 未保存的现钉不得冒充已跟：调用方若报来一个与已存规钉不同的现钉，先拒收。
        if live_value is not None and live_value != saved_auto:
            return {
                "结果": "拒收",
                "说明": f"现钉未保存：所报现钉={live_value}，已存规钉={saved_auto}，请先保存规钉再抄现钉",
                "半投": _inflight_view(conn, inflight_id),
            }
        # 起抄钉、现钉两格都要抄录齐全，对完才收。
        if not inf["snap_auto"]:
            return {"结果": "拒收", "说明": "起抄钉缺失，须回到可核半截重新起半投", "半投": _inflight_view(conn, inflight_id)}
        if not inf["live_auto"]:
            return {"结果": "拒收", "说明": "现钉尚未抄录，请先抄现钉再收口", "半投": _inflight_view(conn, inflight_id)}
        # 跟现钉时，抄录的现钉必须等于已存规钉；中途改钉未重抄不得冒充。
        if follow_mode == FOLLOW_LIVE and inf["live_auto"] != saved_auto:
            return {
                "结果": "拒收",
                "说明": f"现钉抄录={inf['live_auto']} 与已存规钉={saved_auto} 不一致，请先保存并重抄现钉",
                "半投": _inflight_view(conn, inflight_id),
            }
        live_auto = inf["live_auto"]
        if follow_mode == FOLLOW_LIVE:
            followed = "现钉"
            result_auto = live_auto
        else:
            followed = "起抄"
            result_auto = inf["snap_auto"]
        new_state = "完成" if success else "失败回退"
        receipt = None
        conn.execute(
            "UPDATE inflight SET state=?, live_auto=?, follow_mode=?, followed=?, result_auto=?,"
            " updated_at=? WHERE id=?",
            (new_state, live_auto, follow_mode, followed, result_auto, now(), inflight_id),
        )
        if inf["target"].startswith("delivery:"):
            did = int(inf["target"].split(":")[1])
            d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
            if success:
                conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("已投", did))
                if d:
                    conn.execute("UPDATE wills SET state=? WHERE id=?", ("已投", d["will_id"]))
                detail = (
                    f"半投收口 跟{_follow_label(follow_mode)} auto={result_auto}"
                    f"（起抄钉={inf['snap_auto']} 现钉={live_auto}）"
                )
                cur = conn.execute(
                    "INSERT INTO receipts(delivery_id, code, detail, follow_mode, auto_fire, inflight_id, at)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (did, "OK", detail, follow_mode, result_auto, inflight_id, now()),
                )
                rid = cur.lastrowid
                conn.execute("UPDATE inflight SET receipt_id=? WHERE id=?", (rid, inflight_id))
                receipt = row(conn.execute("SELECT * FROM receipts WHERE id=?", (rid,)).fetchone())
            else:
                conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("待投", did))
        label = _follow_label(follow_mode)
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (
                inf["device_id"],
                "半投收",
                f"inflight{inflight_id}:{new_state} 跟{label} auto={result_auto}"
                f" 起抄钉={inf['snap_auto']} 现钉={live_auto}",
                now(),
            ),
        )
        view = _inflight_view(conn, inflight_id)
        view["结果"] = new_state
        view["跟钉"] = follow_mode
        view["跟的取值"] = result_auto
        view["收条"] = receipt
        return view


def half_abandon(inflight_id: int) -> dict:
    """放弃半投：退回可核空态，清两格抄录，不留半截成功收条。"""
    with db() as conn:
        inf = row(conn.execute("SELECT * FROM inflight WHERE id=?", (inflight_id,)).fetchone())
        if not inf:
            return {"结果": "无半投"}
        if inf["state"] != "进行中":
            return {"结果": "不可弃", "半投": inf}
        if inf["target"].startswith("delivery:"):
            did = int(inf["target"].split(":")[1])
            d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
            if d and d["state"] == "半投":
                conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("待投", did))
        conn.execute(
            "UPDATE inflight SET state='放弃', snap_auto='', live_auto='', follow_mode='',"
            " followed='', result_auto='', updated_at=? WHERE id=?",
            (now(), inflight_id),
        )
        # 保底：即便曾有半截收条也一并撤掉，放弃后不得残留成功收条。
        conn.execute("DELETE FROM receipts WHERE inflight_id=?", (inflight_id,))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (inf["device_id"], "半投弃", f"inflight{inflight_id}:放弃", now()),
        )
        view = _inflight_view(conn, inflight_id)
        view["结果"] = "放弃"
        return view


def list_events(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 100").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM events WHERE device_id=? ORDER BY id DESC LIMIT 100",
                (device_id,),
            ).fetchall()
        )


def get_verify(device_id: int = 1) -> dict:
    with db() as conn:
        proj = rows(
            conn.execute(
                "SELECT * FROM verify_proj WHERE device_id=? ORDER BY id DESC LIMIT 20",
                (device_id,),
            ).fetchall()
        )
        online = conn.execute(
            "SELECT COUNT(*) AS c FROM sessions WHERE device_id=? AND state='在线'",
            (device_id,),
        ).fetchone()["c"]
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state IN ('待投','半投')",
            (device_id,),
        ).fetchone()["c"]
        receipts = conn.execute(
            """
            SELECT COUNT(*) AS c FROM receipts r
            JOIN deliveries d ON d.id = r.delivery_id
            WHERE d.device_id=?
            """,
            (device_id,),
        ).fetchone()["c"]
        measured = f"在线{online}/在途{pending}/收条{receipts}"
        return {"投影列表": proj, "实测": measured, "在线": online, "在途": pending, "收条数": receipts}


def set_verify(device_id: int, kind: str, projection: str) -> dict:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO verify_proj(device_id, kind, projection, at) VALUES (?,?,?,?)",
            (device_id, kind, projection, now()),
        )
        vid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "互证投影", f"{kind}:{projection}", now()),
        )
        return row(conn.execute("SELECT * FROM verify_proj WHERE id=?", (vid,)).fetchone())
