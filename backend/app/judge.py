"""이미지 확신도와 센서 이상을 합쳐 최종 판정한다 (API.md 2장)."""
from .config import IMAGE_REPORT, IMAGE_REVIEW, SENSOR_ABNORMAL


def truncate(score: float) -> float:
    """소수 넷째 자리까지 버린다. 반올림하면 기준값을 넘지 않은 점수가 넘은 것처럼 보일 수 있다."""
    return int(score * 10000 + 1e-6) / 10000


def decide(image_score: float, sensor_score: float | None) -> tuple[str, bool, str]:
    """(판정, 센서 이상 여부, 이유). sensor_score가 None이면 센서 고장이라 사진만으로 판정한다."""
    fault = sensor_score is None
    abnormal = not fault and sensor_score >= SENSOR_ABNORMAL
    if image_score >= IMAGE_REPORT and abnormal:
        decision = "REPORT"
    elif image_score >= IMAGE_REVIEW or abnormal or fault:  # 센서가 고장 나면 사진이 정상이어도 사람이 본다
        decision = "REVIEW"
    else:
        decision = "NORMAL"

    if image_score >= IMAGE_REPORT:
        level = f"{IMAGE_REPORT} 이상"
    elif image_score >= IMAGE_REVIEW:
        level = f"{IMAGE_REVIEW} 이상 {IMAGE_REPORT} 미만"
    else:
        level = f"{IMAGE_REVIEW} 미만"
    # 반올림하면 0.496이 "0.50 (0.5 미만)"처럼 보이므로 소수 셋째 자리에서 버린다
    sensor = ("센서 고장 (쓸 수 있는 측정값 없음)" if fault else
              f"센서 {'이상' if abnormal else '정상'} (확률 {_cut(sensor_score)})")
    return decision, abnormal, f"이미지 확신도 {_cut(image_score)} ({level}), {sensor}"


def severity(decision: str, image_score: float, abnormal: bool) -> tuple[bool, int, bool]:
    """같은 알림에 묶인 감지 중 화면에 보여줄 것을 고르는 순서. 클수록 위험하다."""
    level = (image_score >= IMAGE_REVIEW) + (image_score >= IMAGE_REPORT)
    return decision == "REPORT", level, abnormal


def _cut(score: float) -> str:
    return f"{int(score * 100 + 1e-6) / 100:.2f}"
