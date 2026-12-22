# YOLO 2단계: 전처리 + 학습 + 테스트 (YOLO26n, 4단계)
#
# 클래스: 0=연기(smoke), 1=불꽃(fire), 2=큰 불꽃(big_fire), 3=더 큰 불꽃(bigger_fire)
# 불꽃 단계 기준: 불꽃 박스가 화면에서 차지하는 넓이
#   5% 미만 → 불꽃 / 5% 이상 20% 미만 → 큰 불꽃 / 20% 이상 → 더 큰 불꽃
#
# 순서
#   [셀 1] 준비: 드라이브 연결, D-Fire 압축 풀기, Home fire 받기
#   [셀 2] 전처리: 두 데이터 합치기 + 번호 맞추기 + 불꽃 3단계로 나누기
#   [셀 3] 학습: train 으로 학습, val 로 검증 (test 는 안 씀)
#   [셀 4] 테스트: 학습이 끝난 뒤 test 로 딱 1번
#
# 학습 결과는 구글 드라이브 'yolo_runs' 폴더에 저장됨 → Colab 이 끊겨도 남음
# Colab 메뉴: 런타임 → 런타임 유형 변경 → T4 GPU 선택 후 실행

# ======================= [셀 1] 준비 =======================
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


# ======================= [셀 2] 전처리 =======================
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


# ======================= [셀 3] 학습 =======================
# train 으로 학습하고, 매 회차(epoch)마다 val 로 검증해서 가장 좋은 모델(best.pt)을 남김
# 최대 20회, 5회 연속 나아지지 않으면 일찍 멈춤 (patience=5)
# 중간에 끊기면 이 셀을 다시 실행 → 이어서 학습
from ultralytics import YOLO

PROJECT = '/content/drive/MyDrive/yolo_runs'
RUN     = 'fire4_yolo26n_e20'
last = f'{PROJECT}/{RUN}/weights/last.pt'

if os.path.exists(last):
    print('이어서 학습:', last)
    YOLO(last).train(resume=True)
else:
    model = YOLO('yolo26n.pt')
    model.train(data=f'{OUT}/data.yaml', epochs=20, imgsz=640, batch=16,
                patience=5, workers=2, seed=0,
                project=PROJECT, name=RUN, exist_ok=True)


# ======================= [셀 4] 테스트 (1번만) =======================
# 학습이 완전히 끝난 뒤에만 실행. test 데이터는 여기서 처음 씀
best = YOLO(f'{PROJECT}/{RUN}/weights/best.pt')
m = best.val(data=f'{OUT}/data.yaml', split='test', imgsz=640, batch=16,
             project=PROJECT, name=RUN + '_test', exist_ok=True)
print('\n[테스트 전체] mAP50 =', round(m.box.map50, 3), '/ mAP50-95 =', round(m.box.map, 3))
print('클래스별 표는 위 출력, 혼동 행렬은 드라이브', f'{PROJECT}/{RUN}_test', '폴더')
