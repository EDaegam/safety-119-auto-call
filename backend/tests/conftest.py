import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.main import create_app  # noqa: E402


def photo(fmt="JPEG"):
    buf = io.BytesIO()
    Image.new("RGB", (200, 100), "orange").save(buf, fmt)
    return buf.getvalue()


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "data", tmp_path / "models")) as c:
        yield c


@pytest.fixture
def send(client):
    def _send(value=900, filename="fire.jpg", image=None, **fields):
        data = {"detector_id": "SD-1", "sensor_type": "smoke", "value": value, "zone_id": "A동-3층",
                "measured_at": "2026-12-24T14:00:00+09:00", **fields}
        return client.post("/api/events", data=data, files={"image": (filename, image or photo())})
    return _send
