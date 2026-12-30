import sqlite3
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from conftest import photo
from fastapi.testclient import TestClient

from app.features import FEATURES
from app.main import create_app, now

OPERATOR = {"operator": "관리자1"}

# 12/23까지 쓰던 테이블 구조
OLD_SCHEMA = """
CREATE TABLE sensor_readings (id INTEGER PRIMARY KEY AUTOINCREMENT, detector_id TEXT NOT NULL,
    sensor_type TEXT NOT NULL, value REAL NOT NULL, measured_at TEXT NOT NULL);
CREATE INDEX ix_readings ON sensor_readings (detector_id, measured_at);
CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, reading_id INTEGER NOT NULL REFERENCES sensor_readings (id),
    zone_id TEXT NOT NULL, image_file TEXT NOT NULL, received_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('WAITING', 'CONFIRMED', 'DISMISSED', 'NORMAL')));
CREATE INDEX ix_events_received ON events (received_at);
CREATE TABLE judgments (event_id INTEGER PRIMARY KEY REFERENCES events (id), decision TEXT NOT NULL, reason TEXT NOT NULL,
    image_score REAL NOT NULL, sensor_score REAL NOT NULL, sensor_abnormal INTEGER NOT NULL, features TEXT NOT NULL,
    boxes TEXT NOT NULL, shap TEXT, model_version TEXT NOT NULL);
CREATE TABLE reports (receipt_no TEXT PRIMARY KEY, event_id INTEGER NOT NULL UNIQUE REFERENCES events (id),
    status TEXT NOT NULL, received_at TEXT NOT NULL);
CREATE TABLE event_history (id INTEGER PRIMARY KEY AUTOINCREMENT, event_id INTEGER NOT NULL REFERENCES events (id),
    at TEXT NOT NULL, action TEXT NOT NULL, actor TEXT NOT NULL, detail TEXT NOT NULL);
INSERT INTO sensor_readings VALUES (3, 'SD-1', 'smoke', 900, '2026-12-23T14:00:00+09:00');
INSERT INTO events VALUES (7, 3, 'A동-3층', 'x.jpg', '2026-12-23T14:00:01+09:00', 'CONFIRMED');
INSERT INTO judgments VALUES (7, 'REPORT', '이유', 0.7, 0.9, 1, '{}', '[]', NULL, '{}');
INSERT INTO reports VALUES ('119-20261223-0001', 7, 'RECEIVED', '2026-12-23T14:01:00+09:00');
INSERT INTO event_history VALUES (1, 7, '2026-12-23T14:00:01+09:00', 'DETECTED', 'system', '이유');
"""


def code(res):
    return res.status_code, res.json()["error"]["code"]


def test_full_flow(client, send):
    send(value=0, filename="normal.jpg", measured_at="2026-12-24T13:50:00+09:00")
    res = send()
    assert res.status_code == 201
    event = res.json()
    assert event["status"] == "WAITING" and event["judgment"]["decision"] == "REPORT"
    assert event["sensor"]["features"] == {"val": 90, "is_smoke": 1, "prev": 0, "diff": 90, "gap_min": 10, "max3": 90}
    assert event["judgment"]["boxes"] == [
        {"class_id": 1, "label": "fire", "confidence": 0.62, "x": 80, "y": 40, "w": 40, "h": 20}]
    assert client.get(event["image_url"]).content == photo()

    res = client.post(f"/api/events/{event['id']}/confirm", json={**OPERATOR, "memo": "불꽃 확인"})
    assert res.status_code == 201
    receipt = res.json()["receipt_no"]
    assert receipt.startswith("119-E-") and receipt.endswith("-0001")

    report = client.get(f"/api/reports/{receipt}").json()
    assert report["event_id"] == event["id"]
    assert [h["action"] for h in report["history"]] == ["DETECTED", "CONFIRMED", "RECEIVED"]
    after = client.get(f"/api/events/{event['id']}").json()
    assert (after["status"], after["receipt_no"]) == ("CONFIRMED", receipt)


