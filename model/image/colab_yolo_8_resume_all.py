# 런타임이 끊겼을 때 한 번에 복구 + 재학습 이어서 하기 (셀 하나에 전부 붙여 넣고 실행)
# 순서: 준비 → 화재 데이터(fire4) → 용접 데이터 풀기 → 합치기(fire5) → 재학습 이어서
# 재학습이 끝나면 colab_yolo_7_retrain_weld.py 의 [셀 3](비교)만 새 셀에서 실행

# YOLO 7단계: 용접 사진을 '불 아님'으로 넣어서 다시 학습 + 이전 모델과 비교
#
# 이유: 지금 모델이 용접 불꽃(아크 + 불티 뭉치)을 불꽃으로 착각함 (conf 0.25 에서 9.1%)
# 방법: 용접 영상 12개를 '영상 단위'로 나눔 → 학습 7개 / 검증 2개 / 시험 3개
#       학습·검증 용접 사진은 박스 없는 사진(= 불 아님)으로 추가
#       시험 용접 영상 3개는 학습에 절대 안 씀
#       이전 모델(best.pt)에서 이어서 10회차 추가 학습 (처음부터 하는 것보다 빠름, 약 1시간)
#
MIN_FIND = 0.99
MAX_FP   = 0.01

# ======================= 1) 준비 =======================
!pip -q install -U ultralytics kagglehub

from google.colab import drive
drive.mount('/content/drive')

import os, glob, subprocess
ZIP   = '/content/drive/MyDrive/D-Fire.zip'
DFIRE = '/content/D-Fire'
if not os.path.exists(DFIRE):
    print('D-Fire 압축 푸는 중...')
    subprocess.run(['unzip', '-q', ZIP, '-d', DFIRE], check=True)

import kagglehub
HOME = kagglehub.dataset_download('pengbo00/home-fire-dataset')
print('준비 끝')


# ======================= 2) 화재 데이터 (fire4) =======================
import pandas as pd

OUT = '/content/fire4'               # 합친 데이터가 만들어질 곳
SMALL, BIG = 0.05, 0.20              # 기준: 5%, 20%
NAMES = {0: 'smoke', 1: 'fire', 2: 'big_fire', 3: 'bigger_fire'}

# 원래 번호 → 연기/불꽃
#   D-Fire   : 0=연기 1=불꽃
#   Home fire: 0=불꽃 1=연기 (사진으로 확인함)
SRC = [('df', DFIRE, {0: 'smoke', 1: 'fire'}),
       ('hf', HOME,  {0: 'fire',  1: 'smoke'})]

def fire_level(area):
    if area < SMALL:
        return 1
    if area < BIG:
        return 2
    return 3

def find_image(label_path):
    base = os.path.splitext(label_path.replace('/labels/', '/images/'))[0]
    for ext in ['.jpg', '.jpeg', '.png', '.JPG', '.PNG']:
        if os.path.exists(base + ext):
            return base + ext
    return None

count = []
for split in ['train', 'val', 'test']:
    os.makedirs(f'{OUT}/{split}/images', exist_ok=True)
    os.makedirs(f'{OUT}/{split}/labels', exist_ok=True)

for tag, root, kind_of in SRC:
    for split in ['train', 'val', 'test']:
        labels = glob.glob(f'{root}/**/{split}/labels/*.txt', recursive=True)
        for lp in labels:
            ip = find_image(lp)
            if ip is None:
                continue
            stem = f'{tag}_' + os.path.splitext(os.path.basename(lp))[0]   # 이름 겹침 방지
            new_rows = []
            for line in open(lp):
                p = line.split()
                if len(p) < 5:
                    continue
                c, x, y, w, h = int(p[0]), *map(float, p[1:5])
                if kind_of[c] == 'smoke':
                    nc = 0
                else:
                    nc = fire_level(w * h)
                new_rows.append(f'{nc} {x} {y} {w} {h}')
                count.append((split, NAMES[nc]))
            with open(f'{OUT}/{split}/labels/{stem}.txt', 'w') as f:
                f.write('\n'.join(new_rows))
            dst = f'{OUT}/{split}/images/{stem}' + os.path.splitext(ip)[1]
            if not os.path.exists(dst):
                os.symlink(ip, dst)          # 사진은 복사하지 않고 연결만 (빠름)

