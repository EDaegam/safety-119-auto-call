"""이미지 모델과 센서 모델.

모델 파일이 있으면 실제 모델을, 없으면 임시 판정(stub)을 쓴다.
어느 쪽인지는 /api/health와 판정의 model_version에 항상 드러난다.
"""
import logging
import threading
from pathlib import Path

from PIL import Image

from .config import IMAGE_REVIEW
from .features import FEATURES

log = logging.getLogger("uvicorn.error")

LABELS = {0: "smoke", 1: "fire", 2: "fire_large", 3: "fire_xlarge"}


class StubImageModel:
    """사진을 보지 않는다. 파일 이름에 fire가 있으면 0.62, unsure가 있으면 0.30으로 정한다."""
    state = version = "stub"

    def predict(self, image: Image.Image, filename: str) -> list[dict]:
        name = filename.lower()
        confidence = 0.62 if "fire" in name else 0.30 if "unsure" in name else None
        if confidence is None:
            return []
        w, h = image.size
        return [{"class_id": 1, "label": LABELS[1], "confidence": confidence,
                 "x": w * 0.4, "y": h * 0.4, "w": w * 0.2, "h": h * 0.2}]


class YoloImageModel:
    state = "loaded"
    version = "fire5_weld_ft10"

    def __init__(self, path: Path):
        from ultralytics import YOLO  # 용량이 커서 모델 파일이 있을 때만 불러온다
        self.model = YOLO(str(path))
        self.lock = threading.Lock()

    def predict(self, image: Image.Image, filename: str) -> list[dict]:
        with self.lock:
            found = self.model.predict(image, conf=IMAGE_REVIEW, verbose=False)[0].boxes
        boxes = []
        for cls, conf, (x1, y1, x2, y2) in zip(found.cls.tolist(), found.conf.tolist(), found.xyxy.tolist()):
            boxes.append({"class_id": int(cls), "label": LABELS[int(cls)], "confidence": conf,
                          "x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1})
        return boxes


class StubSensorModel:
    """실제 화재 기록의 최솟값(온도 71.5°C, 연기 58.9%) 근처를 기준으로 나눈다. SHAP은 없다."""
    state = version = "stub"

    def predict(self, features: dict[str, float]) -> tuple[float, dict[str, float] | None]:
        limit = 55 if features["is_smoke"] else 70
        return (0.95 if features["val"] >= limit else 0.02), None


class XgbSensorModel:
    state = "loaded"
    version = "sensor_model_xgb"

    def __init__(self, path: Path):
        import xgboost
        self.xgb = xgboost
        self.model = xgboost.Booster()
        self.model.load_model(str(path))
        self.lock = threading.Lock()

    def predict(self, features: dict[str, float]) -> tuple[float, dict[str, float] | None]:
        row = self.xgb.DMatrix([[features[f] for f in FEATURES]], feature_names=FEATURES)
        with self.lock:
            prob = float(self.model.predict(row)[0])
            contribs = self.model.predict(row, pred_contribs=True)[0]
        return prob, {f: float(c) for f, c in zip(FEATURES, contribs[:-1])}  # 마지막 칸은 기본값


def load_models(model_dir: Path):
    """파일이 있는데 불러오지 못하면 stub으로 넘어가지 않고 서버를 멈춘다."""
    image_path, sensor_path = model_dir / "best.pt", model_dir / "sensor_model_xgb.json"
    image = YoloImageModel(image_path) if image_path.exists() else StubImageModel()
    sensor = XgbSensorModel(sensor_path) if sensor_path.exists() else StubSensorModel()
    for name, model, path in (("이미지", image, image_path), ("센서", sensor, sensor_path)):
        if model.state == "stub":
            log.warning("%s 모델 파일이 없어 임시 판정을 씁니다: %s", name, path)
    return image, sensor