def test_data_survives_restart(tmp_path):
    def app():
        return TestClient(create_app(tmp_path / "data", tmp_path / "models"))
    with app() as c:
        c.post("/api/events", files={"image": ("fire.jpg", photo())}, data={
            "detector_id": "a", "sensor_type": "heat", "value": 900, "zone_id": "z", "measured_at": "2026-12-24T14:00:00"})
        receipt = c.post("/api/events/1/confirm", json=OPERATOR).json()["receipt_no"]
    with app() as c:
        assert c.get(f"/api/reports/{receipt}").status_code == 200


def test_normal_event_needs_no_action(client, send):
    event = send(value=0, filename="normal.jpg").json()
    assert event["status"] == "NORMAL" and event["judgment"]["boxes"] == []
    assert event["sensor"]["features"]["prev"] is None
    assert code(client.post("/api/events/1/confirm", json=OPERATOR)) == (409, "ALREADY_HANDLED")


def test_dismiss(client, send):
    send()
    res = client.post("/api/events/1/dismiss", json={**OPERATOR, "cause": "WELDING", "reason": "불똥"})
    assert res.status_code == 200 and (res.json()["status"], res.json()["dismiss_cause"]) == ("DISMISSED", "WELDING")
    assert code(client.post("/api/events/1/confirm", json=OPERATOR)) == (409, "ALREADY_HANDLED")


@pytest.mark.parametrize("cause", [None, "", "용접"])
def test_dismiss_needs_a_known_cause(client, send, cause):
    send()
    assert code(client.post("/api/events/1/dismiss", json={**OPERATOR, "cause": cause})) == (400, "INVALID_INPUT")
    assert client.get("/api/events/1").json()["status"] == "WAITING"


def test_causes_match_everywhere():
    """서버 이름표, API, DB가 같은 원인을 쓰는지 본다."""
    from typing import get_args
    from app import config, db, main
    assert get_args(main.DismissCause) == tuple(config.DISMISS_CAUSES)
    assert "('" + "', '".join(config.DISMISS_CAUSES) + "')" in db.SCHEMA


def test_stats(client, send):
    assert client.get("/api/stats").json() == {"zones": [], "causes": []}
    for cause in ("WELDING", "WELDING", "LIGHT"):
        event = send(zone_id="용접장").json()
        client.post(f"/api/events/{event['id']}/dismiss", json={**OPERATOR, "cause": cause})
    first = send(zone_id="창고").json()
    send(zone_id="창고")  # 묶이므로 알림은 1건, 감지는 2번
    client.post(f"/api/events/{first['id']}/confirm", json=OPERATOR)
    send(zone_id="창고")
    send(zone_id="사무실", value=0, filename="normal.jpg")  # 정상은 세지 않는다
    stats = client.get("/api/stats").json()
    assert stats["zones"] == [
        {"zone_id": "용접장", "alerts": 3, "detections": 3, "confirmed": 0, "dismissed": 3, "waiting": 0},
        {"zone_id": "창고", "alerts": 2, "detections": 3, "confirmed": 1, "dismissed": 0, "waiting": 1}]
    assert stats["causes"] == [{"cause": "WELDING", "count": 2, "label": "용접"}, {"cause": "LIGHT", "count": 1, "label": "조명·노을"}]


def test_history_is_per_detector_and_only_past(send):
    send(value=500, detector_id="other", measured_at="2026-12-24T13:00:00+09:00")
    send(value=700, measured_at="2026-12-24T15:00:00+09:00")
    assert send(value=10).json()["sensor"]["features"]["prev"] is None


def test_list_filters(client, send):
    send()
    send(value=0, filename="normal.jpg")
    rows = client.get("/api/events").json()
    assert [r["id"] for r in rows] == [2, 1]
    assert [r["id"] for r in client.get("/api/events?status=WAITING").json()] == [1]
    assert len(client.get("/api/events?limit=1").json()) == 1
    # +를 %2B로 바꾸지 않고 보내도 된다
    assert len(client.get(f"/api/events?since={rows[0]['received_at']}").json()) >= 1
    assert client.get("/api/events?since=2099-01-01T00:00:00+09:00").json() == []


