"""센서 기록과 CCTV 사진을 백엔드로 보내는 시연용 시뮬레이터.

    python simulator/simulate.py              화재 시나리오 (즉시 신고)
    python simulator/simulate.py camera       카메라만 화재를 봄 (사람 확인)
    python simulator/simulate.py --help       전체 사용법

Python 기본 기능만 쓰므로 따로 설치할 것이 없다.
"""
import argparse
import csv
import json
import mimetypes
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"
KST = timezone(timedelta(hours=9))
DECISIONS = {"REPORT": "즉시 신고", "REVIEW": "사람 확인", "NORMAL": "정상"}
SENSORS = {"smoke": ("연기", "%"), "heat": ("온도", "°C")}


def load_scenarios(path: Path) -> dict[str, list[dict]]:
    scenarios: dict[str, list[dict]] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            scenarios.setdefault(row["scenario"], []).append(row)
    return scenarios


def post_event(server: str, fields: dict, image: Path | None) -> dict:
    """multipart/form-data로 POST /api/events 호출."""
    boundary = uuid.uuid4().hex
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items())
    if image:
        mime = mimetypes.guess_type(image.name)[0] or "application/octet-stream"
        safe_name = image.name.replace('"', "_")
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{safe_name}"\r\n'
                 f"Content-Type: {mime}\r\n\r\n").encode() + image.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    request = urllib.request.Request(f"{server}/api/events", body,
                                     {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def run(server: str, name: str, rows: list[dict], delay: float, last_image: Path | None) -> bool:
    """시나리오 하나를 보내고, 모든 판정이 예상과 같으면 True."""
    # 마지막 기록이 지금 시각이 되고, 앞 기록은 그만큼 과거가 된다.
    # 전송은 몇 초 만에 끝나도 측정 시각은 센서 모델이 학습한 분 단위 간격을 지킨다.
    end = datetime.now(KST).replace(microsecond=0)
    last_minute = float(rows[-1]["minute"])
    # 감지기 ID에 실행 시각을 붙여, 다시 실행해도 지난 시연의 화재 값이 이전 기록으로 섞이지 않게 한다
    tag = f"{end:%H%M%S}"
    print(f"\n[{name}] {rows[-1]['zone_id'] or '위치 없음'}")
    ok = True
    for i, row in enumerate(rows):
        if i:
            time.sleep(delay)
        is_last = i == len(rows) - 1
        image = last_image if is_last and last_image else row["image"] and SAMPLE_DIR / "images" / row["image"]
        measured = end - timedelta(minutes=last_minute - float(row["minute"]))
        event = post_event(server, {
            "detector_id": f"{row['detector_id']}-{tag}", "sensor_type": row["sensor_type"], "value": row["value"],
            "measured_at": measured.isoformat(), "zone_id": row["zone_id"]}, image)
        judgment = event["detection"]  # 기존 알림에 묶여도 방금 보낸 기록의 판정으로 확인한다
        label, unit = SENSORS[row["sensor_type"]]
        reading = f"{float(row['value']) / 10:g}{unit}" if row["value"] else "값 없음(고장)"
        print(f"  {measured:%H:%M} {label} {reading}, {f'사진 {image.name}' if image else '사진 없음'}"
              f" → {DECISIONS[judgment['decision']]} (이벤트 {event['id']}"
              + (f", 기존 알림에 묶임, {event['detected_count']}번째 감지)" if judgment["merged"] else ")"))
        print(f"        {judgment['reason']}")
        if judgment["decision"] != row["expected"]:
            ok = False
            print(f"        ! 예상과 다름: {DECISIONS[row['expected']]}이어야 함")
    return ok


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    scenarios = load_scenarios(SAMPLE_DIR / "demo.csv")
    parser = argparse.ArgumentParser(description="센서 기록과 사진을 백엔드로 보냅니다.")
    parser.add_argument("scenario", nargs="?", default="fire", choices=[*scenarios, "all"],
                        help="fire: 화재(즉시 신고), camera: 카메라만 이상, sensor: 센서만 이상, normal: 정상, fault: 센서 고장, nophoto: 사진 없음, nozone: 위치 모름, all: 모두 (기본 fire)")
    parser.add_argument("--server", default="http://127.0.0.1:8000", help="백엔드 주소")
    parser.add_argument("--delay", type=float, default=2, help="기록 사이에 기다릴 시간(초)")
    parser.add_argument("--image", type=Path, help="마지막 기록에 넣을 사진 (시나리오 사진 대신)")
    args = parser.parse_args()
    if args.image and not args.image.is_file():
        parser.error(f"사진 파일이 없습니다: {args.image}")
    server = args.server.rstrip("/")

    try:
        with urllib.request.urlopen(f"{server}/api/health", timeout=10) as response:
            models = json.load(response)["models"]
        stubs = [k for k, v in {"이미지": models["image"], "센서": models["sensor"]}.items() if v == "stub"]
        if stubs:
            print(f"주의: {', '.join(stubs)} 모델은 임시 판정입니다 (모델 파일 없음)")
        names = list(scenarios) if args.scenario == "all" else [args.scenario]
        results = [run(server, name, scenarios[name], args.delay, args.image) for name in names]
    except urllib.error.HTTPError as e:
        print(f"서버가 요청을 거절했습니다 ({e.code}): {e.read().decode(errors='replace')}")
        return 1
    except OSError as e:  # 연결 실패와 시간 초과
        print(f"서버에 연결할 수 없습니다: {server} ({e})\n백엔드를 먼저 켜 주세요 (backend/README.md)")
        return 1
    print("\n모두 예상한 판정입니다." if all(results) else "\n예상과 다른 판정이 있습니다. 위의 ! 줄을 확인하세요.")
    return 0 if all(results) else 2


if __name__ == "__main__":
    sys.exit(main())
