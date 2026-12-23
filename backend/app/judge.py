"""이미지 확신도와 센서 이상을 합쳐 최종 판정한다 (API.md 2장)."""
from .config import IMAGE_REPORT, IMAGE_REVIEW, SENSOR_ABNORMAL


def truncate(score: float) -> float:
    """소수 넷째 자리까지 버린다. 반올림하면 기준값을 넘지 않은 점수가 넘은 것처럼 보일 수 있다."""
    return int(score * 10000 + 1e-6) / 10000


def decide(image_score: float, sensor_score: float) -> tuple[str, bool, str]:
    """(판정, 센서 이상 여부, 이유)"""
    abnormal = sensor_score >= SENSOR_ABNORMAL
    if image_score >= IMAGE_REPORT and abnormal:
        decision = "REPORT"
    elif image_score >= IMAGE_REVIEW or abnormal:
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
    reason = (f"이미지 확신도 {_cut(image_score)} ({level}), "
              f"센서 {'이상' if abnormal else '정상'} (확률 {_cut(sensor_score)})")
    return decision, abnormal, reason


def _cut(score: float) -> str:
    return f"{int(score * 100 + 1e-6) / 100:.2f}"