@pytest.mark.parametrize("bad", [
    {"sensor_type": "co"}, {"measured_at": "어제"},
    {"detector_id": ""}, {"zone_id": "가" * 101},
])
def test_invalid_input(client, send, bad, tmp_path):
    assert code(send(**bad)) == (400, "INVALID_INPUT")
    assert client.get("/api/events").json() == []
    assert not list((tmp_path / "data" / "images").iterdir())


def test_not_found_and_missing_body(client, send):
    assert code(client.get("/api/events/99")) == (404, "EVENT_NOT_FOUND")
    assert code(client.get("/api/events/99/image")) == (404, "EVENT_NOT_FOUND")
    assert code(client.post("/api/events/99/confirm", json=OPERATOR)) == (404, "EVENT_NOT_FOUND")
    assert code(client.get("/api/reports/119-0")) == (404, "REPORT_NOT_FOUND")
    send()
    assert code(client.post("/api/events/1/confirm", json={})) == (400, "INVALID_INPUT")


def test_simultaneous_confirms_issue_one_receipt(client, send):
    for i in range(5):
        send(zone_id=f"{i}층")
    ids = [1, 2, 3, 4, 5] * 3
    with ThreadPoolExecutor(15) as pool:
        results = list(pool.map(lambda i: client.post(f"/api/events/{i}/confirm", json=OPERATOR), ids))
    receipts = [r.json()["receipt_no"] for r in results if r.status_code == 201]
    assert len(receipts) == len(set(receipts)) == 5
    assert {r.status_code for r in results} == {201, 409}


@pytest.mark.parametrize("value", ["", None, "nan", "inf", "고장", -999, 99999])
def test_sensor_fault_still_judges_photo(client, send, value):
    send(value=0, filename="normal.jpg", measured_at="2026-12-24T13:50:00+09:00")
    event = send(value=value).json()
    assert event["sensor"]["fault"] and event["sensor"]["value"] is None and event["sensor"]["features"] is None
    judgment = event["judgment"]
    assert judgment["decision"] == "REVIEW" and judgment["image_score"] == 0.62 and len(judgment["boxes"]) == 1
    assert judgment["sensor_score"] is None and judgment["shap"] is None and not judgment["sensor_abnormal"]
    assert "센서 고장" in judgment["reason"]
    assert client.get("/api/events?status=WAITING").json()[0]["sensor_fault"]
    # 고장 기록은 다음 측정의 직전 값으로 쓰지 않는다
    later = send(value=900, zone_id="다른 구역", measured_at="2026-12-24T14:10:00+09:00").json()
    assert later["sensor"]["features"]["prev"] == 0 and not later["sensor"]["fault"]


@pytest.mark.parametrize("sensor_type, value, fault", [
    ("smoke", 0, False), ("smoke", 1000, False), ("smoke", -1, True), ("smoke", 1001, True),
    ("heat", -300, False), ("heat", 1500, False), ("heat", -301, True), ("heat", 1501, True)])
def test_impossible_value_is_sensor_fault(send, sensor_type, value, fault):
    event = send(sensor_type=sensor_type, value=value, filename="normal.jpg").json()
    assert event["sensor"]["fault"] is fault
    if fault:
        assert event["judgment"]["decision"] == "REVIEW" and "나올 수 없는 값" in event["judgment"]["reason"]


def test_sensor_fault_without_fire_is_shown(send):
    event = send(value="", filename="normal.jpg").json()
    assert (event["status"], event["judgment"]["decision"]) == ("WAITING", "REVIEW")


FIELDS = {"detector_id": "SD-1", "sensor_type": "smoke", "value": 900, "zone_id": "A동-3층", "measured_at": "2026-12-24T14:00:00+09:00"}


