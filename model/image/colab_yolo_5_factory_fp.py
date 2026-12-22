# YOLO 5단계: 공장 정상 영상으로 오탐 시험 (학습 아님, 모델 그대로)
# 데이터: CarDA - Car door Assembly Activities Dataset (Zenodo 14644367, CC BY 4.0)
#         자동차 문 조립 라인, 고정 카메라. 불 없음 → 모델이 뭔가 찾으면 전부 오탐
# 가장 작은 파일(ws30, 921.8MB) 하나만 받아서 시험
#
# GPU 런타임 권장. 셀 1, 셀 2(전처리)는 필요 없음 (모델 파일만 있으면 됨)

# ======================= [셀 A] 영상 받기 =======================
!pip -q install -U ultralytics
!apt-get -qq install -y unrar > /dev/null

from google.colab import drive
drive.mount('/content/drive')

import os, subprocess, glob
RAR = '/content/carda_ws30.rar'
URL = 'https://zenodo.org/records/14644367/files/ws30%20-%20svo%20-%20mp4%20-%20bvh.rar?download=1'
if not os.path.exists(RAR):
    subprocess.run(['wget', '-q', '-O', RAR, URL], check=True)
print('받은 파일 크기:', round(os.path.getsize(RAR) / 1e9, 2), 'GB')

os.makedirs('/content/carda', exist_ok=True)
subprocess.run(['unrar', 'x', '-o+', '-inul', RAR, '*.mp4', '/content/carda/'], check=False)
videos = sorted(glob.glob('/content/carda/**/*.mp4', recursive=True))
print('mp4 영상', len(videos), '개')
for v in videos:
    print(' ', v)


# ======================= [셀 B] 사진 자르기 + 오탐 세기 =======================
import cv2, gc
import numpy as np, pandas as pd
from ultralytics import YOLO

BEST  = '/content/drive/MyDrive/yolo_runs/fire4_yolo26n_e20/weights/best.pt'
EVERY = 2.0                     # 몇 초마다 1장 자를지 (비슷한 장면이 너무 많지 않게)
FRAMES = '/content/carda_frames'
os.makedirs(FRAMES, exist_ok=True)

for v in videos:
    cap = cv2.VideoCapture(v)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    step = int(round(fps * EVERY)); i = 0
    tag = os.path.splitext(os.path.basename(v))[0].replace(' ', '_')
    while True:
        ok = cap.grab()
        if not ok:
            break
        if i % step == 0:
            ok, img = cap.retrieve()
            if ok:
                cv2.imwrite(f'{FRAMES}/{tag}_{i:07d}.jpg', img)
        i += 1
    cap.release()
imgs = sorted(glob.glob(f'{FRAMES}/*.jpg'))
print('자른 사진:', len(imgs), '장 (모두 불 없는 정상 공장 장면)')

model = YOLO(BEST)
NAMES = {0: '연기', 1: '불꽃', 2: '큰 불꽃', 3: '더 큰 불꽃'}
rows = []
for k in range(0, len(imgs), 32):
    for r in model.predict(imgs[k:k+32], conf=0.05, imgsz=640, verbose=False):
        conf = r.boxes.conf.cpu().numpy(); cls = r.boxes.cls.cpu().numpy()
        top = int(conf.argmax()) if len(conf) else -1
        rows.append(dict(img=r.path, top=float(conf.max()) if len(conf) else 0.0,
                         cls=NAMES[int(cls[top])] if top >= 0 else ''))
    gc.collect()
R = pd.DataFrame(rows)

print('\n===== 공장 정상 사진 오탐 (기준별) =====')
out = []
for th in [0.05, 0.10, 0.15, 0.20, 0.25, 0.35, 0.45, 0.50]:
    hit = R[R.top >= th]
    out.append({'conf': th, '정상 사진': len(R), '오탐 사진': len(hit),
                '오탐 비율': round(len(hit) / len(R), 3),
                '무엇으로 착각': hit.cls.value_counts().to_dict()})
print(pd.DataFrame(out).to_string(index=False))


# ======================= [셀 C] 오탐 사진 눈으로 보기 =======================
# 무엇을 불·연기로 착각했는지 확인 (기준 0.25 이상, 확신도 높은 순 8장)
import matplotlib.pyplot as plt
bad = R[R.top >= 0.25].sort_values('top', ascending=False).head(8)
if len(bad) == 0:
    print('기준 0.25 이상 오탐 없음')
else:
    res = model.predict(list(bad.img), conf=0.25, imgsz=640, verbose=False)
    fig, axes = plt.subplots(2, 4, figsize=(20, 9))
    for ax, r in zip(axes.ravel(), res):
        ax.imshow(r.plot()[:, :, ::-1]); ax.axis('off')
    for ax in axes.ravel()[len(res):]:
        ax.axis('off')
    plt.tight_layout(); plt.show()
