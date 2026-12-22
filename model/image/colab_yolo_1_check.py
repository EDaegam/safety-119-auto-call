# YOLO 1단계: 데이터 확인 (학습 아님)
# 클래스 4단계: 0=연기, 1=불꽃, 2=큰 불꽃, 3=더 큰 불꽃
# 목적: ① 폴더 구조 ② 연기·불꽃 개수, 둘 다 있는 사진 수 ③ 불꽃 박스 크기 분포
#       ④ 크기 구간별 사진 보기 → 팀이 사진을 보고 기준 2개(불꽃/큰 불꽃, 큰 불꽃/더 큰 불꽃)를 정함
#
# 준비
#   - D-Fire 폴더를 압축(D-Fire.zip)해서 구글 드라이브 '내 드라이브' 맨 위에 올려 두기
#   - Home fire 는 캐글에서 자동으로 받음

from google.colab import drive
drive.mount('/content/drive')

ZIP = '/content/drive/MyDrive/D-Fire.zip'        # ← 압축 파일 이름이 다르면 바꾸기
DFIRE = '/content/D-Fire'
import os, subprocess
if not os.path.exists(DFIRE):
    print('압축 푸는 중... (몇 분 걸려요)')
    subprocess.run(['unzip', '-q', ZIP, '-d', DFIRE], check=True)

import kagglehub
HOME = kagglehub.dataset_download('pengbo00/home-fire-dataset')
print('Home fire 위치:', HOME)

import os, glob, random
import numpy as np
import pandas as pd

# ---------- ① 폴더 구조 ----------
def show_tree(root, depth=3):
    base = root.rstrip('/').count('/')
    for r, dirs, files in os.walk(root):
        d = r.count('/') - base
        if d > depth:
            continue
        print('  ' * d + os.path.basename(r) + f'/  (파일 {len(files)}개)')

for name, root in [('D-Fire', DFIRE), ('Home fire', HOME)]:
    print(f'\n===== {name} 폴더 구조 =====')
    show_tree(root)

# Home fire 번호 확인용: yaml 파일 내용 출력
for y in glob.glob(f'{HOME}/**/*.yaml', recursive=True):
    print(f'\n----- {y} -----')
    print(open(y).read())

# ---------- 라벨 읽기 ----------
# YOLO 라벨: 번호 x y w h (0~1 비율)
# 번호: D-Fire 0=연기 1=불꽃 / Home fire 0=불꽃 1=연기 (위 yaml 로 다시 확인)
FIRE_ID = {'D-Fire': 1, 'Home fire': 0}

def split_of(path):
    p = path.lower()
    for s in ['train', 'val', 'test']:
        if f'/{s}' in p:
            return s
    return '?'

def image_of(label_path):
    base = os.path.splitext(label_path.replace('/labels/', '/images/'))[0]
    for ext in ['.jpg', '.jpeg', '.png', '.JPG', '.PNG']:
        if os.path.exists(base + ext):
            return base + ext
    return None

boxes, images = [], []      # 박스 1개당 1줄 / 사진 1장당 1줄
for name, root in [('D-Fire', DFIRE), ('Home fire', HOME)]:
    for f in glob.glob(f'{root}/**/labels/**/*.txt', recursive=True):
        rows = [l.split() for l in open(f) if l.strip()]
        n_fire = n_smoke = 0
        for r in rows:
            c, x, y, w, h = int(r[0]), *map(float, r[1:5])
            kind = '불꽃' if c == FIRE_ID[name] else '연기'
            n_fire += kind == '불꽃'
            n_smoke += kind == '연기'
            boxes.append(dict(data=name, split=split_of(f), label=f, kind=kind,
                              x=x, y=y, w=w, h=h, area=w * h))
        images.append(dict(data=name, split=split_of(f), fire=n_fire, smoke=n_smoke))

B, I = pd.DataFrame(boxes), pd.DataFrame(images)

# ---------- ② 개수 ----------
I['종류'] = np.select(
    [(I.fire > 0) & (I.smoke > 0), I.fire > 0, I.smoke > 0],
    ['불꽃+연기', '불꽃만', '연기만'], default='정상(박스 없음)')
print('\n===== 사진 수 (데이터·나누기별) =====')
print(pd.crosstab([I.data, I.split], I['종류'], margins=True, margins_name='합계'))
print('\n===== 박스 수 =====')
print(pd.crosstab([B.data, B.split], B.kind, margins=True, margins_name='합계'))

# ---------- ③ 불꽃 박스 크기 분포 ----------
F = B[B.kind == '불꽃'].copy()
print(f'\n===== 불꽃 박스 넓이 (화면 대비 %), 박스 {len(F)}개 =====')
for q in [25, 50, 75, 90, 95, 99]:
    print(f'  아래에서 {q:2d}% 지점: {np.percentile(F.area, q) * 100:5.1f}%')

BANDS = [0, 0.02, 0.05, 0.10, 0.20, 0.30, 0.50, 1.01]
F['구간'] = pd.cut(F.area, BANDS, right=False,
                   labels=[f'{int(a*100)}~{int(b*100)}%' for a, b in zip(BANDS[:-1], BANDS[1:])])
print('\n===== 크기 구간별 불꽃 박스 수 =====')
print(pd.crosstab(F['구간'], F.data, margins=True, margins_name='합계'))

# ---------- ④ 구간별 사진 보기 (박스 표시) ----------
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw

def show_band(band, n=6, seed=0):
    sub = F[F['구간'] == band]
    if len(sub) == 0:
        print(band, '사진 없음'); return
    sub = sub.sample(min(n, len(sub)), random_state=seed)
    fig, axes = plt.subplots(1, len(sub), figsize=(4 * len(sub), 4))
    axes = np.atleast_1d(axes)
    for ax, (_, r) in zip(axes, sub.iterrows()):
        p = image_of(r.label)
        if p is None:
            ax.set_title('image not found'); ax.axis('off'); continue
        im = Image.open(p).convert('RGB'); W, H = im.size
        d = ImageDraw.Draw(im)
        d.rectangle([(r.x - r.w / 2) * W, (r.y - r.h / 2) * H,
                     (r.x + r.w / 2) * W, (r.y + r.h / 2) * H], outline='red', width=4)
        ax.imshow(im); ax.set_title(f'{r.area * 100:.1f}%'); ax.axis('off')
    fig.suptitle(f'fire box size {band}', fontsize=14)
    plt.show()

for band in F['구간'].cat.categories:
    show_band(band)

# 팀 회의 때: 각 구간 사진을 보고
#   "여기부터 큰 불꽃" → 기준 1,  "여기부터 더 큰 불꽃" → 기준 2  를 고르기
#   단, 큰 불꽃·더 큰 불꽃 박스가 너무 적으면 학습이 안 되니 위 개수도 같이 보기
#   다른 사진을 더 보고 싶으면: show_band('10~20%', n=6, seed=1)
