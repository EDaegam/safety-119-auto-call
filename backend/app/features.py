"""센서 모델 입력 6개 계산.

model/sensor/colab_sensor_model_save.py 셀 4의 make_features와 같은 계산이다.
학습 때와 계산이 다르면 판정이 틀어지므로, 바꿀 때는 예나님 코드와 같이 바꾼다.
"""
import math
from datetime import datetime

FEATURES = ["val", "is_smoke", "prev", "diff", "gap_min", "max3"]


def make_features(value: float, sensor_type: str, measured_at: datetime,
                  history: list[tuple[datetime, float]]) -> dict[str, float]:
    """history: 같은 감지기의 이전 기록 [(측정 시각, 원래 값)], 오래된 순."""
    val = value * 0.1
    past = [(at, v * 0.1) for at, v in history]
    if past:
        prev_at, prev = past[-1]
        gap_min = (measured_at - prev_at).total_seconds() / 60
    else:
        prev = gap_min = math.nan
    return {
        "val": val,
        "is_smoke": int(sensor_type == "smoke"),
        "prev": prev,
        "diff": val - prev,
        "gap_min": gap_min,
        "max3": max([v for _, v in past[-2:]] + [val]),
    }
