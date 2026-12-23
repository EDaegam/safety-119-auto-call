from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from conftest import photo
from fastapi.testclient import TestClient

from app.features import FEATURES
from app.main import create_app

OPERATOR = {"operator": "관리자1"}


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
    assert receipt.startswith("119-") and receipt.endswith("-0001")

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
    res = client.post("/api/events/1/dismiss", json={**OPERATOR, "reason": "용접 불똥"})
    assert res.status_code == 200 and res.json()["status"] == "DISMISSED"
    assert code(client.post("/api/events/1/confirm", json=OPERATOR)) == (409, "ALREADY_HANDLED")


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
    {"value": "nan"}, {"value": "abc"}, {"sensor_type": "co"}, {"measured_at": "어제"},
    {"detector_id": ""}, {"image": b"not an image"},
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
    for _ in range(5):
        send()
    ids = [1, 2, 3, 4, 5] * 3
    with ThreadPoolExecutor(15) as pool:
        results = list(pool.map(lambda i: client.post(f"/api/events/{i}/confirm", json=OPERATOR), ids))
    receipts = [r.json()["receipt_no"] for r in results if r.status_code == 201]
    assert len(receipts) == len(set(receipts)) == 5
    assert {r.status_code for r in results} == {201, 409}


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
