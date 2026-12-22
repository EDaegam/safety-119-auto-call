# YOLO 4단계: 판정 기준(conf)을 val 로 고르고, test 로는 확인만 1번
# 모델은 그대로 (학습 아님). 실내(Home fire) 기준으로 봄.
#
# 기준 2개
#   - 사람 확인 기준: val 에서 실내 위험 사진을 MIN_FIND 이상 찾는 기준 중 가장 높은 값
#                     (높을수록 오탐이 적으니까, 목표를 지키는 선에서 가장 높게)
#   - 즉시 119 기준 : val 에서 정상 사진 오탐 비율이 MAX_FP 이하인 기준 중 가장 낮은 값
#                     (낮을수록 덜 놓치니까, 오탐 목표를 지키는 선에서 가장 낮게)
#   ※ 실내 정상 사진이 val 33장, test 15장뿐이라 오탐은 전체(실내+야외) 정상 사진으로 계산
#
# 같은 Colab 세션에서 실행 (끊겼다면 colab_yolo_2_train.py 의 셀 1, 셀 2 먼저)

MIN_FIND = 0.95     # 사람 확인: 실내 위험 사진 95% 이상 찾기
MAX_FP   = 0.01     # 즉시 119: 정상 사진 오탐 1% 이하

import os, glob, gc
import numpy as np, pandas as pd
from google.colab import drive
drive.mount('/content/drive')
from ultralytics import YOLO

OUT  = '/content/fire4'
BEST = '/content/drive/MyDrive/yolo_runs/fire4_yolo26n_e20/weights/best.pt'
assert os.path.exists(f'{OUT}/val/images'), '데이터 없음 → colab_yolo_2_train.py 의 셀 1, 셀 2 먼저 실행'
model = YOLO(BEST)

def n_labels(p):
    if not os.path.exists(p):
        return 0
    return sum(1 for l in open(p) if len(l.split()) >= 5)

def predict_split(split):
    imgs = sorted(glob.glob(f'{OUT}/{split}/images/*'))
    rows = []
    for i in range(0, len(imgs), 32):
        for r in model.predict(imgs[i:i+32], conf=0.05, imgsz=640, verbose=False):
            name = os.path.basename(r.path)
            lab = r.path.replace('/images/', '/labels/').rsplit('.', 1)[0] + '.txt'
            conf = r.boxes.conf.cpu().numpy()
            rows.append(dict(split=split, indoor=name.startswith('hf_'),
                             risk=n_labels(lab) > 0,
                             top=float(conf.max()) if len(conf) else 0.0))   # 가장 높은 확신도
        gc.collect()
    print(split, len(rows), '장 예측 끝')
    return pd.DataFrame(rows)

V = predict_split('val')
T = predict_split('test')

def table(D):
    out = []
    risk_in = D[D.indoor & D.risk]
    normal  = D[~D.risk]
    normal_in = D[D.indoor & ~D.risk]
    for th in np.round(np.arange(0.05, 0.951, 0.05), 2):
        out.append({'conf': th,
                    '실내 위험 사진': len(risk_in),
                    '실내 찾은 비율': round((risk_in.top >= th).mean(), 3),
                    '실내 미탐': int((risk_in.top < th).sum()),
                    '정상 사진(전체)': len(normal),
                    '오탐 비율(전체)': round((normal.top >= th).mean(), 3),
                    '오탐(전체)': int((normal.top >= th).sum()),
                    f'실내 정상 오탐 (/{len(normal_in)})': int((normal_in.top >= th).sum())})
    return pd.DataFrame(out)

# ---------- 1) val 로 기준 고르기 ----------
tv = table(V)
print('\n===== val 결과 (여기서 기준을 고름) =====')
print(tv.to_string(index=False))

ok_find = tv[tv['실내 찾은 비율'] >= MIN_FIND]
ok_fp   = tv[tv['오탐 비율(전체)'] <= MAX_FP]
TH_CHECK = float(ok_find.conf.max()) if len(ok_find) else 0.05
TH_119   = float(ok_fp.conf.min())   if len(ok_fp)   else 0.95
print(f'\n→ 사람 확인 기준 = {TH_CHECK}  (val 실내 찾은 비율 {MIN_FIND:.0%} 이상 중 가장 높은 값)')
print(f'→ 즉시 119 기준 = {TH_119}  (val 오탐 비율 {MAX_FP:.0%} 이하 중 가장 낮은 값)')

# ---------- 2) test 로 확인 (1번만, 기준은 바꾸지 않음) ----------
tt = table(T).set_index('conf')
print('\n===== test 확인 (val 에서 고른 기준 그대로) =====')
for name, th in [('사람 확인', TH_CHECK), ('즉시 119', TH_119)]:
    r = tt.loc[round(th, 2)]
    print(f'{name} (conf {th}): 실내 찾은 비율 {r["실내 찾은 비율"]} (미탐 {r["실내 미탐"]}/{r["실내 위험 사진"]}), '
          f'오탐 비율 {r["오탐 비율(전체)"]} ({r["오탐(전체)"]}/{r["정상 사진(전체)"]})')
# ※ 119 판정은 실제로는 '카메라 기준 + 센서 이상'을 같이 봄. 여기 숫자는 카메라만 본 것.
