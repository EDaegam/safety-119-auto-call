"""동영상을 통째로 받아 1초마다 한 장을 뽑고 이미지 모델로 판정한다. 3장 연속이면 고른 구역에 알림을 만든다."""
import base64
import json
import logging
import math
import tempfile
import threading
from pathlib import Path

import cv2
from app import config
from PIL import Image
from starlette.requests import ClientDisconnect, Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse

log = logging.getLogger("uvicorn.error")
HERE = Path(__file__).resolve().parent
MAX_BYTES = 100 * 1024 * 1024
MAX_SECONDS = 180
LIBRARY = HERE / "videos"
LIBRARY_SECONDS = 360
MAX_PIXELS = 4096 * 2304
STREAK = 3
BUSY = threading.Lock()


def is_video(head: bytes) -> bool:
    return head[4:8] == b"ftyp" or head[:4] == b"\x1a\x45\xdf\xa3" or (head[:4] == b"RIFF" and head[8:12] == b"AVI ")


def library() -> dict[str, dict]:
    return {v["id"]: v for v in json.loads((LIBRARY / "list.json").read_text(encoding="utf-8"))}


def cut(path: str, limit: int):
    """(초, 넘긴 프레임 수, 사진)을 1초마다 한 번씩 낸다."""
    cap = cv2.VideoCapture(path, cv2.CAP_FFMPEG)
    try:
        if not cap.isOpened() or not 0 < cap.get(3) * cap.get(4) <= MAX_PIXELS:
            raise ValueError
        fps = cap.get(cv2.CAP_PROP_FPS)
        fps = fps if 1 <= fps <= 240 else 30
        second = index = skipped = 0
        while second < limit and cap.grab():
            at = max(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000, 0) or index / fps
            index += 1
            if at + 0.001 < second:
                skipped += 1
                continue
            ok, frame = cap.retrieve()
            if ok:
                yield int(at + 0.001), skipped, frame
                second, skipped = int(at + 0.001) + 1, 0
    finally:
        cap.release()


def judge(tmp, model, limit, alert=None):
    def line(**data):
        return json.dumps(data, ensure_ascii=False) + "\n"

    if not BUSY.acquire(timeout=8):
        yield line(error="다른 동영상을 판정하는 중입니다. 잠시 뒤 다시 넣어 주세요")
        return
    try:
        run = count = 0
        for second, skipped, frame in cut(tmp.name, limit):
            h, w = frame.shape[:2]
            found = model.predict(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), "frame.jpg")
            boxes = sorted(({"label": b["label"], "conf": math.floor(b["confidence"] * 100) / 100,
                             "x": b["x"] / w, "y": b["y"] / h, "w": b["w"] / w, "h": b["h"] / h} for b in found),
                           key=lambda b: -b["conf"])
            run = run + 1 if boxes else 0
            count += 1
            small = cv2.resize(frame, (960, round(h * 960 / w)), interpolation=cv2.INTER_AREA) if w > 960 else frame
            jpg = base64.b64encode(cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 82])[1]).decode()
            sent = {}
            if alert and run == STREAK:
                try:
                    full = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()
                    event = alert(full, found)
                    sent = {"alert": {"id": event["id"], "zone": event["zone_id"], "merged": event["detection"]["merged"]}}
                except Exception:
                    log.exception("동영상 알림 실패")
                    sent = {"alert_error": "알림을 만들지 못했습니다"}
            yield line(**sent, t=second, skipped=skipped, boxes=boxes, run=run, alarm=run >= STREAK, w=w, h=h, img=jpg)
        yield line(done=count) if count else line(error="동영상에서 사진을 뽑지 못했습니다")
    except ValueError:
        yield line(error="열 수 없는 동영상입니다")
    except Exception:
        log.exception("동영상 판정 실패")
        yield line(error="판정하다가 멈췄습니다. 다시 넣어 주세요")
    finally:
        BUSY.release()
        tmp.close()


class Judging(StreamingResponse):
    """보는 사람이 중간에 나가도 판정을 멈추고 다음 동영상을 받을 수 있게 정리한다."""

    def __init__(self, tmp, model, limit=MAX_SECONDS, alert=None):
        self.tmp, self.lines = tmp, judge(tmp, model, limit, alert)
        super().__init__(self.lines, media_type="application/x-ndjson",
                         headers={"cache-control": "no-store", "x-accel-buffering": "no"})

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.lines.close()
            self.tmp.close()


async def receive_video(request: Request, state):
    if request.method != "POST" or request.headers.get("x-video") != "1":
        return JSONResponse({"error": "동영상 화면에서만 보낼 수 있습니다"}, 403)
    model, zone, alert = state.image_model, request.query_params.get("zone"), None
    if zone:
        if zone not in config.ZONES:
            return JSONResponse({"error": "등록되지 않은 구역입니다"}, 400)

        def alert(jpg, boxes):
            return state.save_video_alert(jpg, boxes, zone)
    if chosen := request.query_params.get("id"):
        if chosen not in library():
            return JSONResponse({"error": "서버에 없는 영상입니다"}, 404)
        return Judging(open(LIBRARY / f"{chosen}.mp4", "rb"), model, LIBRARY_SECONDS, alert)
    tmp = tempfile.NamedTemporaryFile(prefix="video119_", suffix=".bin")
    size, head = 0, b""
    try:
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_BYTES:
                tmp.close()
                return JSONResponse({"error": "100MB 이하 동영상만 받습니다"}, 413)
            head = head if len(head) >= 12 else head + chunk[:12]
            tmp.write(chunk)
    except ClientDisconnect:
        tmp.close()
        return Response(status_code=400)
    tmp.flush()
    if not is_video(head):
        tmp.close()
        return JSONResponse({"error": "mp4, mov, webm, avi 동영상만 받습니다"}, 400)
    return Judging(tmp, model, alert=alert)


async def handle(scope, receive, send, backend):
    path = scope["path"].rstrip("/")
    if path == "/video":
        response = HTMLResponse((HERE / "video.html").read_text(encoding="utf-8"), headers={"cache-control": "no-store"})
    elif path == "/video/list":
        response = JSONResponse(list(library().values()), headers={"cache-control": "no-store"})
    elif path == "/video/zones":
        response = JSONResponse(config.ZONES, headers={"cache-control": "no-store"})
    elif path.startswith("/video/lib/"):
        name, _, kind = path[len("/video/lib/"):].rpartition(".")
        media = {"mp4": "video/mp4", "jpg": "image/jpeg"}.get(kind)
        response = FileResponse(LIBRARY / f"{name}.{kind}", media_type=media) if media and name in library() else Response(status_code=404)
    elif path == "/video/judge":
        response = await receive_video(Request(scope, receive), backend.state)
    else:
        response = Response(status_code=404)
    await response(scope, receive, send)