with open(f'{OUT}/data.yaml', 'w') as f:
    f.write(f'path: {OUT}\ntrain: train/images\nval: val/images\ntest: test/images\n')
    f.write('names:\n' + ''.join(f'  {k}: {v}\n' for k, v in NAMES.items()))

for split in ['train', 'val', 'test']:
    print(split, '사진', len(os.listdir(f'{OUT}/{split}/images')), '장')
print('\n[박스 수: 나누기 × 클래스]')
print(pd.crosstab(pd.Series([s for s, _ in count], name='split'),
                  pd.Series([k for _, k in count], name='class'), margins=True, margins_name='합계'))


# ======================= 3) 용접 데이터 압축 풀기 =======================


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


# ======================= 4) 합치기 (fire5) =======================
import os, glob, random, gc
import numpy as np, pandas as pd
from pathlib import Path

assert os.path.exists('/content/fire4/test/images'), 'fire4 없음 → colab_yolo_2_train.py 셀 1, 셀 2 먼저'
assert glob.glob('/content/weld/img/**/RGB/*.png', recursive=True), 'weld 없음 → colab_yolo_6_welding_fp.py 셀 A 먼저'

F4, F5 = '/content/fire4', '/content/fire5'
weld = glob.glob('/content/weld/img/**/RGB/*.png', recursive=True)
vid_of = {p: Path(p).parent.parent.name for p in weld}          # .../W004/RGB/xxx.png → W004
vids = sorted(set(vid_of.values()))
random.Random(0).shuffle(vids)
W_SPLIT = {'test': vids[:3], 'val': vids[3:5], 'train': vids[5:]}
print('용접 영상 나누기:', W_SPLIT)

for split in ['train', 'val', 'test']:
    os.makedirs(f'{F5}/{split}/images', exist_ok=True)
    os.makedirs(f'{F5}/{split}/labels', exist_ok=True)
    # 1) 기존 화재 데이터 그대로
    for ip in glob.glob(f'{F4}/{split}/images/*'):
        name = os.path.basename(ip); stem = os.path.splitext(name)[0]
        dst = f'{F5}/{split}/images/{name}'
        if not os.path.exists(dst):
            os.symlink(os.path.realpath(ip), dst)
        src_lab = f'{F4}/{split}/labels/{stem}.txt'
        with open(f'{F5}/{split}/labels/{stem}.txt', 'w') as f:
            f.write(open(src_lab).read() if os.path.exists(src_lab) else '')
    # 2) 용접 사진 = 박스 없음 (불 아님)
    for p in weld:
        if vid_of[p] not in W_SPLIT[split]:
            continue
        stem = 'wd_' + vid_of[p] + '_' + Path(p).stem
        dst = f'{F5}/{split}/images/{stem}.png'
        if not os.path.exists(dst):
            os.symlink(p, dst)
        open(f'{F5}/{split}/labels/{stem}.txt', 'w').close()

NAMES = {0: 'smoke', 1: 'fire', 2: 'big_fire', 3: 'bigger_fire'}
with open(f'{F5}/data.yaml', 'w') as f:
    f.write(f'path: {F5}\ntrain: train/images\nval: val/images\ntest: test/images\n')
    f.write('names:\n' + ''.join(f'  {k}: {v}\n' for k, v in NAMES.items()))

for split in ['train', 'val', 'test']:
    names = os.listdir(f'{F5}/{split}/images')
    print(split, '전체', len(names), '장 / 그중 용접', sum(n.startswith('wd_') for n in names), '장')


# ======================= 5) 재학습 (이어서) =======================
# 끊기면 이 셀만 다시 실행 → 이어서 학습
from ultralytics import YOLO

PROJECT = '/content/drive/MyDrive/yolo_runs'
OLD = f'{PROJECT}/fire4_yolo26n_e20/weights/best.pt'
RUN = 'fire5_weld_ft10'
last = f'{PROJECT}/{RUN}/weights/last.pt'

if os.path.exists(last):
    print('이어서 학습:', last)
    YOLO(last).train(resume=True)
else:
    YOLO(OLD).train(data=f'{F5}/data.yaml', epochs=10, imgsz=640, batch=16,
                    patience=5, workers=2, seed=0,
                    project=PROJECT, name=RUN, exist_ok=True)


