# 학습 → 검증 → 모델 선택 → 테스트(1번) 전체 과정 — Colab 새 셀에 붙여 넣고 실행
# 앞 셀(모델 비교)을 먼저 실행해서 df, FEATS 가 있어야 해요.
#
# [순서]
# 0) 테스트 기간(7/1~8/31)을 맨 먼저 떼어 둔다. 모델 고를 때 절대 안 쓴다.
# 1) 나머지(2/1~6/30)로 학습·검증을 2번 반복 (모델 3개 × 2번)
# 2) 검증 결과로 모델 1개를 고른다 (기준: 미탐 합계 적은 순 → 오탐 합계 적은 순)
# 3) 고른 모델을 2/1~6/30 전체로 다시 학습 (최종 모델)
# 4) 테스트 기간으로 딱 1번 시험
# 5) 실제로 쓸 모델은 전체 기간(2/1~8/31)으로 다시 학습해서 파일로 저장

import numpy as np, pandas as pd
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier
from sklearn.metrics import confusion_matrix

TEST_START = pd.Timestamp('2025-07-01')
dev  = df[df['time'] <  TEST_START]     # 학습·검증용 (2/1~6/30)
test = df[df['time'] >= TEST_START]     # 테스트용 (7/1~8/31) — 4)단계 전까지 안 씀

def make_models(w):
    return {
        'XGBoost':          XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, scale_pos_weight=w, eval_metric='logloss', random_state=0),
        'LightGBM(아까)':   LGBMClassifier(n_estimators=300, num_leaves=15, learning_rate=0.05, scale_pos_weight=w, min_child_samples=2,  verbose=-1, random_state=0),
        'LightGBM(기본값)': LGBMClassifier(n_estimators=300, num_leaves=15, learning_rate=0.05, scale_pos_weight=w, min_child_samples=20, verbose=-1, random_state=0),
    }

def score(m, d):
    pred = (m.predict_proba(d[FEATS])[:, 1] >= 0.5).astype(int)
    tn, fp, fn, tp = confusion_matrix(d['y'], pred, labels=[0, 1]).ravel()
    return int(fn), int(fp), round(tp / max(tp + fn, 1), 4)

def weight(d):
    return (d['y'] == 0).sum() / max(d['y'].sum(), 1)

print('=' * 70)
print(f'[0] 데이터 나누기')
print(f'  학습·검증용 2/1~6/30 : {len(dev):,}줄 (화재 {dev["y"].sum()})')
print(f'  테스트용   7/1~8/31 : {len(test):,}줄 (화재 {test["y"].sum()})  ← 마지막에 1번만 사용')

# 1) 학습·검증 2번 (테스트 기간은 안 씀)
val_folds = [('2025-05-21', '2025-05-26'), ('2025-05-26', '2025-07-01')]
rows = []
print('\n[1] 학습·검증 (2번 반복)')
for k, (s, e) in enumerate(val_folds, 1):
    s, e = pd.Timestamp(s), pd.Timestamp(e)
    tr = dev[dev['time'] < s]
    va = dev[(dev['time'] >= s) & (dev['time'] < e)]
    print(f'  {k}번째  학습 2/1~{(s - pd.Timedelta(days=1)):%m/%d} {len(tr):,}줄 (화재 {tr["y"].sum()})'
          f'  →  검증 {s:%m/%d}~{(e - pd.Timedelta(days=1)):%m/%d} {len(va):,}줄 (화재 {va["y"].sum()})')
    for name, m in make_models(weight(tr)).items():
        m.fit(tr[FEATS], tr['y'])
        fn, fp, rec = score(m, va)
        rows.append({'검증': k, '모델': name, '미탐': fn, '오탐': fp, '재현율': rec})

val = pd.DataFrame(rows)
summ = val.groupby('모델').agg(미탐합=('미탐', 'sum'), 오탐합=('오탐', 'sum'), 평균재현율=('재현율', 'mean'))
summ = summ.sort_values(['미탐합', '오탐합'])
print('\n  검증 결과 (2번 합계)')
print(summ.round(4).to_string())

# 2) 모델 선택
best = summ.index[0]
print(f'\n[2] 선택된 모델: {best}  (기준: 미탐 합계 적은 순 → 오탐 합계 적은 순)')

# 3) 최종 모델: 2/1~6/30 전체로 다시 학습
final = make_models(weight(dev))[best]
final.fit(dev[FEATS], dev['y'])
print(f'\n[3] 최종 모델 학습: {best}, 2/1~6/30 {len(dev):,}줄 (화재 {dev["y"].sum()})')

# 4) 테스트 1번
fn, fp, rec = score(final, test)
print(f'\n[4] 테스트 (1번만): 7/1~8/31 {len(test):,}줄, 화재 {test["y"].sum()}줄')
print(f'  미탐 {fn}  |  오탐 {fp}  |  재현율 {rec}')

# 5) 실제 사용할 모델: 전체 기간으로 다시 학습 후 저장
deploy = make_models(weight(df))[best]
deploy.fit(df[FEATS], df['y'])
fname = 'sensor_model_xgb.json' if best == 'XGBoost' else 'sensor_model_lgbm.txt'
if best == 'XGBoost':
    deploy.save_model(fname)
else:
    deploy.booster_.save_model(fname)
print(f'\n[5] 실제 사용 모델: {best}, 전체 {len(df):,}줄로 학습 → {fname} 저장')

print('\n' + '=' * 70)
print('[요약]')
print(f'  학습·검증: 모델 3개 × 2번 = 6번 학습, 6번 검증')
print(f'  선택: {best}')
print(f'  최종 학습 1번 → 테스트 1번: 미탐 {fn}, 오탐 {fp}, 재현율 {rec}')
