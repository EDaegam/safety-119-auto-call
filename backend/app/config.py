"""경로와 기준값. 경로는 환경 변수로 바꿀 수 있다."""
import os
from datetime import timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", BACKEND_DIR / "data"))
MODEL_DIR = Path(os.getenv("MODEL_DIR", BACKEND_DIR / "models"))
# 등록된 구역. 여기에 없거나 비어 있으면 "위치 확인 필요"로 표시한다
ZONES = [z.strip() for z in os.getenv("ZONES", "A동-1층,A동-2층,A동-3층,B동-1층,B동-2층").split(",") if z.strip()]
SAMPLE_IMAGE_DIR = BACKEND_DIR.parent / "data" / "sample" / "images"
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*").split(",")

KST = timezone(timedelta(hours=9))
MAX_IMAGE_BYTES = 10 * 1024 * 1024

# 오탐 원인. 글로 쓰면 "용접", "용접 불꽃"이 따로 세어지므로 정해진 값에서 고른다
DISMISS_CAUSES = {"WELDING": "용접", "LIGHT": "조명·노을", "STEAM_DUST": "수증기·먼지", "SENSOR_FAULT": "센서 고장", "OTHER": "기타"}

# 확인이 늦은 현장 확인 알림을 즉시 신고로 올리는 시간 (초)
ACK_SECONDS = int(os.getenv("ACK_SECONDS", "60"))           # 감지한 뒤 아무도 확인하지 않음
RESOLVE_SECONDS = int(os.getenv("RESOLVE_SECONDS", "600"))  # 조치하러 간 뒤 결과를 남기지 않음

# 판정 기준 (API.md 2장)
IMAGE_REVIEW = 0.15
IMAGE_REPORT = 0.5
SENSOR_ABNORMAL = 0.5

# 기준값 규칙. 측정값이 이 이상이면 센서 모델이 정상이라고 해도 센서 이상으로 본다 (연기 %, 온도 °C)
# 2025년 2~6월 데이터에서 놓치는 경보가 없고 오탐이 가장 적은 값 (model/sensor/colab_rule_compare.py의 규칙 2)
SENSOR_LIMIT = {"smoke": 58.5, "heat": 71.2}

# 나올 수 있는 센서 값 범위. 원래 측정값(× 10) 단위이고, 벗어나면 센서 고장으로 본다
SENSOR_RANGE = {"smoke": (0, 1000), "heat": (-300, 1500)}  # 연기 0~100%, 온도 -30~150°C
