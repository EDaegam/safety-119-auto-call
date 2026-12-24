# YOLO 9단계: 노을 오탐 시험 (D-Fire test, 학습에 쓰지 않은 사진)
#
# 노을 사진을 불로 잘못 보는지 센다. 학습은 하지 않는다.
#   [셀 1] 준비: 드라이브 연결, D-Fire test 만 꺼내기, 모델 받기
#   [셀 2] 노을 후보 보기: 주황빛이 많은 정상 사진을 골라 번호와 함께 보여 줌
#   [셀 3] 시험: 노을이 아닌 번호를 빼고 모델로 시험
#   [셀 4] 뺀 사진 중 조명 사진 시험
#
# 노을 후보는 색으로만 고르고 모델 결과는 보지 않는다 (결과에 맞춰 사진을 고르지 않기 위해서)
# Colab 메뉴: 런타임 → 런타임 유형 변경 → T4 GPU 선택 후 실행

# ======================= [셀 1] 준비 =======================
!pip -q install -U ultralytics

from google.colab import drive
drive.mount('/content/drive')

import os, urllib.request, zipfile
ZIP  = '/content/drive/MyDrive/D-Fire.zip'
TEST = '/content/dfire_test'
BEST = '/content/best.pt'
URL  = 'https://raw.githubusercontent.com/EDaegam/safety-119-auto-call/main/model/weights/best.pt'

assert os.path.exists(ZIP), f'드라이브에 {ZIP} 파일이 없습니다'
with zipfile.ZipFile(ZIP) as z:
    names = [n for n in z.namelist() if '/test/' in '/' + n and n.lower().endswith(('.jpg', '.jpeg', '.png', '.txt'))]
    for kind in ['images', 'labels']:
        os.makedirs(f'{TEST}/{kind}', exist_ok=True)
        for n in names:
            if f'/{kind}/' in n:
                out = f'{TEST}/{kind}/' + os.path.basename(n)
                if not os.path.exists(out):
                    with open(out, 'wb') as f:
                        f.write(z.read(n))

# 라벨 파일이 비어 있으면 불도 연기도 없는 정상 사진
normal = []
for n in sorted(os.listdir(f'{TEST}/images')):
    label = f'{TEST}/labels/' + os.path.splitext(n)[0] + '.txt'
    if os.path.exists(label) and not open(label).read().strip():
        normal.append(n)
if not os.path.exists(BEST):
    urllib.request.urlretrieve(URL, BEST)
print('test 사진', len(os.listdir(f'{TEST}/images')), '장, 그중 정상', len(normal), '장')


# ======================= [셀 2] 노을 후보 보기 =======================
import numpy as np
import matplotlib.pyplot as plt
from PIL import Image

MAX = 60                             # 최대 몇 장까지 볼지

def look(name):
    im = Image.open(f'{TEST}/images/{name}').convert('RGB').resize((160, 90))
    a = np.asarray(im).astype(int)
    r, g, b = a[:60, :, 0], a[:60, :, 1], a[:60, :, 2]           # 위쪽 2/3 (하늘)
    warm = ((r > 150) & (r - b > 40) & (r >= g)).mean()          # 밝은 주황·노랑·빨강 비율
    tiny = np.asarray(im.convert('L').resize((16, 9))).astype(int)
    return warm, tiny

seen = {n: look(n) for n in normal}
cand, kept = [], []
for n in sorted(normal, key=lambda n: -seen[n][0]):
    warm, tiny = seen[n]
    if warm < 0.05 or len(cand) == MAX:
        break
    if all(np.abs(tiny - k).mean() > 8 for k in kept):           # 거의 똑같은 사진은 한 장만
        cand.append(n); kept.append(tiny)

def show(items, titles, cols=6):
    if not items:
        return
    rows = -(-len(items) // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(cols * 3, rows * 2.2), squeeze=False)
    for ax in axes.flat:
        ax.axis('off')
    for ax, im, t in zip(axes.flat, items, titles):
        ax.imshow(im); ax.set_title(t, fontsize=11)
    plt.tight_layout(); plt.show()

print('노을 후보', len(cand), '장')
show([Image.open(f'{TEST}/images/{n}').convert('RGB') for n in cand], [str(i) for i in range(len(cand))])


# ======================= [셀 3] 시험 =======================
# 위 사진에서 노을이나 햇빛이 아닌 번호를 적기. 예: [3, 7, 12]  모두 노을이면 []
# 12/24 시험에서 쓴 번호. 후보가 같은 순서로 나올 때만 맞으므로 사진을 보고 확인하기
NOT_SUNSET = [0, 2, 4, 11, 12, 13, 14, 19, 26, 29, 36, 45, 47, 48, 51, 54, 55, 56, 58, 59]

from ultralytics import YOLO
model = YOLO(BEST)

def score(names):
    """사진마다 (가장 높은 확신도, 박스를 그린 사진)"""
    out = {}
    for n in names:
        r = model.predict(f'{TEST}/images/{n}', conf=0.05, verbose=False)[0]
        out[n] = (float(r.boxes.conf.max()) if len(r.boxes) else 0.0, r)
    return out

sunset = [n for i, n in enumerate(cand) if i not in NOT_SUNSET]
result = score(sunset)
print(f'노을 사진 {len(sunset)}장')
for limit, meaning in [(0.15, '사람 확인'), (0.5, '즉시 신고 조건 (센서도 이상일 때)')]:
    wrong = sum(s >= limit for s, _ in result.values())
    print(f'  기준 {limit}: 불·연기로 잘못 본 사진 {wrong}장 ({wrong / max(len(sunset), 1):.1%}) - {meaning}')

bad = sorted([n for n in sunset if result[n][0] >= 0.15], key=lambda n: -result[n][0])
print('\n잘못 본 사진:', bad if bad else '없음')
show([result[n][1].plot()[:, :, ::-1] for n in bad[:18]], [f'{cand.index(n)}: {result[n][0]:.2f}' for n in bad[:18]], cols=3)


# ======================= [셀 4] 조명 사진 시험 =======================
# 노을에서 뺀 사진 중 조명이 있는 번호
LIGHT = [12, 13, 14, 29, 45, 48, 55, 56, 58, 59]
light = [cand[i] for i in LIGHT]
light_result = score(light)
print('조명 사진', len(light), '장')
for i, n in zip(LIGHT, light):
    s = light_result[n][0]
    print(i, n, round(s, 2), '← 잘못 봄' if s >= 0.15 else '')
show([light_result[n][1].plot()[:, :, ::-1] for n in light],
     [f'{i}: {light_result[n][0]:.2f}' for i, n in zip(LIGHT, light)], cols=5)
