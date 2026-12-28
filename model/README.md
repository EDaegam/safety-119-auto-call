# model (조예나)

센서 모델(XGBoost)과 이미지 모델(YOLO26n). 학습은 Google Colab에서 실행했다.
원본 데이터는 저장소에 올리지 않는다. 최종 모델 파일 2개만 `weights/`에 올린다.

최종 정리: [model_summary.md](model_summary.md)

## 폴더

```text
model/
├── sensor/   센서 모델: 대전 화재 센서 데이터, XGBoost
├── image/    이미지 모델: D-Fire + Home fire, YOLO26n 4단계
└── weights/  최종 모델 파일: best.pt, sensor_model_xgb.json
```

## 센서 모델 (XGBoost)

| 항목 | 내용 |
| :--- | :--- |
| 데이터 | 대전광역시 재난안전 화재 센서 (data.go.kr 15167152), DCC·역전지하상가·유성온천역, 기록 95,302건 (화재 162건) |
| 입력 | `val`, `is_smoke`, `prev`, `diff`, `gap_min`, `max3` (이 순서) |
| 판정 | 화재 확률 0.5 이상이거나 연기 58.5% 이상, 온도 71.2°C 이상이면 센서 이상 |
| 검증 | 7~8월을 테스트로 떼어 두고, 2~6월에서 후보 3개 × 2번 검증 → XGBoost 선정 |
| 테스트 | 화재 사건 2건 모두 첫 기록에서 탐지, 기록 단위 미탐 6 · 오탐 2 |
| 근거 문서 | `sensor/sensor_model_comparison.html`, 컬럼 설명 `sensor/sensor_columns.md` |

- `sensor/colab_sensor_model_save.py`: 전처리 → 테스트 재확인 → 전체 기간 학습 → 드라이브 `sensor_model/`에 저장. 셀 4에 입력 계산·판정·SHAP 예시
- `colab_train_val_test.py`, `colab_time_cv*.py`, `colab_check_missed.py`: 모델 선정·검증 기록. `colab_sensor_model_save.py`의 셀 1(전처리)을 먼저 실행해야 함

## 이미지 모델 (YOLO26n)

| 항목 | 내용 |
| :--- | :--- |
| 데이터 | D-Fire 21,527건 + Home fire 6,500건 (학습 18,022 / 검증 4,399 / 테스트 5,606) |
| 클래스 | 0 연기, 1 불꽃(화면 5% 미만), 2 큰 불꽃(5~20%), 3 더 큰 불꽃(20% 이상) |
| 오탐 보완 | AI Hub 용접·용단 불티 비산 데이터(MIG)를 정상 이미지로 추가해 재학습, 용접 영상은 영상 단위로 학습 7 / 검증 2 / 테스트 3 |
| 결과 (테스트) | 용접 오탐 20.1% → 0%, 실내 화재 탐지율 92.5% → 92.4% (기준 0.25) |
| 판정 기준 | 0.15 이상 사람 확인, 0.5 이상 + 센서 이상 즉시 119 (팀 확정 전) |
| 결과 문서 | `image/image_model_result.html` |

| 파일 | 내용 |
| :--- | :--- |
| `colab_yolo_1_check.py` | 데이터 구조·박스 크기 분포 확인 (4단계 기준 정하기) |
| `colab_yolo_2_train.py` | 전처리(번호 맞추기, 4단계) + 학습 + 테스트 |
| `colab_yolo_3_check.py` | 이미지 단위·크기별·기준별 분석 |
| `colab_yolo_4_threshold.py` | 검증 데이터로 판정 기준 정하기 |
| `colab_yolo_5_factory_fp.py` | 공장 정상 영상(CarDA) 오탐 시험 |
| `colab_yolo_6_welding_fp.py` | 용접 영상 오탐 시험 |
| `colab_yolo_7_retrain_weld.py` | 용접 이미지 추가 재학습 + 이전 모델과 비교 |
| `colab_yolo_8_resume_all.py` | 런타임이 끊겼을 때 데이터 준비 + 재학습 이어서 하기 |

## 가중치 위치

저장소의 `weights/`에 최종 모델 파일이 있다. 원본은 구글 드라이브(예나 계정)에 있다.

- 센서: `MyDrive/sensor_model/sensor_model_xgb.json`, `sensor_model_info.json`
- 이미지 (최종): `MyDrive/yolo_runs/fire5_weld_ft10/weights/best.pt`

## 데이터 출처

- 대전광역시 재난안전 전기·화재 센서 데이터: https://www.data.go.kr/data/15167152/fileData.do
- D-Fire: https://github.com/gaiasd/DFireDataset
- Home fire: https://www.kaggle.com/datasets/pengbo00/home-fire-dataset (CC BY-NC)
- 용접·용단 불티 비산 데이터: AI Hub dataSetSn=71901
- CarDA: https://zenodo.org/records/14644367 (CC BY 4.0)
