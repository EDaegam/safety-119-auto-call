# 단순 규칙("몇 도 넘으면 경보")과 센서 모델(XGBoost) 비교
#
# 순서
#   [셀 1] 대전 화재 센서 CSV 3개 올리기 + 전처리 (colab_sensor_model_save.py 셀 1과 같음)
#   [셀 2] 2/1~6/30 으로 규칙의 기준값을 정하고 모델을 학습 → 7/1~8/31 로 똑같이 테스트
#
# 공정하게 비교하기
#   - 규칙의 기준값도 모델처럼 2~6월만 보고 정한다. 7~8월을 보고 고치지 않는다.
#   - 규칙 3개의 결과를 모두 적는다. 규칙이 더 좋게 나와도 그대로 적는다.
#
# GPU 필요 없음 (CPU 런타임으로 충분)

# ======================= [셀 1] 데이터 올리기 + 전처리 =======================
!pip -q install xgboost
import io
import numpy as np, pandas as pd
from google.colab import files
from xgboost import XGBClassifier

# 화재 센서 파일 3개 선택 (DCC, 역전지하상가, 유성온천역 / Ctrl 누르고 3개 클릭)
up = files.upload()

def load(raw):
    for enc in ['utf-8-sig', 'cp949']:
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc)
        except Exception:
            pass
    return pd.read_excel(io.BytesIO(raw))

parts = []
for name, raw in up.items():
    d = load(raw)
    if d.shape[1] != 9:
        print('건너뜀 (컬럼 수 다름):', name, d.shape)
        continue
    d.columns = ['time', 'id', 'type', 'val', 'type2', 'val2', 'alarm', 'fault', 'stage']
    d['place'] = name.split('_')[0]
    parts.append(d)
df = pd.concat(parts, ignore_index=True)

# 정리
df = df[(df['id'].astype(str) != '0') & (df['type'].isin([1, 3]))].copy()   # ID 0 제거, 온도(1)·연기(3)만
df['time'] = pd.to_datetime(df['time'])
df['val']  = df['val'] * 0.1                                                 # 값 × 0.1
df['id']   = df['place'] + '_' + df['id'].astype(str)                        # 장소가 달라도 ID 겹치지 않게
df = df.sort_values(['id', 'time']).reset_index(drop=True)
df['y'] = (df['stage'] > 0).astype(int)                                      # 정답: 화재단계 > 0

# 입력 6개 (같은 감지기의 과거 값만 사용)
g = df.groupby('id')
df['prev']     = g['val'].shift(1)
df['diff']     = df['val'] - df['prev']
df['gap_min']  = g['time'].diff().dt.total_seconds() / 60
df['max3']     = g['val'].transform(lambda s: s.rolling(3, min_periods=1).max())
df['is_smoke'] = (df['type'] == 3).astype(int)
FEATS = ['val', 'is_smoke', 'prev', 'diff', 'gap_min', 'max3']

print('합계', len(df), '건 / 경보', int(df['y'].sum()), '건')   # 95,302 / 162 가 나와야 함


# ======================= [셀 2] 단순 규칙과 모델 비교 =======================
TEST_START = pd.Timestamp('2025-07-01')
dev  = df[df['time'] <  TEST_START]          # 기준값 정하기·학습용
test = df[df['time'] >= TEST_START].copy()   # 마지막 비교용

def pick(d, how):
    """2~6월 기록으로 기준값 하나를 정한다. 값이 기준 이상이면 경보."""
    pos = np.sort(d.loc[d['y'] == 1, 'val'].values)
    neg = np.sort(d.loc[d['y'] == 0, 'val'].values)
    if len(pos) == 0:
        raise ValueError('2~6월에 경보 기록이 없어 기준값을 정할 수 없음')
    u = np.unique(d['val'].values)
    cand = np.r_[u[0], (u[:-1] + u[1:]) / 2, u[-1] + 0.1]      # 이웃한 두 값의 가운데를 후보로
    fn = np.searchsorted(pos, cand, side='left')               # 기준보다 낮은 경보 = 미탐
    fp = len(neg) - np.searchsorted(neg, cand, side='left')    # 기준 이상인 정상 = 오탐
    order = np.lexsort((fp, fn)) if how == '미탐 우선' else np.lexsort((fn, fn + fp))
    return float(cand[order[0]])

