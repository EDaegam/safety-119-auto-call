# 센서 모델(XGBoost) 다시 만들어서 구글 드라이브에 저장
# 12/16 과 같은 전처리·같은 설정. 모델 선택(검증)은 이미 끝났으므로 XGBoost 만 학습
#
# 순서
#   [셀 1] 대전 화재 센서 CSV 3개 올리기 + 전처리
#   [셀 2] 확인용: 2/1~6/30 로 학습 → 7/1~8/31 테스트 (12/16 결과: 미탐 6, 오탐 2, 재현율 0.76 과 같아야 함)
#   [셀 3] 실제 사용 모델: 전체 기간으로 학습 → 드라이브 sensor_model 폴더에 저장
#   [셀 4] 사용 예시 (설혜님 전달용): 원본 값 → 입력 6개 계산 → 판정 + 영향(SHAP)
#
# GPU 필요 없음 (CPU 런타임으로 충분)

# ======================= [셀 1] 데이터 올리기 + 전처리 =======================
!pip -q install xgboost
import io, os, json
import numpy as np, pandas as pd
from google.colab import files, drive
from xgboost import XGBClassifier
from sklearn.metrics import confusion_matrix

drive.mount('/content/drive')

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

print(df.groupby('place').agg(기록=('y', 'size'), 화재기록=('y', 'sum'), 감지기=('id', 'nunique')))
print('합계', len(df), '건 / 화재', int(df['y'].sum()), '건')   # 12/16: 95,302 / 162


# ======================= [셀 2] 확인: 12/16 테스트 결과 다시 나오는지 =======================
def make_xgb(d):
    w = (d['y'] == 0).sum() / max(d['y'].sum(), 1)
    return XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05,
                         scale_pos_weight=w, eval_metric='logloss', random_state=0)

TEST_START = pd.Timestamp('2025-07-01')
dev, test = df[df['time'] < TEST_START], df[df['time'] >= TEST_START]
check = make_xgb(dev).fit(dev[FEATS], dev['y'])
pred = (check.predict_proba(test[FEATS])[:, 1] >= 0.5).astype(int)
tn, fp, fn, tp = confusion_matrix(test['y'], pred, labels=[0, 1]).ravel()
print(f'테스트 7/1~8/31: {len(test):,}건, 화재 {int(test["y"].sum())}건 → 미탐 {fn}, 오탐 {fp}, 재현율 {tp / max(tp + fn, 1):.2f}')
print('12/16 결과: 미탐 6, 오탐 2, 재현율 0.76 → 같으면 전처리·설정이 같은 것')


# ======================= [셀 3] 실제 사용 모델 저장 =======================
OUT = '/content/drive/MyDrive/sensor_model'
os.makedirs(OUT, exist_ok=True)

deploy = make_xgb(df).fit(df[FEATS], df['y'])
deploy.save_model(f'{OUT}/sensor_model_xgb.json')

info = {
    'model': 'XGBoost (n_estimators=300, max_depth=4, learning_rate=0.05)',
    'trained_on': '대전 화재 센서 3곳 (DCC, 역전지하상가, 유성온천역) 2025-02-01 ~ 2025-08-31 전체',
    'features_in_order': FEATS,
    'features': {
        'val': '현재 센서 값 (원본 값 × 0.1). 온도 감지 센서는 °C, 연기 감지 센서는 %',
        'is_smoke': '연기 감지 센서면 1, 온도 감지 센서면 0',
        'prev': '같은 감지기의 직전 값 (첫 기록이면 비움 = NaN)',
        'diff': 'val - prev (첫 기록이면 NaN)',
        'gap_min': '같은 감지기의 직전 기록과 시간 차이, 분 (첫 기록이면 NaN)',
        'max3': '같은 감지기의 최근 3개 값(현재 포함) 중 최댓값',
    },
    'threshold': 0.5,
    'output': 'predict_proba[:, 1] = 화재 확률. 0.5 이상이면 센서 이상',
}
json.dump(info, open(f'{OUT}/sensor_model_info.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('저장 완료:', os.listdir(OUT))


# ======================= [셀 4] 사용 예시 (설혜님 전달용) =======================
# 서버는 감지기별로 최근 기록 2개를 기억해 두고, 새 값이 오면 입력 6개를 계산
import xgboost as xgb

model = XGBClassifier()
model.load_model(f'{OUT}/sensor_model_xgb.json')

def make_features(value_raw, sensor_type, time, history):
    """value_raw: 센서가 보낸 원본 값 / sensor_type: 1=온도, 3=연기
       history: 같은 감지기의 이전 기록 [(time, val), ...] 오래된 순 (val 은 × 0.1 한 값)"""
    val = value_raw * 0.1
    prev_t, prev_v = history[-1] if history else (None, np.nan)
    gap = (pd.Timestamp(time) - pd.Timestamp(prev_t)).total_seconds() / 60 if prev_t else np.nan
    last3 = [v for _, v in history[-2:]] + [val]
    return {'val': val, 'is_smoke': int(sensor_type == 3), 'prev': prev_v,
            'diff': val - prev_v, 'gap_min': gap, 'max3': max(last3)}

def judge(feat):
    X = pd.DataFrame([feat])[FEATS]
    prob = float(model.predict_proba(X)[0, 1])
    # SHAP 값: 양수면 화재 쪽으로, 음수면 정상 쪽으로 민 정도 (마지막 칸은 기본값이라 뺌)
    contrib = model.get_booster().predict(xgb.DMatrix(X), pred_contribs=True)[0]
    shap = {f: round(float(c), 3) for f, c in zip(FEATS, contrib[:-1])}
    return {'fire_prob': round(prob, 3), 'sensor_abnormal': prob >= 0.5, 'shap': shap}

# 참고: 실제 데이터에서 화재 기록 값은 온도 71.5~110°C (중앙 91.3), 연기 58.9~100% (중앙 90)
#       평소 값은 온도 중앙 23°C, 연기 중앙 0%
# 예시: 연기 감지 센서가 0% → 90.0% 로 갑자기 오른 경우
hist = [('2025-07-17 18:00', 0.0), ('2025-07-17 18:10', 0.0)]
print(judge(make_features(900, 3, '2025-07-17 18:20', hist)))
# 예시: 온도 감지 센서가 평소처럼 24°C
hist = [('2025-07-17 18:00', 24.1), ('2025-07-17 18:10', 24.0)]
print(judge(make_features(241, 1, '2025-07-17 18:20', hist)))