@pytest.mark.parametrize("files, why", [
    ({}, "사진 없음"), ({"image": ("a.jpg", b"")}, "사진 없음"), ({"image": ("a.jpg", b"not an image")}, "열 수 없는 사진"),
    ({"image": ("a.jpg", photo() + b"0" * 10 * 1024 * 1024)}, "10MB를 넘음"),
])
@pytest.mark.parametrize("value", [900, 0, ""])
def test_missing_photo_still_judges_sensor(client, tmp_path, files, why, value):
    res = client.post("/api/events", data={**FIELDS, "value": value}, files=files)
    assert res.status_code == 201
    event, judgment = res.json(), res.json()["judgment"]
    assert (event["status"], judgment["decision"], judgment["sensor_abnormal"]) == ("WAITING", "REVIEW", value == 900)
    assert why in judgment["reason"] and judgment["image_score"] is None and judgment["boxes"] == []
    assert event["image_url"] is None and code(client.get("/api/events/1/image")) == (404, "IMAGE_NOT_FOUND")
    row = client.get("/api/events").json()[0]
    assert row["image_fault"] and row["image_score"] is None
    assert not list((tmp_path / "data" / "images").iterdir())


def test_photo_is_shown_when_it_comes_later(client, send):
    client.post("/api/events", data=FIELDS)
    event = send(filename="normal.jpg").json()
    assert event["id"] == 1 and event["detected_count"] == 2 and event["image_url"]
    # 사진 없는 감지가 또 와도 있던 사진을 지우지 않는다
    assert client.post("/api/events", data=FIELDS).json()["image_url"]


@pytest.mark.parametrize("zone", [None, "", "   "])
def test_missing_zone_is_alerted(client, send, zone):
    event = send(zone_id=zone).json()
    assert (event["zone_id"], event["zone_known"], event["status"]) == ("위치 모름 (SD-1)", False, "WAITING")
    assert event["judgment"]["decision"] == "REPORT"
    assert send(zone_id=zone).json()["detected_count"] == 2          # 같은 감지기면 묶고
    assert send(zone_id=zone, detector_id="SD-2").json()["id"] == 3  # 다른 감지기면 다른 불일 수 있다
    assert client.get("/api/stats").json()["zones"] == [
        {"zone_id": "위치 모름", "alerts": 2, "detections": 3, "confirmed": 0, "dismissed": 0, "waiting": 2}]


def test_unregistered_zone_is_marked(client, send):
    assert send(zone_id=" A동-3층 ").json()["zone_known"]
    event = send(zone_id="없는 구역").json()
    assert event["zone_id"] == "없는 구역" and not event["zone_known"] and event["status"] == "WAITING"
    assert [r["zone_known"] for r in client.get("/api/events").json()] == [False, True]


def test_sample_zones_are_registered():
    import csv
    from app import config
    with (config.SAMPLE_IMAGE_DIR.parent / "demo.csv").open(encoding="utf-8-sig") as f:
        assert {r["zone_id"] for r in csv.DictReader(f)} - {""} <= set(config.ZONES)


def test_receipt_tells_report_from_review(client, send):
    send(zone_id="1층")
    send(zone_id="2층", value=0, detector_id="SD-2")
    with client.app.state.db.connect(write=True) as conn:   # 글자가 없던 때 접수한 번호
        conn.execute("INSERT INTO reports VALUES (?, 1, 'RECEIVED', '')", (f"119-{now():%Y%m%d}-0001",))
        conn.execute("UPDATE events SET status = 'CONFIRMED' WHERE id = 1")
    send(zone_id="3층", detector_id="SD-3")
    review = client.post("/api/events/2/confirm", json=OPERATOR).json()["receipt_no"]
    report = client.post("/api/events/3/confirm", json=OPERATOR).json()["receipt_no"]
    # 예전 번호, C, E가 하루 안에서 번호를 이어서 쓴다
    assert (review, report) == (f"119-C-{now():%Y%m%d}-0002", f"119-E-{now():%Y%m%d}-0003")
    assert client.get(f"/api/reports/{review}").json()["event_id"] == 2


