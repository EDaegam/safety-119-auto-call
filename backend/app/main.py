"""안전 감지 자동화 119 호출 서비스 API. 명세는 backend/API.md."""
import asyncio
import io
import json
import logging
import math
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path as FilePath
from typing import Annotated, Literal

from fastapi import Body, FastAPI, File, Form, Path, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from . import config
from .db import Database
from .features import make_features
from .judge import VIDEO_ONLY, decide, over_limit, severity, truncate
from .predictors import load_models

log = logging.getLogger("uvicorn.error")
NO_PHOTO = "no-photo"            # 사진이 없는 감지의 image_file. 같은 이름의 파일은 만들지 않는다
UNKNOWN_ZONE = "위치 모름"
RECEIPT_TYPE = {"REPORT": "E", "REVIEW": "C"}   # 접수번호의 첫 글자. Emergency(즉시 신고), Check(사람 확인)
IMAGE_TYPES = {"JPEG": (".jpg", "image/jpeg"), "PNG": (".png", "image/png")}

EVENT_SQL = """
SELECT e.id, e.zone_id, e.status, e.received_at, e.last_received_at, e.detected_count, e.merged_into, e.dismiss_cause,
       e.danger_at, e.acked_at, e.overdue_at, e.overdue_reason,
       d.image_file, s.detector_id, s.sensor_type, s.value, s.measured_at,
       CASE WHEN e.overdue_at IS NULL THEN j.decision ELSE 'REPORT' END AS decision, j.reason, j.image_score, j.sensor_score, j.sensor_abnormal,
       j.features, j.boxes, j.shap, j.model_version, r.receipt_no
FROM events e
JOIN events d ON d.id = COALESCE(e.shown_id, e.id)
JOIN sensor_readings s ON s.id = d.reading_id
JOIN judgments j ON j.event_id = d.id
LEFT JOIN reports r ON r.event_id = e.id
"""


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status)


def to_kst(value: datetime) -> datetime:
    """시간대가 없으면 한국 시간으로 본다."""
    return (value.replace(tzinfo=config.KST) if value.tzinfo is None
            else value.astimezone(config.KST)).replace(microsecond=0)


def parse_time(text: str, field: str) -> datetime:
    try:
        # 주소에 +09:00을 그대로 쓰면 +가 공백으로 바뀌어 들어온다
        return to_kst(datetime.fromisoformat(text.strip().replace(" 09:00", "+09:00")))
    except (ValueError, OverflowError):
        raise ApiError(400, "INVALID_INPUT", f"{field}: 시간 형식이 아닙니다 (예: 2026-12-24T14:03:21+09:00)")


