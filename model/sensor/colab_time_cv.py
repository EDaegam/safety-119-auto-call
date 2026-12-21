# 시간 순서 교차검증 — Colab 새 셀에 붙여 넣고 실행
# 앞 셀(모델 비교)을 먼저 실행해서 df, FEATS 가 있어야 해요.
# 화재가 있는 날짜를 기준으로 3번 나눠요. 매번 "과거로 학습 → 다음 기간으로 검증".

import numpy as np, pandas as pd, time
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier
from sklearn.metrics import confusion_matrix

folds = [  # (검증 시작, 검증 끝)  — 학습은 항상 '검증 시작' 전 전부
    ('2025-05-21', '2025-05-26'),   # 1회차: 학습 화재 = 4/9·4/10
    ('2025-05-26', '2025-07-01'),   # 2회차: 학습 화재 = 4/9 ~ 5/23
    ('2025-07-01', '2025-09-01'),   # 3회차: 학습 화재 = 4/9 ~ 5/27
]

def make_models(w):
    return {
        'XGBoost':  XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, scale_pos_weight=w, eval_metric='logloss', random_state=0),
        'LightGBM': LGBMClassifier(n_estimators=300, num_leaves=15, learning_rate=0.05, scale_pos_weight=w, min_child_samples=2, verbose=-1, random_state=0),
    }

rows = []
for k, (s, e) in enumerate(folds, 1):
    s, e = pd.Timestamp(s), pd.Timestamp(e)
    tr = df[df['time'] < s]
    va = df[(df['time'] >= s) & (df['time'] < e)]
    w = (tr['y'] == 0).sum() / max(tr['y'].sum(), 1)
    print(f'{k}회차  학습 ~{(s - pd.Timedelta(days=1)).date()}: {len(tr):,}줄 (화재 {tr["y"].sum()})'
          f'  |  검증 {s.date()}~{(e - pd.Timedelta(days=1)).date()}: {len(va):,}줄 (화재 {va["y"].sum()})')
    for name, m in make_models(w).items():
        m.fit(tr[FEATS], tr['y'])
        pred = (m.predict_proba(va[FEATS])[:, 1] >= 0.5).astype(int)
        tn, fp, fn, tp = confusion_matrix(va['y'], pred, labels=[0, 1]).ravel()
        rows.append({'회차': k, '모델': name, '검증 화재': int(tp + fn),
                     '미탐(놓침)': int(fn), '오탐(오경보)': int(fp),
                     '재현율': round(tp / max(tp + fn, 1), 4)})

res = pd.DataFrame(rows)
print('\n[회차별 결과]')
print(res.pivot(index='회차', columns='모델', values=['미탐(놓침)', '오탐(오경보)', '재현율']))

print('\n[합계 / 평균]')
summ = res.groupby('모델').agg(검증화재합=('검증 화재', 'sum'), 미탐합=('미탐(놓침)', 'sum'),
                              오탐합=('오탐(오경보)', 'sum'), 평균재현율=('재현율', 'mean'))
print(summ.round(4))
