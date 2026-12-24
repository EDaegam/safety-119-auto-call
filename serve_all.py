"""목업(/)과 백엔드(/api, /server/)를 한 포트로 묶어 보여준다."""
import gzip
import hashlib
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))
from app import config  # noqa: E402
from app.main import app as backend  # noqa: E402
import video_judge  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402
from starlette.responses import JSONResponse, RedirectResponse, Response  # noqa: E402

DEFAULT = "srvUrl=\u0027http://\u0027+(location.protocol===\u0027http:\u0027?location.hostname:\u0027localhost\u0027)+\u0027:8000\u0027"
html = (ROOT / "frontend/mockup/index.html").read_text(encoding="utf-8-sig")
assert html.count(DEFAULT) == 1, "목업의 기본 서버 주소 줄이 바뀌었습니다"
MOCKUP = html.replace(DEFAULT, "srvUrl=location.origin+\u0027/server\u0027")
# 다른 목업의 실시간 판정 칸 안에서 열리면 목업이 겹치지 않게 시연 화면으로 보낸다
MOCKUP = MOCKUP.replace("<style>", "<script>if(top!==self)location.replace('/server/?v='+Date.now())</script><style>", 1)

# 브라우저가 옛 시연 화면을 저장해 두고 쓰지 않게 매번 새 주소로 부른다
FRAME = "$('srvFrame').src=url+'/'"
assert MOCKUP.count(FRAME) == 1, "목업의 실시간 판정 연결 줄이 바뀌었습니다"
MOCKUP = MOCKUP.replace(FRAME, FRAME + "+'?v='+Date.now()")

PAGE = MOCKUP.encode("utf-8")
PAGE_GZ = gzip.compress(PAGE, 6, mtime=0)
PAGE_TAG = hashlib.md5(PAGE).hexdigest()


def mockup_page(scope):
    """바뀐 것이 없으면 다시 보내지 않는다. 브라우저는 열 때마다 새 판이 있는지 먼저 묻는다."""
    asked = dict(scope["headers"])
    headers = {"etag": f'W/"{PAGE_TAG}"', "cache-control": "no-cache, no-transform", "vary": "accept-encoding"}
    if PAGE_TAG in asked.get(b"if-none-match", b"").decode("latin-1"):
        return Response(status_code=304, headers=headers)
    if b"gzip" in asked.get(b"accept-encoding", b""):
        return Response(PAGE_GZ, media_type="text/html", headers={**headers, "content-encoding": "gzip"})
    return Response(PAGE, media_type="text/html", headers=headers)


BACKUPS = ROOT.parent / f"{ROOT.name}-backup" / "live"
TABLES = ("event_history", "reports", "judgments", "events", "sensor_readings")


def reset_records() -> int:
    """실시간 판정 기록을 백업하고 비운다. 이벤트 번호는 이어서 써서 브라우저에 남은 옛 사진과 섞이지 않는다."""
    db = backend.state.db
    with db.connect(write=True) as conn:
        images = [r["image_file"] for r in conn.execute("SELECT image_file FROM events")]
        if not images:
            return 0
        folder = BACKUPS / f"{datetime.now():%Y%m%d-%H%M%S-%f}"
        (folder / "images").mkdir(parents=True)
        with closing(sqlite3.connect(db.path)) as source, closing(sqlite3.connect(folder / "app.db")) as copy:
            source.backup(copy)
        for name in images:
            if (config.DATA_DIR / "images" / name).exists():
                shutil.copy2(config.DATA_DIR / "images" / name, folder / "images" / name)
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
    for name in images:
        (config.DATA_DIR / "images" / name).unlink(missing_ok=True)
    for old in sorted(BACKUPS.iterdir())[:-30]:
        shutil.rmtree(old)
    return len(images)


async def reset_page(scope):
    headers = dict(scope["headers"])
    if scope["method"] != "POST" or headers.get(b"x-demo-reset") != b"1":
        return JSONResponse({"error": "목업 설정의 버튼으로만 비울 수 있습니다"}, 403)
    return JSONResponse({"deleted": await run_in_threadpool(reset_records)})


async def app(scope, receive, send):
    path = scope.get("path", "")
    if scope["type"] == "http" and path in ("/server", "/server/"):
        plain_send = send

        async def send(message):
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), (b"cache-control", b"no-store")]}
            await plain_send(message)
    if scope["type"] == "http" and path == "/demo/reset":
        return await (await reset_page(scope))(scope, receive, send)
    if scope["type"] == "http" and (path == "/video" or path.startswith("/video/")):
        return await video_judge.handle(scope, receive, send, backend)
    if scope["type"] != "http" or path.startswith(("/api/", "/docs", "/openapi.json")):
        return await backend(scope, receive, send)
    if path.startswith("/server/"):
        inner = path[len("/server"):]
        return await backend({**scope, "path": inner, "raw_path": inner.encode()}, receive, send)
    if path == "/server":
        response = RedirectResponse("/server/")
    elif path == "/":
        response = mockup_page(scope)
    else:
        response = Response(status_code=404)
    await response(scope, receive, send)
