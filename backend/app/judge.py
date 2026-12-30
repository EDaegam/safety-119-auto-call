"""이미지 확신도와 센서 이상을 합쳐 최종 판정한다 (API.md 2장)."""
from .config import IMAGE_REPORT, IMAGE_REVIEW, SENSOR_ABNORMAL, SENSOR_LIMIT


VIDEO_ONLY = "동영상"   # 동영상으로 감지해서 센서가 없을 때 decide의 sensor_fault에 넣는 값


def truncate(score: float) -> float:
    """소수 넷째 자리까지 버린다. 반올림하면 기준값을 넘지 않은 점수가 넘은 것처럼 보일 수 있다."""
    return int(score * 10000 + 1e-6) / 10000


def over_limit(value: float, sensor_type: str) -> str:
    """측정값(% 또는 °C)이 기준값 이상이면 그 내용을, 아니면 빈 글자를 준다."""
    limit = SENSOR_LIMIT[sensor_type]
    # 0.1을 곱하며 생긴 오차 때문에 기준값과 같은 값이 빠지지 않게 한다
    return f"기준값 {limit:g}{'%' if sensor_type == 'smoke' else '°C'} 이상" if round(value, 4) >= limit else ""


def decide(image_score: float | None, sensor_score: float | None,
           image_fault: str = "사진 없음", sensor_fault: str = "측정값 없음",
           limit: str = "") -> tuple[str, bool, str]:
    """(판정, 센서 이상 여부, 이유). 점수가 None이면 그쪽이 고장이라 남은 쪽만으로 판정한다. *_fault는 고장 내용.

    센서는 모델이 이상이라고 하거나 측정값이 기준값 이상이면(limit, over_limit의 결과) 이상으로 본다.
    """
    fault = image_score is None or sensor_score is None
    by_model = sensor_score is not None and sensor_score >= SENSOR_ABNORMAL
    abnormal = by_model or (sensor_score is not None and bool(limit))
    seen = image_score or 0
    if seen >= IMAGE_REPORT and abnormal:
        decision = "REPORT"
    elif seen >= IMAGE_REVIEW or abnormal or fault:  # 하나라도 고장 나면 남은 쪽이 정상이어도 사람이 본다
        decision = "REVIEW"
    else:
        decision = "NORMAL"

    if seen >= IMAGE_REPORT:
        level = f"{IMAGE_REPORT} 이상"
    elif seen >= IMAGE_REVIEW:
        level = f"{IMAGE_REVIEW} 이상 {IMAGE_REPORT} 미만"
    else:
        level = f"{IMAGE_REVIEW} 미만"
    # 반올림하면 0.496이 "0.50 (0.5 미만)"처럼 보이므로 소수 셋째 자리에서 버린다
    image = f"카메라 이상 ({image_fault})" if image_score is None else f"이미지 확신도 {_cut(image_score)} ({level})"
    sensor = ("센서 없음 (동영상만 확인)" if sensor_score is None and sensor_fault == VIDEO_ONLY else
              f"센서 고장 ({sensor_fault})" if sensor_score is None else
              f"센서 {'이상' if abnormal else '정상'} (확률 {_cut(sensor_score)}{', ' + limit if limit and not by_model else ''})")
    return decision, abnormal, f"{image}, {sensor}"


def severity(decision: str, image_score: float, abnormal: bool, has_photo: bool = True) -> tuple[bool, int, bool, bool]:
    """같은 알림에 묶인 감지 중 화면에 보여줄 것을 고르는 순서. 클수록 위험하다. 같으면 사진이 있는 쪽을 보여준다."""
    level = (image_score >= IMAGE_REVIEW) + (image_score >= IMAGE_REPORT)
    return decision == "REPORT", level, abnormal, has_photo


def _cut(score: float) -> str:
    return f"{int(score * 100 + 1e-6) / 100:.2f}"