def test_same_fire_is_one_alert_and_one_receipt(client, send):
    results = [send().json() for _ in range(5)]
    assert {r["id"] for r in results} == {1}
    assert [r["detection"]["merged"] for r in results] == [False, True, True, True, True]
    alerts = client.get("/api/events").json()
    assert len(alerts) == 1 and alerts[0]["detected_count"] == 5
    receipt = client.post("/api/events/1/confirm", json=OPERATOR).json()["receipt_no"]
    assert code(client.post("/api/events/3/confirm", json=OPERATOR)) == (409, "ALREADY_HANDLED")
    # 묶인 기록도 지워지지 않는다
    assert client.get("/api/events/3").json()["merged_into"] == 1
    # 관리자가 처리한 뒤에 또 울리면 새 알림이다
    again = send().json()
    assert again["id"] == 6 and again["status"] == "WAITING" and not again["detection"]["merged"]
    assert client.get("/api/events/1").json()["receipt_no"] == receipt


def test_review_is_escalated_to_report(client, send):
    first = send(value=0).json()
    assert first["judgment"]["decision"] == "REVIEW"
    second = send(value=900, detector_id="SD-2", image=photo("PNG")).json()
    assert second["id"] == 1 and second["judgment"]["decision"] == "REPORT" and second["sensor"]["detector_id"] == "SD-2"
    assert client.get("/api/events/1/image").content == photo("PNG")
    # 다시 약해져도 즉시 신고를 내리지 않는다
    third = send(value=0).json()
    assert third["judgment"]["decision"] == "REPORT" and third["detection"]["decision"] == "REVIEW"
    receipt = client.post("/api/events/1/confirm", json=OPERATOR).json()["receipt_no"]
    assert receipt.startswith("119-E-")   # 접수를 누른 순간의 판정을 따른다
    history = client.get(f"/api/reports/{receipt}").json()["history"]
    assert [h["action"] for h in history] == ["DETECTED", "ESCALATED", "CONFIRMED", "RECEIVED"]


def test_photo_with_fire_replaces_photo_without(send):
    send(value="", filename="normal.jpg")
    event = send(value="").json()
    assert event["id"] == 1 and event["judgment"]["image_score"] == 0.62


def test_high_value_is_abnormal_even_if_model_says_normal(client, send, monkeypatch):
    monkeypatch.setattr(client.app.state.sensor_model, "predict", lambda features: (0.1, None))
    high = send(value=800).json()["judgment"]
    assert (high["decision"], high["sensor_abnormal"], high["sensor_score"]) == ("REPORT", True, 0.1)
    assert "기준값 58.5% 이상" in high["reason"]
    assert send(value=500, zone_id="A동-1층", filename="normal.jpg").json()["judgment"]["decision"] == "NORMAL"
    assert send(value=720, sensor_type="heat", zone_id="A동-2층").json()["judgment"]["sensor_abnormal"]


def test_other_zone_and_normal_are_not_merged(client, send):
    send()
    assert send(zone_id="B동-1층").json()["id"] == 2
    normal = send(value=0, filename="normal.jpg").json()
    assert normal["id"] == 3 and normal["status"] == "NORMAL"
    assert client.get("/api/events/1").json()["detected_count"] == 1


def test_simultaneous_detections_make_one_alert(client, send):
    with ThreadPoolExecutor(10) as pool:
        ids = {r.json()["id"] for r in pool.map(lambda _: send(), range(20))}
    alerts = client.get("/api/events").json()
    assert len(ids) == len(alerts) == 1 and alerts[0]["detected_count"] == 20


def test_since_finds_alert_that_was_detected_again(client, send, monkeypatch):
    from datetime import datetime
    from app import config, main
    at = lambda minute: lambda: datetime(2026, 12, 24, 14, minute, tzinfo=config.KST)
    monkeypatch.setattr(main, "now", at(0))
    send()
    send(zone_id="B동-1층")
    monkeypatch.setattr(main, "now", at(5))
    send()
    assert [r["id"] for r in client.get("/api/events").json()] == [1, 2]
    assert [r["id"] for r in client.get("/api/events?since=2026-12-24T14:03:00").json()] == [1]


