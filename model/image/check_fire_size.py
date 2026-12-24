"""크기 보정 시험: Home fire 사진을 확대해서 단계가 원래대로 나오는지 센다.

실행: python check_fire_size.py <home-fire 폴더> <val 또는 test> [사진 수] [나눌 수] [번호]
정답은 확대하기 전 라벨의 넓이로 정한 단계다. 사진을 잘라 키운 것이라 실제 줌 카메라 시험은 아니다.
"""
import json
import random
import sys
from pathlib import Path

from PIL import Image
from ultralytics import YOLO

from fire_size import SMOKE, correct_fire_size, fire_level

ZOOMS = (1, 1.5, 2, 3)
CONF = 0.15


def cases(root: Path, split: str, count: int):
    """가장 큰 불이 '불꽃'이나 '큰 불꽃'인 사진만 고른다. '더 큰 불꽃'은 더 커질 단계가 없다."""
    found = []
    for label in sorted((root / split / "labels").glob("*.txt")):
        boxes = [list(map(float, line.split()[1:5])) for line in label.read_text().splitlines()
                 if line.split()[:1] == ["0"]]           # Home fire는 0이 불꽃
        image = next((root / split / "images").glob(f"{glob_escape(label.stem)}.*"), None)
        if boxes and image:
            box = max(boxes, key=lambda b: b[2] * b[3])
            if fire_level(box[2] * box[3]) < 3:
                found.append((image, box))
    random.Random(0).shuffle(found)
    return found[:count]


def glob_escape(text: str) -> str:
    return "".join(f"[{c}]" if c in "*?[" else c for c in text)


def main():
    root, split = Path(sys.argv[1]), sys.argv[2]
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 300
    parts, part = (int(sys.argv[4]), int(sys.argv[5])) if len(sys.argv) > 5 else (1, 0)
    model = YOLO(str(Path(__file__).resolve().parent.parent / "weights" / "best.pt"))
    rows = []
    for image, (cx, cy, bw, bh) in cases(root, split, count)[part::parts]:
        photo = Image.open(image).convert("RGB")
        W, H = photo.size
        for zoom in ZOOMS:
            w, h = W / zoom, H / zoom
            left, top = min(max(cx * W - w / 2, 0), W - w), min(max(cy * H - h / 2, 0), H - h)
            view = photo.crop((round(left), round(top), round(left + w), round(top + h))).resize((W, H))
            px, py = (cx * W - left) * zoom, (cy * H - top) * zoom       # 확대한 사진에서 불의 가운데
            found = model.predict(view, conf=CONF, verbose=False)[0].boxes
            hits = [(p, int(c), b) for p, c, b in zip(found.conf.tolist(), found.cls.tolist(), found.xyxy.tolist())
                    if int(c) != SMOKE and b[0] <= px <= b[2] and b[1] <= py <= b[3]]
            row = {"image": image.name, "zoom": zoom, "truth": fire_level(bw * bh), "found": bool(hits)}
            if hits:
                _, cls, (x1, y1, x2, y2) = max(hits)
                fixed = correct_fire_size(cls, x1, y1, x2 - x1, y2 - y1, W, H, zoom)
                row |= {"before": cls, "after": fixed["class_id"], "cut_off": fixed["cut_off"],
                        "no_edge_rule": min(cls, fire_level(fixed["actual_area"]))}
            rows.append(row)
    print(json.dumps(rows))


if __name__ == "__main__":
    main()
