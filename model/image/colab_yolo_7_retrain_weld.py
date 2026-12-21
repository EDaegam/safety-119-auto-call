# YOLO 7단계: 용접 사진을 '불 아님'으로 넣어서 다시 학습 + 이전 모델과 비교
#
# 이유: 지금 모델이 용접 불꽃(아크 + 불티 뭉치)을 불꽃으로 착각함 (conf 0.25 에서 9.1%)
# 방법: 용접 영상 12개를 '영상 단위'로 나눔 → 학습 7개 / 검증 2개 / 시험 3개
#       학습·검증 용접 사진은 박스 없는 사진(= 불 아님)으로 추가
#       시험 용접 영상 3개는 학습에 절대 안 씀
#       이전 모델(best.pt)에서 이어서 10회차 추가 학습 (처음부터 하는 것보다 빠름, 약 1시간)
#
# 필요한 것 (같은 Colab 세션에 이미 있어야 함)
#   /content/fire4 : colab_yolo_2_train.py 의 셀 1, 셀 2
#   /content/weld  : colab_yolo_6_welding_fp.py 의 셀 A
#
# 기준값 고르는 목표 (결과 보기 전에 정해 둠)
#   사람 확인 : val 실내 위험 사진을 99% 이상 찾는 기준 중 가장 높은 값
#   즉시 119  : val 정상 사진(일반 + 용접) 오탐 1% 이하인 기준 중 가장 낮은 값

MIN_FIND = 0.99
MAX_FP   = 0.01

# ======================= [셀 1] 데이터 만들기 (fire5) =======================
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


# ======================= [셀 2] 다시 학습 (이전 모델에서 이어서 10회차) =======================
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


# ======================= [셀 3] 이전 모델 vs 새 모델 비교 =======================
# 두 모델 모두: val 로 기준 고르기 → test 로 1번 확인 (같은 규칙)
NEW = f'{PROJECT}/{RUN}/weights/best.pt'

def has_label(img):
    lab = img.replace('/images/', '/labels/').rsplit('.', 1)[0] + '.txt'
    return os.path.exists(lab) and any(len(l.split()) >= 5 for l in open(lab))

def build(split):
    rows = []
    for ip in sorted(glob.glob(f'{F5}/{split}/images/*')):
        n = os.path.basename(ip)
        kind = '용접' if n.startswith('wd_') else ('실내' if n.startswith('hf_') else '야외')
        rows.append(dict(img=ip, kind=kind, risk=has_label(ip)))
    return pd.DataFrame(rows)

def top_conf(model, imgs):
    out = []
    for k in range(0, len(imgs), 32):
        for r in model.predict(imgs[k:k+32], conf=0.05, imgsz=640, verbose=False):
            c = r.boxes.conf.cpu().numpy()
            out.append(float(c.max()) if len(c) else 0.0)
        gc.collect()
    return np.array(out)

V, T = build('val'), build('test')
THS = np.round(np.arange(0.05, 0.951, 0.05), 2)

def pick(D):
    risk_in = D[(D.kind == '실내') & D.risk]
    normal = D[~D.risk]                                   # 일반 정상 + 용접
    find = {t: (risk_in.top >= t).mean() for t in THS}
    fp = {t: (normal.top >= t).mean() for t in THS}
    ok1 = [t for t in THS if find[t] >= MIN_FIND]
    ok2 = [t for t in THS if fp[t] <= MAX_FP]
    return (max(ok1) if ok1 else 0.05), (min(ok2) if ok2 else 0.95)

def check(D, t):
    risk_in = D[(D.kind == '실내') & D.risk]
    normal = D[(D.kind != '용접') & ~D.risk]
    wd = D[D.kind == '용접']
    return {'실내 화재 찾은 비율': round((risk_in.top >= t).mean(), 3),
            '실내 미탐': f'{int((risk_in.top < t).sum())}/{len(risk_in)}',
            '일반 정상 오탐': f'{round((normal.top >= t).mean(), 3)} ({int((normal.top >= t).sum())}/{len(normal)})',
            '용접 오탐': f'{round((wd.top >= t).mean(), 3)} ({int((wd.top >= t).sum())}/{len(wd)})'}

result = []
for label, path in [('이전 모델', OLD), ('새 모델(용접 추가)', NEW)]:
    m = YOLO(path)
    V['top'] = top_conf(m, list(V.img)); T['top'] = top_conf(m, list(T.img))
    t_check, t_119 = pick(V)
    for name, t in [('사람 확인', t_check), ('즉시 119', t_119), ('고정 0.25', 0.25)]:
        result.append({'모델': label, '기준': f'{name} ({t})', **check(T, t)})
    del m; gc.collect()

print('\n===== test 비교 (기준은 각 모델의 val 로 고름, 용접 시험 영상:', W_SPLIT['test'], ') =====')
print(pd.DataFrame(result).to_string(index=False))

# 박스 단위 점수도 비교 (원래 화재 test, 용접 없음)
for label, path in [('이전 모델', OLD), ('새 모델(용접 추가)', NEW)]:
    mm = YOLO(path).val(data=f'{F4}/data.yaml', split='test', imgsz=640, batch=16, verbose=False, plots=False)
    print(f'{label}: 화재 test mAP50 = {mm.box.map50:.3f}, P = {mm.box.mp:.3f}, R = {mm.box.mr:.3f}')