def test_old_database_is_migrated(tmp_path):
    (tmp_path / "data").mkdir()
    conn = sqlite3.connect(tmp_path / "data" / "app.db")
    conn.executescript(OLD_SCHEMA)
    conn.close()
    for _ in range(2):  # 다시 켜도 한 번만 옮긴다
        with TestClient(create_app(tmp_path / "data", tmp_path / "models")) as c:
            old = c.get("/api/events/7").json()
            assert (old["detected_count"], old["judgment"]["sensor_score"]) == (1, 0.9)
            assert c.get("/api/reports/119-20261223-0001").json()["event_id"] == 7
    conn = sqlite3.connect(tmp_path / "data" / "app.db")
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert not [n for n, in conn.execute("SELECT name FROM sqlite_master") if n.startswith("old_")]
    assert "old_" not in "".join(s or "" for s, in conn.execute("SELECT sql FROM sqlite_master"))
    conn.close()
    with TestClient(create_app(tmp_path / "data", tmp_path / "models")) as c:
        new = c.post("/api/events", files={"image": ("fire.jpg", photo())}, data={
            "detector_id": "a", "sensor_type": "smoke", "value": "", "zone_id": "z", "measured_at": "2026-12-24T14:00:00"})
        assert new.status_code == 201 and new.json()["id"] == 8


def test_version_1_database_gets_cause_column(tmp_path, client):
    with client.app.state.db.connect() as conn:
        conn.executescript("ALTER TABLE events DROP COLUMN dismiss_cause; PRAGMA user_version = 1;"
                           "INSERT INTO sensor_readings VALUES (1, 'a', 'smoke', 900, 't');"
                           "INSERT INTO events (id, reading_id, zone_id, image_file, received_at, last_received_at, status)"
                           " VALUES (1, 1, 'z', 'x.jpg', 't', 't', 'DISMISSED');")
    with TestClient(create_app(tmp_path / "data", tmp_path / "models")) as c:
        assert c.get("/api/stats").json()["causes"] == [{"cause": None, "count": 1, "label": "기록 없음"}]


def test_demo_page(client):
    res = client.get("/")
    assert res.status_code == 200 and "시연 화면" in res.text


def test_sample_images(client):
    for name in ("fire.jpg", "normal.jpg"):
        res = client.get(f"/api/samples/{name}")
        assert res.status_code == 200 and res.content[:2] == b"\xff\xd8"
    assert client.get("/api/samples/other.jpg").status_code == 400


def test_stub_is_reported(client, send):
    assert client.get("/api/health").json() == {"status": "ok", "models": {"image": "stub", "sensor": "stub"}}
    judgment = send().json()["judgment"]
    assert judgment["model_version"] == {"image": "stub", "sensor": "stub"} and judgment["shap"] is None


def test_xgboost_file_is_used(tmp_path):
    """예나님 모델과 같은 입력 구성으로 작은 모델을 만들어 연결 부분을 확인한다."""
    import xgboost
    rng = np.random.default_rng(0)
    x = rng.uniform(0, 100, (400, 6))
    train = xgboost.DMatrix(x, label=x[:, 0] > 50, feature_names=FEATURES)
    models = tmp_path / "models"
    models.mkdir()
    xgboost.train({"objective": "binary:logistic"}, train, 10).save_model(models / "sensor_model_xgb.json")
    with TestClient(create_app(tmp_path / "data", models)) as c:
        assert c.get("/api/health").json()["models"]["sensor"] == "loaded"
        judgment = c.post("/api/events", files={"image": ("normal.png", photo("PNG"))}, data={
            "detector_id": "a", "sensor_type": "smoke", "value": 900, "zone_id": "z",
            "measured_at": "2026-12-24T14:00:00"}).json()["judgment"]
    assert judgment["decision"] == "REVIEW" and judgment["sensor_abnormal"]
    assert {s["feature"] for s in judgment["shap"]} == set(FEATURES)
    assert judgment["shap"][0]["feature"] == "val"
