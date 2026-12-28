"""경로와 기준값. 경로는 환경 변수로 바꿀 수 있다."""
import os
from datetime import timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", BACKEND_DIR / "data"))
MODEL_DIR = Path(os.getenv("MODEL_DIR", BACKEND_DIR / "models"))
SAMPLE_IMAGE_DIR = BACKEND_DIR.parent / "data" / "sample" / "images"
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*").split(",")

KST = timezone(timedelta(hours=9))
MAX_IMAGE_BYTES = 10 * 1024 * 1024

# 오탐 원인. 글로 쓰면 "용접", "용접 불꽃"이 따로 세어지므로 정해진 값에서 고른다
DISMISS_CAUSES = {"WELDING": "용접", "LIGHT": "조명·노을", "STEAM_DUST": "수증기·먼지", "SENSOR_FAULT": "센서 고장", "OTHER": "기타"}

# 판정 기준 (API.md 2장)
IMAGE_REVIEW = 0.15
IMAGE_REPORT = 0.5
SENSOR_ABNORMAL = 0.5

# 나올 수 있는 센서 값 범위. 원래 측정값(× 10) 단위이고, 벗어나면 센서 고장으로 본다
SENSOR_RANGE = {"smoke": (0, 1000), "heat": (-300, 1500)}  # 연기 0~100%, 온도 -30~150°C
