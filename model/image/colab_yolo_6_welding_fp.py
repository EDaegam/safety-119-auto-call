# YOLO 6단계: 용접 불꽃으로 오탐 시험 (학습 아님, 모델 그대로)
# 데이터: AI Hub 용접·용단 불티 비산 데이터 (dataSetSn=71901), Validation MIG
#   - VS_MIG.tar : 사진 (드라이브 맨 위에 tar 그대로)
#   - VL_MIG.zip : 라벨 (part0 이름을 바꾼 zip, 드라이브 맨 위)
# 컬러(RGB) 사진만 사용. 열화상(IR)은 안 씀 (우리 카메라는 컬러)
# 라벨에서 '착화'(spatter_form = 2) 가 있는 사진은 진짜 불이 붙은 것일 수 있어서 따로 셈
#
# GPU 런타임 권장. 학습 코드의 셀 1, 셀 2 는 필요 없음

# ======================= [셀 A] 압축 풀기 =======================
!pip -q install -U ultralytics

from google.colab import drive
drive.mount('/content/drive')

import os, glob, subprocess, re
VS_TAR = '/content/drive/MyDrive/download (1).tar'   # 드라이브에 올린 사진 tar 이름
VL_ZIP = '/content/drive/MyDrive/VL_MIG.zip'
W = '/content/weld'
os.makedirs(f'{W}/tar', exist_ok=True)

# 1) tar 풀기 → 안에 VS_MIG.zip.part0, part1 ... 조각들
subprocess.run(['tar', '-xf', VS_TAR, '-C', f'{W}/tar'], check=True)
parts = glob.glob(f'{W}/tar/**/VS_MIG.zip.part*', recursive=True)
parts = sorted(parts, key=lambda p: int(re.search(r'part(\d+)$', p).group(1)))
print('조각', len(parts), '개:', [os.path.basename(p) for p in parts])

# 2) 조각 이어 붙여서 zip 하나로 → 풀기
with open(f'{W}/VS_MIG.zip', 'wb') as out:
    for p in parts:
        with open(p, 'rb') as f:
            while True:
                b = f.read(1 << 24)
                if not b:
                    break
                out.write(b)
        os.remove(p)                                   # 디스크 아끼기
subprocess.run(['unzip', '-q', '-o', f'{W}/VS_MIG.zip', '-d', f'{W}/img'], check=True)
os.remove(f'{W}/VS_MIG.zip')
subprocess.run(['unzip', '-q', '-o', VL_ZIP, '-d', f'{W}/lab'], check=True)

pngs = glob.glob(f'{W}/img/**/RGB/*.png', recursive=True)
jsons = glob.glob(f'{W}/lab/**/RGB/*.json', recursive=True)
print('컬러 사진', len(pngs), '장 / 컬러 라벨', len(jsons), '개')


# ======================= [셀 B] 라벨 읽기 + 예측 + 오탐 세기 =======================
import json, gc
import numpy as np, pandas as pd
from ultralytics import YOLO

def find_values(obj, key):
    """json 안 어디에 있든 key 의 값을 모두 찾기"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from find_values(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from find_values(v, key)

png_of = {os.path.splitext(os.path.basename(p))[0]: p for p in pngs}
rows = []
for j in jsons:
    d = json.load(open(j, encoding='utf-8-sig'))
    name = d['images']['file_name']
    if name not in png_of:
        continue
    forms = list(find_values(d.get('spatter_annotations', []), 'spatter_form'))
    rows.append(dict(img=png_of[name], video=d['work_process']['work_id'],
                     stage=d['annotations'].get('weld_progress'),
                     n_spatter=len(d.get('spatter_annotations', [])),
                     ignition=any(int(f) == 2 for f in forms if f is not None)))
L = pd.DataFrame(rows)
print('라벨과 맞춘 사진:', len(L), '장 / 영상', L.video.nunique(), '개 / 착화 사진', int(L.ignition.sum()), '장')

BEST = '/content/drive/MyDrive/yolo_runs/fire4_yolo26n_e20/weights/best.pt'
model = YOLO(BEST)
NAMES = {0: '연기', 1: '불꽃', 2: '큰 불꽃', 3: '더 큰 불꽃'}
top, top_cls = [], []
imgs = list(L.img)
for k in range(0, len(imgs), 32):
    for r in model.predict(imgs[k:k+32], conf=0.05, imgsz=640, verbose=False):
        c = r.boxes.conf.cpu().numpy(); s = r.boxes.cls.cpu().numpy()
        top.append(float(c.max()) if len(c) else 0.0)
        top_cls.append(NAMES[int(s[c.argmax()])] if len(c) else '')
    gc.collect()
L['top'], L['cls'] = top, top_cls

STAGE = {1: '1 발생', 2: '2 비산1', 3: '3 비산2', 4: '4 비산3', 5: '5 소멸'}
N = L[~L.ignition]          # 착화 없는 용접 사진 = 불이 아님 → 찾으면 오탐

print('\n===== 용접 사진 오탐 (착화 제외, 기준별) =====')
out = []
for th in [0.05, 0.10, 0.15, 0.20, 0.25, 0.35, 0.45, 0.50]:
    hit = N[N.top >= th]
    out.append({'conf': th, '용접 사진': len(N), '오탐 사진': len(hit),
                '오탐 비율': round(len(hit) / max(len(N), 1), 3),
                '무엇으로 착각': hit.cls.value_counts().to_dict()})
print(pd.DataFrame(out).to_string(index=False))

print('\n===== 용접 단계별 오탐 비율 (착화 제외) =====')
print(pd.DataFrame({th: N.groupby(N.stage.map(STAGE)).top.apply(lambda s: round((s >= th).mean(), 3))
                    for th in [0.15, 0.25, 0.45]}).assign(사진수=N.groupby(N.stage.map(STAGE)).size()))

print('\n===== 영상별 오탐 비율 (착화 제외, conf 0.25 / 0.45) =====')
print(N.groupby('video').agg(사진수=('top', 'size'),
                             오탐_0_25=('top', lambda s: round((s >= 0.25).mean(), 3)),
                             오탐_0_45=('top', lambda s: round((s >= 0.45).mean(), 3))))

I = L[L.ignition]
if len(I):
    print(f'\n===== 착화 사진 {len(I)}장: 불·연기로 찾은 비율 =====')
    for th in [0.15, 0.25, 0.45]:
        print(f'  conf {th}: {round((I.top >= th).mean(), 3)}')


# ======================= [셀 C] 오탐 사진 눈으로 보기 =======================
import matplotlib.pyplot as plt
bad = N[N.top >= 0.25].sort_values('top', ascending=False).head(8)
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
