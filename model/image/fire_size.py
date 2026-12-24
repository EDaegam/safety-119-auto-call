"""확대한 CCTV 사진에서 불꽃 크기 단계를 바로잡는다.

이미지 모델은 불꽃 박스가 화면에서 차지하는 넓이로 단계를 나눠 학습했다.
그래서 같은 불이라도 카메라를 확대하면 더 큰 단계로 나온다.
확대 배율을 알면 넓이를 배율의 제곱으로 나눠 확대하기 전 넓이로 되돌릴 수 있다.

바꾸는 것은 크기 단계뿐이다. 확신도와 신고 판정에는 쓰지 않는다.
배율 1은 그 카메라의 평소 화면이다. 카메라와 불 사이의 거리는 보정하지 못한다.
"""
SMOKE, FIRE, BIG_FIRE, BIGGER_FIRE = 0, 1, 2, 3
SMALL, BIG = 0.05, 0.20      # 학습 때 쓴 기준 (colab_yolo_2_train.py)
EDGE = 0.01                  # 화면 끝에서 1% 안이면 잘린 것으로 본다


def fire_level(area: float) -> int:
    """화면에서 차지하는 넓이(0~1) → 불꽃 단계."""
    return FIRE if area < SMALL else BIG_FIRE if area < BIG else BIGGER_FIRE


def touches_edge(x: float, y: float, w: float, h: float, image_w: int, image_h: int) -> bool:
    return (x <= image_w * EDGE or y <= image_h * EDGE
            or x + w >= image_w * (1 - EDGE) or y + h >= image_h * (1 - EDGE))


def correct_fire_size(class_id: int, x: float, y: float, w: float, h: float,
                      image_w: int, image_h: int, zoom: float = 1.0) -> dict:
    """박스 하나의 단계를 확대 배율에 맞게 고친다.

    x, y는 박스 왼쪽 위, w, h는 너비와 높이(픽셀). backend의 boxes와 같은 형식이다.
    cut_off가 True면 불이 화면 밖으로 이어질 수 있어 단계를 낮추지 않는다.
    """
    if not zoom >= 1:
        raise ValueError("zoom은 1 이상이어야 합니다")
    screen = w * h / (image_w * image_h)
    actual = screen / zoom ** 2
    cut_off = zoom > 1 and touches_edge(x, y, w, h, image_w, image_h)
    level = class_id
    if class_id != SMOKE and zoom > 1 and not cut_off:
        level = min(class_id, fire_level(actual))      # 확대 때문에 커진 것만 낮춘다
    return {"class_id": level, "screen_area": screen, "actual_area": actual, "cut_off": cut_off}
