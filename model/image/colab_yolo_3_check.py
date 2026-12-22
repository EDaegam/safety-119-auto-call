# YOLO 3단계: 테스트 결과를 현장 기준으로 다시 보기 (학습 아님, 모델 그대로)
# 같은 Colab 세션에서 실행 (끊겼다면 colab_yolo_2_train.py 의 셀 1, 셀 2 먼저)
#
# [A] 사진 단위: 불·연기 있는 사진에서 뭐라도 찾았나(미탐) / 정상 사진에서 잘못 울렸나(오탐)
# [B] 실내(Home fire) vs 야외(D-Fire) 나눠 보기
# [C] 작은 불꽃을 왜 놓치나: 불꽃 박스 크기별로 찾은 비율 (단계는 안 따지고 불꽃 3단계를 하나로 봄)
# [D] 판정 기준(conf)을 바꾸면 미탐·오탐이 어떻게 바뀌나

import os, glob, gc
import numpy as np, pandas as pd
from google.colab import drive
drive.mount('/content/drive')
from ultralytics import YOLO

OUT  = '/content/fire4'
assert os.path.exists(f'{OUT}/test/images'), '데이터 없음 → colab_yolo_2_train.py 의 셀 1, 셀 2 먼저 실행'
BEST = '/content/drive/MyDrive/yolo_runs/fire4_yolo26n_e20/weights/best.pt'
model = YOLO(BEST)

# ---------- 정답 읽기 ----------
def read_label(p):
    rows = []
    if os.path.exists(p):
        for l in open(p):
            s = l.split()
            if len(s) >= 5:
                rows.append([int(s[0])] + list(map(float, s[1:5])))
    return np.array(rows).reshape(-1, 5)

def iou(a, b):   # a, b: [x, y, w, h] (0~1 비율)
    ax1, ay1, ax2, ay2 = a[0]-a[2]/2, a[1]-a[3]/2, a[0]+a[2]/2, a[1]+a[3]/2
    bx1, by1, bx2, by2 = b[0]-b[2]/2, b[1]-b[3]/2, b[0]+b[2]/2, b[1]+b[3]/2
    iw = max(0, min(ax2, bx2) - max(ax1, bx1)); ih = max(0, min(ay2, by2) - max(ay1, by1))
    inter = iw * ih
    return inter / (a[2]*a[3] + b[2]*b[3] - inter + 1e-9)

# ---------- 예측 (한 번만, 낮은 기준 0.05로 다 받아 두고 나중에 거름) ----------
# 메모리가 넘치지 않게 32장씩 나눠서 예측하고, 필요한 숫자만 남김
imgs = sorted(glob.glob(f'{OUT}/test/images/*'))
recs = []
for i in range(0, len(imgs), 32):
    for r in model.predict(imgs[i:i+32], conf=0.05, imgsz=640, verbose=False):
        p = r.path
        lab = p.replace('/images/', '/labels/').rsplit('.', 1)[0] + '.txt'
        b = r.boxes
        pred = np.c_[b.cls.cpu().numpy(), b.conf.cpu().numpy(), b.xywhn.cpu().numpy()]
        recs.append(dict(name=os.path.basename(p),
                         place='실내 위주(Home fire)' if os.path.basename(p).startswith('hf_') else '야외(D-Fire)',
                         gt=read_label(lab), pred=pred))
    gc.collect()
    if i % 1024 == 0:
        print(f'{i}/{len(imgs)}')
print('예측한 사진:', len(recs), '장')

def summary(th):
    rows = []
    for d in recs:
        gt, pr = d['gt'], d['pred'][d['pred'][:, 1] >= th] if len(d['pred']) else d['pred']
        has_fire_gt = (gt[:, 0] >= 1).any() if len(gt) else False
        has_any_gt  = len(gt) > 0
        has_fire_pr = (pr[:, 0] >= 1).any() if len(pr) else False
        has_any_pr  = len(pr) > 0
        rows.append(dict(place=d['place'], 위험사진=has_any_gt, 불꽃사진=has_fire_gt,
                         뭐라도찾음=has_any_pr, 불꽃찾음=has_fire_pr))
    return pd.DataFrame(rows)

def report(df):
    out = []
    for place, g in list(df.groupby('place')) + [('전체', df)]:
        risk, fire, normal = g[g.위험사진], g[g.불꽃사진], g[~g.위험사진]
        out.append({'구분': place,
                    '위험 사진': len(risk),
                    '미탐(아무것도 못 찾음)': int((~risk.뭐라도찾음).sum()),
                    '위험 사진 찾은 비율': round(risk.뭐라도찾음.mean(), 3),
                    '불꽃 사진': len(fire),
                    '불꽃 못 찾음': int((~fire.불꽃찾음).sum()),
                    '불꽃 사진 찾은 비율': round(fire.불꽃찾음.mean(), 3),
                    '정상 사진': len(normal),
                    '오탐(정상인데 울림)': int(normal.뭐라도찾음.sum())})
    return pd.DataFrame(out).set_index('구분')

# ---------- [A][B] 사진 단위, 실내/야외 (기준 0.25 = YOLO 기본값) ----------
print('\n===== [A][B] 사진 단위 결과 (conf 0.25) =====')
print(report(summary(0.25)).T)

# ---------- [C] 불꽃 박스 크기별 찾은 비율 ----------
TH = 0.25
BANDS = [0, 0.005, 0.01, 0.02, 0.05, 0.20, 1.01]
rows = []
for d in recs:
    gt = d['gt']; pr = d['pred']
    pr = pr[(pr[:, 1] >= TH) & (pr[:, 0] >= 1)] if len(pr) else pr      # 불꽃 단계 예측만
    for g in gt[gt[:, 0] >= 1] if len(gt) else []:
        hit = any(iou(g[1:], q[2:]) >= 0.5 for q in pr)
        rows.append(dict(place=d['place'], area=g[3] * g[4], hit=hit))
C = pd.DataFrame(rows)
C['크기(화면 대비)'] = pd.cut(C.area, BANDS, right=False,
                         labels=['0~0.5%', '0.5~1%', '1~2%', '2~5%', '5~20%', '20%~'])
print('\n===== [C] 불꽃 박스 크기별 찾은 비율 (단계 무시, IoU 0.5) =====')
print(C.pivot_table(index='크기(화면 대비)', columns='place', values='hit',
                    aggfunc=['count', 'mean'], observed=False).round(3))

# ---------- [D] 기준(conf) 바꿔 보기 ----------
print('\n===== [D] 기준별 미탐·오탐 (전체, 사진 단위) =====')
out = []
for th in [0.05, 0.10, 0.15, 0.20, 0.25, 0.35, 0.50]:
    s = summary(th); risk, normal = s[s.위험사진], s[~s.위험사진]
    out.append({'conf': th,
                '미탐 사진': int((~risk.뭐라도찾음).sum()), '찾은 비율': round(risk.뭐라도찾음.mean(), 3),
                '오탐 사진': int(normal.뭐라도찾음.sum()), '오탐 비율': round(normal.뭐라도찾음.mean(), 3)})
print(pd.DataFrame(out).to_string(index=False))