def parse_value(text: str | None, sensor_type: str) -> tuple[float | None, str]:
    """(측정값, 고장 내용). 쓸 수 없는 값이면 센서 고장으로 보고 None을 준다. 같이 온 사진은 판정해야 하므로 거절하지 않는다."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        value = math.nan
    if not math.isfinite(value):
        return None, "측정값 없음"
    low, high = config.SENSOR_RANGE[sensor_type]
    if not low <= value <= high:
        return None, f"나올 수 없는 값 {value * 0.1:.6g}{'%' if sensor_type == 'smoke' else '°C'}"
    return value, ""


def parse_zone(text: str | None, detector_id: str) -> str:
    """위치가 비어 있으면 감지기 ID로 구분한다. 어디인지 모르는 다른 불끼리 한 알림에 묶이면 안 된다."""
    return (text or "").strip() or f"{UNKNOWN_ZONE} ({detector_id})"


def now() -> datetime:
    return to_kst(datetime.now(config.KST))


def read_image(upload: UploadFile | None) -> tuple[tuple[bytes, Image.Image, str] | None, str]:
    """((원본 바이트, 디코딩한 사진, 확장자), 고장 내용). 쓸 수 없는 사진이면 None을 주고 센서만으로 판정한다."""
    data = upload.file.read(config.MAX_IMAGE_BYTES + 1) if upload else b""
    if not data:
        return None, "사진 없음"
    if len(data) > config.MAX_IMAGE_BYTES:
        return None, "사진이 10MB를 넘음"
    try:
        image = Image.open(io.BytesIO(data), formats=list(IMAGE_TYPES))
        ext = IMAGE_TYPES[image.format][0]
        return (data, image.convert("RGB"), ext), ""
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None, "열 수 없는 사진"


def clean(number: float, digits: int = 4) -> float | None:
    """JSON에 넣을 수 있게 NaN은 null로 바꾸고 0.1을 곱하며 생긴 오차를 없앤다."""
    return None if math.isnan(number) else round(number, digits)


def get_event(conn, event_id: int):
    row = conn.execute(EVENT_SQL + " WHERE e.id = ?", (event_id,)).fetchone()
    if row is None:
        raise ApiError(404, "EVENT_NOT_FOUND", f"이벤트 {event_id}를 찾을 수 없습니다")
    return row


def seen_score(row) -> float | None:
    return None if row["image_file"] == NO_PHOTO else row["image_score"]


def source(row) -> str:
    return "VIDEO" if row["sensor_type"] == "video" else "SENSOR"


def is_danger(row) -> bool:
    return row["image_score"] >= config.IMAGE_REVIEW or bool(row["sensor_abnormal"])


def due_in(row) -> int | None:
    """즉시 신고로 올라가기까지 남은 초. 시간을 재지 않는 알림이면 None."""
    if row["status"] != "WAITING" or row["decision"] != "REVIEW" or not row["danger_at"]:
        return None
    start, limit = ((row["acked_at"], config.RESOLVE_SECONDS) if row["acked_at"]
                    else (row["danger_at"], config.ACK_SECONDS))
    return max(0, limit - int((now() - datetime.fromisoformat(start)).total_seconds()))


def spell(seconds: int) -> str:
    return f"{seconds // 60}분" if seconds % 60 == 0 else f"{seconds}초"


def event_summary(row) -> dict:
    return {
        "id": row["id"],
        "zone_id": row["zone_id"],
        "zone_known": row["zone_id"] in config.ZONES,
        "detector_id": row["detector_id"],
        "measured_at": row["measured_at"],
        "received_at": row["received_at"],
        "last_received_at": row["last_received_at"],
        "detected_count": row["detected_count"],
        "decision": row["decision"],
        "image_score": seen_score(row),
        "image_fault": row["image_file"] == NO_PHOTO,
        "sensor_abnormal": bool(row["sensor_abnormal"]),
        "sensor_fault": row["value"] is None,
        "source": source(row),
        "acked_at": row["acked_at"],
        "overdue_reason": row["overdue_reason"],
        "status": row["status"],
        "receipt_no": row["receipt_no"],
    }


def event_detail(row) -> dict:
    return {
        "id": row["id"],
        "zone_id": row["zone_id"],
        "zone_known": row["zone_id"] in config.ZONES,
        "measured_at": row["measured_at"],
        "received_at": row["received_at"],
        "last_received_at": row["last_received_at"],
        "detected_count": row["detected_count"],
        "merged_into": row["merged_into"],
        "dismiss_cause": row["dismiss_cause"],
        "source": source(row),
        "acked_at": row["acked_at"],
        "overdue_at": row["overdue_at"],
        "overdue_reason": row["overdue_reason"],
        "due_in": due_in(row),
        "sensor": {
            "detector_id": row["detector_id"],
            "sensor_type": row["sensor_type"],
            "value": row["value"],
            "fault": row["value"] is None,
            "features": json.loads(row["features"]),
        },
        "image_url": None if row["image_file"] == NO_PHOTO else f"/api/events/{row['id']}/image",
        "status": row["status"],
        "judgment": {
            "decision": row["decision"],
            "reason": row["reason"],
            "image_score": seen_score(row),
            "sensor_score": row["sensor_score"],
            "sensor_abnormal": bool(row["sensor_abnormal"]),
            "boxes": json.loads(row["boxes"]),
            "shap": json.loads(row["shap"]) if row["shap"] else None,
            "model_version": json.loads(row["model_version"]),
        },
        "receipt_no": row["receipt_no"],
    }


def add_history(conn, event_id: int, at: str, action: str, actor: str, detail: str) -> None:
    conn.execute("INSERT INTO event_history (event_id, at, action, actor, detail) VALUES (?, ?, ?, ?, ?)",
                 (event_id, at, action, actor, detail))


def raise_overdue(conn) -> None:
    """확인이나 결과가 늦은 현장 확인 알림을 즉시 신고로 올린다."""
    at = now()
    late = conn.execute("""
        SELECT e.id, e.acked_at FROM events e JOIN judgments j ON j.event_id = COALESCE(e.shown_id, e.id)
        WHERE e.status = 'WAITING' AND e.overdue_at IS NULL AND e.danger_at IS NOT NULL AND j.decision = 'REVIEW'
          AND CASE WHEN e.acked_at IS NULL THEN e.danger_at <= ? ELSE e.acked_at <= ? END""",
        ((at - timedelta(seconds=config.ACK_SECONDS)).isoformat(),
         (at - timedelta(seconds=config.RESOLVE_SECONDS)).isoformat())).fetchall()
    if not late:
        return
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    for row in late:
        reason = (f"조치하러 간 뒤 {spell(config.RESOLVE_SECONDS)} 동안 결과 없음" if row["acked_at"]
                  else f"{spell(config.ACK_SECONDS)} 동안 확인 없음")
        # 찾은 뒤 잠그는 사이에 관리자가 처리했으면 바꾸지 않는다
        changed = conn.execute("UPDATE events SET overdue_at = ?, overdue_reason = ? WHERE id = ? AND status = 'WAITING' "
                               "AND overdue_at IS NULL AND acked_at IS ?",
                               (at.isoformat(), reason, row["id"], row["acked_at"])).rowcount
        if changed:
            add_history(conn, row["id"], at.isoformat(), "OVERDUE", "system", reason)


def merge_into_waiting(conn, event_id: int, zone_id: str, at: str) -> int:
    """같은 구역에 확인 대기 중인 알림이 있으면 새 감지를 거기에 묶는다. 관리자가 볼 알림의 id를 준다."""
    alert = conn.execute("SELECT id FROM events WHERE status = 'WAITING' AND zone_id = ? AND id != ? "
                         "ORDER BY id DESC LIMIT 1", (zone_id, event_id)).fetchone()
    if alert is None:
        return event_id
    alert_id = alert["id"]
    shown, new = get_event(conn, alert_id), get_event(conn, event_id)
    conn.execute("UPDATE events SET status = 'MERGED', merged_into = ? WHERE id = ?", (alert_id, event_id))
    conn.execute("UPDATE events SET detected_count = detected_count + 1, last_received_at = ? WHERE id = ?",
                 (at, alert_id))
    if not shown["danger_at"] and is_danger(new):   # 고장 알림에 불이 처음 잡혔으면 지금부터 시간을 잰다
        conn.execute("UPDATE events SET danger_at = ?, acked_at = NULL WHERE id = ?", (at, alert_id))
    if (severity(new["decision"], new["image_score"], new["sensor_abnormal"], new["image_file"] != NO_PHOTO)
            > severity(shown["decision"], shown["image_score"], shown["sensor_abnormal"], shown["image_file"] != NO_PHOTO)):
        conn.execute("UPDATE events SET shown_id = ? WHERE id = ?", (event_id, alert_id))
        action = "ESCALATED" if new["decision"] != shown["decision"] else "UPDATED"
        add_history(conn, alert_id, at, action, "system", f"{new['decision']}: {new['reason']}")
    return alert_id


def close_waiting(conn, event_id: int, status: str):
    """확인 대기 중인 이벤트만 다음 상태로 바꾸고, 바꾸기 전 이벤트를 돌려준다."""
    raise_overdue(conn)
    row = get_event(conn, event_id)
    if row["status"] != "WAITING":
        raise ApiError(409, "ALREADY_HANDLED",
                       f"이벤트 {event_id}는 확인 대기 상태가 아닙니다 (현재 {row['status']})")
    conn.execute("UPDATE events SET status = ? WHERE id = ?", (status, event_id))
    return row


EventId = Annotated[int, Path(ge=1, le=2**63 - 1)]
Text = Annotated[str, Form(min_length=1, max_length=100)]
DismissCause = Literal["WELDING", "LIGHT", "STEAM_DUST", "SENSOR_FAULT", "OTHER"]
Operator = Annotated[str, Body(min_length=1, max_length=100)]


def create_app(data_dir: FilePath = config.DATA_DIR, model_dir: FilePath = config.MODEL_DIR) -> FastAPI:
    image_dir = data_dir / "images"

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        image_dir.mkdir(parents=True, exist_ok=True)
        app.state.db = Database(data_dir / "app.db")
        app.state.image_model, app.state.sensor_model = load_models(model_dir)
        watcher = asyncio.create_task(watch_overdue())
        yield
        watcher.cancel()

    def check_overdue():
        with app.state.db.connect() as conn:
            raise_overdue(conn)
            if conn.in_transaction:
                conn.execute("COMMIT")

    async def watch_overdue():
        """화면을 아무도 열지 않아도 서버가 1초마다 시간을 확인한다."""
        while True:
            try:
                await run_in_threadpool(check_overdue)
            except Exception:
                log.exception("늦은 알림 확인 실패")
            await asyncio.sleep(1)

    app = FastAPI(title="안전 감지 자동화 119 호출 서비스", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS,
                       allow_methods=["GET", "POST"], allow_headers=["*"])

    @app.exception_handler(ApiError)
    async def on_api_error(request: Request, exc: ApiError):
        return error_response(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def on_invalid(request: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        field = ".".join(str(p) for p in first["loc"][1:]) or "요청"
        return error_response(400, "INVALID_INPUT", f"{field}: {first['msg']}")

    @app.exception_handler(HTTPException)
    async def on_http_error(request: Request, exc: HTTPException):
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(exc.status_code, "HTTP_ERROR")
        return error_response(exc.status_code, code, str(exc.detail))

    @app.post("/api/events", status_code=201, summary="센서 측정값과 사진을 받아 판정")
    def create_event(
        detector_id: Text,
        sensor_type: Annotated[Literal["smoke", "heat"], Form()],
        measured_at: Text,
        zone_id: Annotated[str | None, Form(
            max_length=100, description="구역. 비어 있거나 등록되지 않은 구역이면 위치 확인 필요로 표시")] = None,
        image: Annotated[UploadFile | None, File(
            description="jpg 또는 png. 없거나 열 수 없으면 센서만으로 판정")] = None,
        value: Annotated[str | None, Form(
            description="원래 측정값 (연기 90% → 900). 비어 있거나 숫자가 아니거나 범위(연기 0~1000, 온도 -300~1500)를 벗어나면 센서 고장으로 보고 사진만 판정")] = None,
    ):
        reading, sensor_fault = parse_value(value, sensor_type)
        zone = parse_zone(zone_id, detector_id)
        measured = parse_time(measured_at, "measured_at")
        photo, image_fault = read_image(image)
        boxes = app.state.image_model.predict(photo[1], image.filename or "") if photo else []
        return save_detection(photo and (photo[0], photo[2]), boxes, image_fault, reading, sensor_fault,
                              detector_id, sensor_type, zone, measured)

    def save_video_alert(jpg: bytes, boxes: list[dict], zone: str) -> dict:
        """동영상에서 연속으로 감지됐을 때 부른다. 센서가 없으므로 사진만으로 판정한다."""
        return save_detection((jpg, ".jpg"), [dict(b) for b in boxes], "", None, VIDEO_ONLY,
                              f"CCTV-{zone}", "video", zone, now())

    app.state.save_video_alert = save_video_alert

    def save_detection(photo, boxes, image_fault, reading, sensor_fault, detector_id, sensor_type, zone, measured) -> dict:
        """판정하고 저장한다. photo는 (바이트, 확장자) 또는 None."""
        for box in boxes:
            box["confidence"] = truncate(box["confidence"])
        boxes.sort(key=lambda b: -b["confidence"])
        image_score = boxes[0]["confidence"] if boxes else 0.0

        image_path = image_dir / (f"{uuid.uuid4().hex}{photo[1]}" if photo else NO_PHOTO)
        if photo:
            image_path.write_bytes(photo[0])
        try:
            # 같은 감지기의 기록이 동시에 들어와도 이전 값을 빠뜨리지 않게 잠금 안에서 읽고 쓴다
            with app.state.db.connect(write=True) as conn:
                rows = conn.execute(
                    "SELECT measured_at, value FROM sensor_readings WHERE detector_id = ? AND measured_at <= ? "
                    "AND value IS NOT NULL ORDER BY measured_at DESC, id DESC LIMIT 2", (detector_id, measured.isoformat())).fetchall()
                history = [(datetime.fromisoformat(r["measured_at"]), r["value"]) for r in reversed(rows)]
                if reading is None:
                    features = sensor_score = contribs = None
                else:
                    features = make_features(reading, sensor_type, measured, history)
                    sensor_score, contribs = app.state.sensor_model.predict(features)
                    sensor_score = truncate(sensor_score)
                decision, abnormal, reason = decide(image_score if photo else None, sensor_score, image_fault, sensor_fault,
                                                    over_limit(features["val"], sensor_type) if features else "")
                shap = contribs and sorted(
                    ({"feature": f, "value": clean(features[f]), "contribution": round(c, 3)}
                     for f, c in contribs.items()), key=lambda s: -abs(s["contribution"]))

                received = now().isoformat()
                reading_id = conn.execute(
                    "INSERT INTO sensor_readings (detector_id, sensor_type, value, measured_at) VALUES (?, ?, ?, ?)",
                    (detector_id, sensor_type, reading, measured.isoformat())).lastrowid
                event_id = conn.execute(
                    "INSERT INTO events (reading_id, zone_id, image_file, received_at, last_received_at, status, danger_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (reading_id, zone, image_path.name, received, received,
                     "NORMAL" if decision == "NORMAL" else "WAITING",
                     received if abnormal or image_score >= config.IMAGE_REVIEW else None)).lastrowid
                conn.execute(
                    "INSERT INTO judgments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (event_id, decision, reason, image_score, sensor_score, abnormal,
                     json.dumps(features and {f: clean(v) for f, v in features.items()}),
                     json.dumps([{**b, **{k: round(b[k]) for k in "xywh"}} for b in boxes]),
                     json.dumps(shap) if shap else None,
                     json.dumps({"image": app.state.image_model.version,
                                 "sensor": app.state.sensor_model.version})))
                add_history(conn, event_id, received, "DETECTED", "system", f"{decision}: {reason}")
                alert_id = event_id if decision == "NORMAL" else merge_into_waiting(conn, event_id, zone, received)
                # 묶였으면 묶인 알림을 돌려주고, 방금 보낸 감지의 결과는 detection에 따로 담는다
                return {**event_detail(get_event(conn, alert_id)),
                        "detection": {"id": event_id, "decision": decision, "reason": reason,
                                      "merged": alert_id != event_id}}
        except BaseException:
            image_path.unlink(missing_ok=True)
            raise

    @app.get("/api/events", summary="이벤트 목록 (최근에 감지된 순)")
    def list_events(
        status: Literal["WAITING", "CONFIRMED", "DISMISSED", "RESOLVED", "NORMAL"] | None = None,
        since: Annotated[str | None, Query(description="이 시각부터 감지된 이벤트만")] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ):
        where, params = ["e.merged_into IS NULL"], []
        if status:
            where.append("e.status = ?")
            params.append(status)
        if since:
            where.append("e.last_received_at >= ?")
            params.append(parse_time(since, "since").isoformat())
        sql = EVENT_SQL + " WHERE " + " AND ".join(where) + " ORDER BY e.last_received_at DESC, e.id DESC LIMIT ?"
        with app.state.db.connect() as conn:
            return [event_summary(r) for r in conn.execute(sql, (*params, limit))]

    @app.get("/api/events/{event_id}", summary="이벤트 상세와 판정 근거")
    def read_event(event_id: EventId):
        with app.state.db.connect() as conn:
            history = conn.execute("SELECT at, action, actor, detail FROM event_history WHERE event_id = ? ORDER BY id",
                                   (event_id,)).fetchall()
            return {**event_detail(get_event(conn, event_id)), "history": [dict(h) for h in history]}

    @app.get("/api/events/{event_id}/image", summary="원본 사진", response_class=FileResponse)
    def read_event_image(event_id: EventId):
        with app.state.db.connect() as conn:
            name = get_event(conn, event_id)["image_file"]
        path = image_dir / name
        if not path.exists():
            raise ApiError(404, "IMAGE_NOT_FOUND", f"이벤트 {event_id}의 사진 파일이 없습니다")
        return FileResponse(path, media_type=dict(IMAGE_TYPES.values())[path.suffix])

    @app.post("/api/events/{event_id}/ack", summary="현장 확인하러 감")
    def ack_event(event_id: EventId, operator: Operator,
                  memo: Annotated[str | None, Body(max_length=500)] = None):
        with app.state.db.connect(write=True) as conn:
            raise_overdue(conn)
            row = get_event(conn, event_id)
            if row["status"] != "WAITING" or row["decision"] != "REVIEW" or row["acked_at"]:
                raise ApiError(409, "ALREADY_HANDLED", f"이벤트 {event_id}는 확인을 기다리는 현장 확인 알림이 아닙니다")
            at = now().isoformat()
            conn.execute("UPDATE events SET acked_at = ? WHERE id = ?", (at, event_id))
            add_history(conn, event_id, at, "ACKED", operator, memo or "")
            return event_detail(get_event(conn, event_id))

    @app.post("/api/events/{event_id}/resolve", summary="진화 완료")
    def resolve_event(event_id: EventId, operator: Operator,
                      memo: Annotated[str | None, Body(max_length=500)] = None):
        with app.state.db.connect(write=True) as conn:
            close_waiting(conn, event_id, "RESOLVED")
            add_history(conn, event_id, now().isoformat(), "RESOLVED", operator, memo or "")
            return event_detail(get_event(conn, event_id))

    @app.post("/api/events/{event_id}/confirm", status_code=201, summary="관리자 확인 후 모의 접수")
    def confirm_event(event_id: EventId, operator: Operator,
                      memo: Annotated[str | None, Body(max_length=500)] = None):
        at = now()
        with app.state.db.connect(write=True) as conn:
            event = close_waiting(conn, event_id, "CONFIRMED")
            # 뒷번호는 E와 C, 119로 시작하던 예전 번호까지 합쳐 하루 단위로 이어서 센다
            count = conn.execute("SELECT COUNT(*) FROM reports WHERE receipt_no LIKE ?",
                                 (f"%{at:%Y%m%d}-%",)).fetchone()[0]
            receipt_no = f"{RECEIPT_TYPE[event['decision']]}-{at:%Y%m%d}-{count + 1:04d}"
            conn.execute("INSERT INTO reports VALUES (?, ?, 'RECEIVED', ?)", (receipt_no, event_id, at.isoformat()))
            add_history(conn, event_id, at.isoformat(), "CONFIRMED", operator, memo or "")
            add_history(conn, event_id, at.isoformat(), "RECEIVED", "system", "모의 119 접수")
        return {"receipt_no": receipt_no, "status": "RECEIVED", "received_at": at.isoformat()}

    @app.post("/api/events/{event_id}/dismiss", summary="오탐 처리")
    def dismiss_event(event_id: EventId, operator: Operator,
                      cause: Annotated[DismissCause, Body(description="오탐 원인. 통계에 쓴다")],
                      reason: Annotated[str | None, Body(max_length=500)] = None):
        with app.state.db.connect(write=True) as conn:
            close_waiting(conn, event_id, "DISMISSED")
            conn.execute("UPDATE events SET dismiss_cause = ? WHERE id = ?", (cause, event_id))
            detail = " · ".join(filter(None, [config.DISMISS_CAUSES[cause], reason]))
            add_history(conn, event_id, now().isoformat(), "DISMISSED", operator, detail)
            return event_detail(get_event(conn, event_id))

    @app.get("/api/reports/{receipt_no}", summary="접수번호로 상태와 처리 이력 조회")
    def read_report(receipt_no: str):
        with app.state.db.connect() as conn:
            report = conn.execute("SELECT * FROM reports WHERE receipt_no = ?", (receipt_no,)).fetchone()
            if report is None:
                raise ApiError(404, "REPORT_NOT_FOUND", f"접수번호 {receipt_no}를 찾을 수 없습니다")
            history = conn.execute("SELECT at, action, actor, detail FROM event_history WHERE event_id = ? ORDER BY id",
                                   (report["event_id"],)).fetchall()
        return {"receipt_no": receipt_no, "event_id": report["event_id"], "status": report["status"],
                "history": [dict(h) for h in history]}

    @app.get("/api/stats", summary="구역별 알림 수와 오탐 원인")
    def read_stats():
        with app.state.db.connect() as conn:
            # 위치를 모르는 알림은 감지기마다 이름이 다르므로 통계에서는 한 줄로 합친다
            zones = conn.execute(f"""
                SELECT CASE WHEN zone_id LIKE '{UNKNOWN_ZONE} (%' THEN '{UNKNOWN_ZONE}' ELSE zone_id END AS zone, COUNT(*) AS alerts, SUM(detected_count) AS detections,
                       SUM(status = 'CONFIRMED') AS confirmed, SUM(status = 'DISMISSED') AS dismissed,
                       SUM(status = 'RESOLVED') AS resolved,
                       SUM(status = 'WAITING') AS waiting
                FROM events WHERE status IN ('WAITING', 'CONFIRMED', 'DISMISSED', 'RESOLVED')
                GROUP BY zone ORDER BY alerts DESC, zone""").fetchall()
            causes = conn.execute("""
                SELECT dismiss_cause AS cause, COUNT(*) AS count FROM events
                WHERE status = 'DISMISSED' GROUP BY dismiss_cause ORDER BY count DESC, cause""").fetchall()
        return {"zones": [{"zone_id": z["zone"], **{k: z[k] for k in z.keys() if k != "zone"}} for z in zones],
                "causes": [{**dict(c), "label": config.DISMISS_CAUSES.get(c["cause"], "기록 없음")} for c in causes]}

    @app.get("/", include_in_schema=False)
    def demo_page():
        return FileResponse(FilePath(__file__).parent / "static" / "index.html", media_type="text/html")

    @app.get("/api/samples/{name}", include_in_schema=False)
    def sample_image(name: Literal["fire.jpg", "normal.jpg"]):
        """시연 화면의 시뮬레이터 버튼이 보낼 예시 사진."""
        path = config.SAMPLE_IMAGE_DIR / name
        if not path.exists():
            raise ApiError(404, "SAMPLE_NOT_FOUND", f"예시 사진이 없습니다: data/sample/images/{name}")
        return FileResponse(path, media_type="image/jpeg")

    @app.get("/api/health", summary="서버와 모델 상태")
    def health():
        return {"status": "ok", "models": {"image": app.state.image_model.state,
                                           "sensor": app.state.sensor_model.state}}

    return app


app = create_app()
