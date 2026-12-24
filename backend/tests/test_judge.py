import math
from datetime import datetime, timedelta

import pytest

from app.features import FEATURES, make_features
from app.judge import decide, severity, truncate

T = datetime(2025, 7, 17, 18, 0)


@pytest.mark.parametrize("image, sensor, expected", [
    (0.5, 0.5, "REPORT"), (0.9, 0.49, "REVIEW"), (0.49, 0.9, "REVIEW"), (0.15, 0.1, "REVIEW"),
    (0.14, 0.5, "REVIEW"), (0.0, 0.9, "REVIEW"), (0.149, 0.499, "NORMAL"), (0.0, 0.0, "NORMAL"),
])
def test_decision_table(image, sensor, expected):
    assert decide(image, sensor)[0] == expected


@pytest.mark.parametrize("image", [0.0, 0.3, 0.9])
def test_sensor_fault_always_needs_a_person(image):
    decision, abnormal, reason = decide(image, None)
    assert (decision, abnormal) == ("REVIEW", False) and "센서 고장" in reason


def test_severity_order():
    steps = [("REVIEW", 0.0, False), ("REVIEW", 0.0, True), ("REVIEW", 0.2, False), ("REVIEW", 0.6, False), ("REPORT", 0.5, True)]
    ranks = [severity(*s) for s in steps]
    assert ranks == sorted(set(ranks))
    assert severity("REVIEW", 0.6, False) == severity("REVIEW", 0.9, False)  # 확신도가 조금 흔들려도 화면을 바꾸지 않는다


def test_reason_does_not_round_up_over_threshold():
    assert "0.49 (0.15 이상 0.5 미만)" in decide(0.4999, 0.1)[2]
    assert "0.62 (0.5 이상)" in decide(0.62, 0.97)[2]


def test_truncate_never_crosses_threshold():
    assert truncate(0.49999) == 0.4999 and truncate(0.99997) == 0.9999
    assert [truncate(x) for x in (0.15, 0.5, 0.57, 0.62, 1.0)] == [0.15, 0.5, 0.57, 0.62, 1.0]


def test_features_with_history():
    history = [(T, 950), (T + timedelta(minutes=5), 100), (T + timedelta(minutes=10), 0)]
    f = make_features(900, "smoke", T + timedelta(minutes=20), history)
    assert list(f) == FEATURES
    assert f == {"val": 90, "is_smoke": 1, "prev": 0, "diff": 90, "gap_min": 10, "max3": 90}


def test_features_first_record():
    f = make_features(241, "heat", T, [])
    assert f["is_smoke"] == 0 and f["max3"] == f["val"] == pytest.approx(24.1)
    assert all(math.isnan(f[k]) for k in ("prev", "diff", "gap_min"))
