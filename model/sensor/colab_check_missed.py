# 놓친 화재 확인 — Colab 새 셀에 붙여 넣고 실행
# 바로 앞 셀(학습·검증·테스트 전체 과정)을 먼저 실행해서
# df, dev, test, final, make_models, weight, FEATS 가 있어야 해요.

import numpy as np, pandas as pd
from sklearn.metrics import confusion_matrix

t = test.copy()
t['prob'] = final.predict_proba(t[FEATS])[:, 1]
t['pred'] = (t['prob'] >= 0.5).astype(int)

# ─────────────────────────────────────────────
# [A] 놓친 줄 보기
# ─────────────────────────────────────────────
miss = t[(t['y'] == 1) & (t['pred'] == 0)]
cols = ['place', 'id', 'time', 'is_smoke', 'val', 'prev', 'diff', 'gap_min', 'max3', 'stage', 'prob']
print(f'[A] 테스트에서 놓친 줄: {len(miss)}줄')
print(miss[cols].to_string())

# ─────────────────────────────────────────────
# [B] 놓친 줄이 들어 있는 감지기의 화재 앞뒤 기록
#     값은 평소인데 정답만 화재인지, 값이 올랐는데 못 잡은 건지 보기
# ─────────────────────────────────────────────
print('\n[B] 놓친 감지기의 화재 앞뒤 기록 (y=정답, pred=모델 판정)')
for did in miss['id'].unique():
    d = t[t['id'] == did]
    fire_idx = d.index[d['y'] == 1]
    lo = d.index.get_loc(fire_idx[0]); hi = d.index.get_loc(fire_idx[-1])
    print(f'\n--- {did}')
    print(d.iloc[max(0, lo - 3): hi + 4][['time', 'val', 'diff', 'gap_min', 'stage', 'y', 'pred', 'prob']].to_string())

# ─────────────────────────────────────────────
# [C] 사건 단위: 같은 장소·같은 날짜의 화재를 1개 사건으로 보고,
#     그 사건에서 한 줄이라도 잡았으면 "사건 감지"
# ─────────────────────────────────────────────
print('\n[C] 사건 단위 결과')
f = t[t['y'] == 1].copy()
f['사건'] = f['place'] + ' ' + f['time'].dt.strftime('%m/%d')
ev = f.groupby('사건').agg(화재줄=('y', 'size'), 잡은줄=('pred', 'sum'),
                           첫화재=('time', 'min'))
first_hit = f[f['pred'] == 1].groupby('사건')['time'].min()
ev['첫감지'] = first_hit
ev['감지'] = np.where(ev['잡은줄'] > 0, 'O', 'X')
ev['늦은시간'] = ev['첫감지'] - ev['첫화재']
print(ev.to_string())
print(f'\n  사건 {len(ev)}개 중 {int((ev["잡은줄"] > 0).sum())}개 감지')

# ─────────────────────────────────────────────
# [D] 판정 기준별 결과 — 검증 데이터로만 (테스트로 기준을 고르면 안 됨)
# ─────────────────────────────────────────────
print('\n[D] 판정 기준별 검증 결과 (XGBoost, 검증 2번 합계)')
val_folds = [('2025-05-21', '2025-05-26'), ('2025-05-26', '2025-07-01')]
probs = []
for s, e in val_folds:
    s, e = pd.Timestamp(s), pd.Timestamp(e)
    tr = dev[dev['time'] < s]
    va = dev[(dev['time'] >= s) & (dev['time'] < e)]
    m = make_models(weight(tr))['XGBoost']
    m.fit(tr[FEATS], tr['y'])
    probs.append((va['y'].values, m.predict_proba(va[FEATS])[:, 1]))

rows = []
for th in [0.5, 0.4, 0.3, 0.2, 0.1, 0.05]:
    fn = fp = 0
    for y, p in probs:
        tn_, fp_, fn_, tp_ = confusion_matrix(y, (p >= th).astype(int), labels=[0, 1]).ravel()
        fn += fn_; fp += fp_
    rows.append({'기준': th, '미탐': int(fn), '오탐': int(fp)})
print(pd.DataFrame(rows).to_string(index=False))