heat, smoke = dev[dev['is_smoke'] == 0], dev[dev['is_smoke'] == 1]
rules = {
    '규칙 1 (어림값)':        (70.0, 50.0),                                             # 참고용. 전체 기간의 경보 값 범위를 아는 상태에서 잡은 값
    '규칙 2 (미탐 우선)':     (pick(heat, '미탐 우선'), pick(smoke, '미탐 우선')),      # 모델을 고른 순서와 같음
    '규칙 3 (틀린 수 최소)':  (pick(heat, '틀린 수 최소'), pick(smoke, '틀린 수 최소')),
}

w = (dev['y'] == 0).sum() / max(dev['y'].sum(), 1)
model = XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05,
                      scale_pos_weight=w, eval_metric='logloss', random_state=0)
model.fit(dev[FEATS], dev['y'])

preds = {name: np.where(test['is_smoke'] == 1, test['val'] >= s, test['val'] >= t).astype(int)
         for name, (t, s) in rules.items()}
MODEL = '센서 모델 (XGBoost)'
preds[MODEL] = (model.predict_proba(test[FEATS])[:, 1] >= 0.5).astype(int)

# 경보 상황: 같은 장소·같은 날짜의 경보를 1번으로 본다 (colab_check_missed.py 와 같음)
y = test['y'].values
event = (test['place'] + ' ' + test['time'].dt.strftime('%m/%d')).where(test['y'] == 1)
first = test.groupby(event)['time'].min()

rows = []
for name, p in preds.items():
    tp, fn, fp = int(((y == 1) & (p == 1)).sum()), int(((y == 1) & (p == 0)).sum()), int(((y == 0) & (p == 1)).sum())
    hit = test[(y == 1) & (p == 1)].groupby(event)['time'].min()
    t, s = rules.get(name, (None, None))
    rows.append({'방법': name,
                 '기준': f'온도 {t:.1f}°C, 연기 {s:.1f}%' if t is not None else '확률 0.5',
                 '찾음': tp, '미탐': fn, '오탐': fp,
                 '재현율': f'{tp / max(tp + fn, 1):.0%}',
                 '정밀도': f'{tp / (tp + fp):.0%}' if tp + fp else '-',
                 '찾은 상황': f'{len(hit)}/{len(first)}',
                 '첫 기록에서 찾음': f'{int((hit == first.reindex(hit.index)).sum())}/{len(first)}'})
result = pd.DataFrame(rows)

print(f'기준값·학습: 2/1~6/30 {len(dev):,}건 (경보 {int(dev["y"].sum())}건: '
      f'온도 {int(heat["y"].sum())}, 연기 {int(smoke["y"].sum())})')
print(f'테스트:      7/1~8/31 {len(test):,}건 (경보 {int(y.sum())}건: '
      f'온도 {int(test.loc[test["is_smoke"] == 0, "y"].sum())}, 연기 {int(test.loc[test["is_smoke"] == 1, "y"].sum())})')
display(result)   # 이 표를 캡처

m = result[result['방법'] == MODEL].iloc[0]
print('확인: 모델은 미탐 6, 오탐 2 가 나와야 함 →', '같음' if (m['미탐'], m['오탐']) == (6, 2) else '다름! 전처리나 파일을 확인')

# 모델과 규칙의 답이 다른 기록 (왜 차이가 나는지 볼 때)
show = ['place', 'time', 'is_smoke', 'val', 'prev', 'diff', 'gap_min', 'y']
for name in rules:
    diff = test[preds[name] != preds[MODEL]].assign(규칙=preds[name][preds[name] != preds[MODEL]],
                                                  모델=preds[MODEL][preds[name] != preds[MODEL]])
    print(f'\n{name}과 모델의 답이 다른 기록: {len(diff):,}건 (최대 15건만 표시)')
    if len(diff):
        print(diff[show + ['규칙', '모델']].head(15).to_string(index=False))
