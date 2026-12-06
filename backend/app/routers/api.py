from __future__ import annotations
from fastapi import APIRouter
from pydantic import BaseModel
from app.services import will as S

router = APIRouter()


class OpenSessionIn(BaseModel):
    端ID: int = 1
    客户端号: str


class AttachIn(BaseModel):
    会话ID: int
    主题: str
    载荷: str
    QoS: int = 1
    保留: str = "否"


class OfflineIn(BaseModel):
    会话ID: int
    异常: bool = True


class FlushIn(BaseModel):
    投递ID: int


class VoidIn(BaseModel):
    投递ID: int
    原因: str = "作废"


class ReconnectIn(BaseModel):
    会话ID: int
    新客户端号: str | None = None


class PolicyIn(BaseModel):
    TTL秒: int | None = None
    自动投递: str | None = None
    重连作废: str | None = None
    冻结: str | None = None
    半投跟钉: str | None = None


class HalfStartIn(BaseModel):
    会话ID: int | None = None
    种类: str = "投递"
    投递ID: int | None = None


class HalfFinishIn(BaseModel):
    半投ID: int
    成功: bool = True
    现钉: str | None = None


class HalfReciteIn(BaseModel):
    半投ID: int


class HalfAbandonIn(BaseModel):
    半投ID: int


class VerifyIn(BaseModel):
    端ID: int = 1
    种类: str = "会话册"
    投影: str


@router.get("/总览")
def overview(端ID: int = 1):
    return S.overview(端ID)


@router.get("/端签页")
def devices():
    return {"列表": S.list_devices()}


@router.get("/会话簿")
def sessions(端ID: int | None = None):
    return {"列表": S.list_sessions(端ID)}


@router.post("/会话簿/开")
def open_session(body: OpenSessionIn):
    return S.open_session(body.端ID, body.客户端号)


@router.get("/遗言格")
def wills(端ID: int | None = None):
    return {"列表": S.list_wills(端ID)}


@router.post("/附着条")
def attach(body: AttachIn):
    return S.attach_will(body.会话ID, body.主题, body.载荷, body.QoS, body.保留)


@router.post("/离线槌")
def offline(body: OfflineIn):
    return S.mark_offline(body.会话ID, body.异常)


@router.get("/投递廊")
def deliveries(端ID: int | None = None):
    return {"列表": S.list_deliveries(端ID)}


@router.post("/投递廊/冲")
def flush(body: FlushIn):
    return S.flush_delivery(body.投递ID)


@router.post("/投递廊/废")
def void_d(body: VoidIn):
    return S.void_delivery(body.投递ID, body.原因)


@router.get("/收条栏")
def receipts(端ID: int | None = None):
    return {"列表": S.list_receipts(端ID)}


@router.post("/重连口")
def reconnect(body: ReconnectIn):
    return S.reconnect(body.会话ID, body.新客户端号)


@router.get("/规钉页")
def policy_get(端ID: int = 1):
    return S.get_policy(端ID)


@router.post("/规钉页")
def policy_set(body: PolicyIn, 端ID: int = 1):
    return S.set_policy(
        端ID,
        ttl_sec=body.TTL秒,
        auto_fire=body.自动投递,
        void_on_reconnect=body.重连作废,
        freeze=body.冻结,
        half_follow=body.半投跟钉,
    )


@router.get("/半投途")
def half_list(端ID: int | None = None):
    return {"列表": S.list_inflight_view(端ID)}


@router.post("/半投途/起")
def half_start(body: HalfStartIn):
    return S.half_start(body.会话ID, body.种类, body.投递ID)


@router.post("/半投途/抄现钉")
def half_recite(body: HalfReciteIn):
    return S.half_recite(body.半投ID)


@router.post("/半投途/收")
def half_finish(body: HalfFinishIn):
    return S.half_finish(body.半投ID, body.成功, body.现钉)


@router.post("/半投途/弃")
def half_abandon(body: HalfAbandonIn):
    return S.half_abandon(body.半投ID)


@router.get("/事件读")
def events(端ID: int | None = None):
    return {"列表": S.list_events(端ID)}


@router.get("/互证屏")
def verify_get(端ID: int = 1):
    return S.get_verify(端ID)


@router.post("/互证屏")
def verify_set(body: VerifyIn):
    return S.set_verify(body.端ID, body.种类, body.投影)
