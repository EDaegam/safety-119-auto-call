# 백엔드 API 명세 (MVP)

12/24 1차 시연용 API입니다. 담당: 이설혜

> **확정 전 항목**
> - 판정 규칙 (2장): 12/21 예나님 제안입니다. 팀 확인이 필요합니다.
> - 센서 전송 간격 (3장): 가상 값으로 1초~10분 간격에서 판정이 같은 것까지 확인했습니다. 실제 현장 데이터로는 시험하지 않았습니다.
> - 관리자 처리 흐름: 대원님 목업의 1분·10분 자동 상향 규칙과 "조치하러 감"·"진화 완료" 단계를 반영할지 결정해야 합니다.
>
> 모델 파일: 이미지 모델 `best.pt`(`fire5_weld_ft10`), 센서 모델 `sensor_model_xgb.json`. 둘 다 저장소의 `model/weights/`에 있습니다.

---

## 1. 공통 규칙

- 모든 주소는 `/api`로 시작합니다.
- 요청과 응답은 JSON입니다. 사진을 보낼 때만 `multipart/form-data`를 씁니다.
- 시간은 ISO 8601에 한국 시간대를 붙입니다. 예: `2026-12-24T14:03:21+09:00`
- 이벤트 ID는 정수입니다.
- 접수번호는 `글자-YYYYMMDD-NNNN` 형식입니다. 예: `E-20261224-0001`
  - `E`(Emergency)는 즉시 신고, `C`(Check)는 사람 확인 알림을 접수한 것입니다. 접수를 누른 순간의 판정으로 정합니다.
  - 뒷번호는 `E`와 `C`를 합쳐 하루 단위로 이어서 셉니다. `119-`로 시작하는 예전 번호도 그대로 조회됩니다.
- 관리자 화면은 2초마다 `GET /api/events?since=...`를 요청해서 새 이벤트를 가져옵니다. WebSocket은 쓰지 않습니다.

### 오류 형식

```json
{ "error": { "code": "EVENT_NOT_FOUND", "message": "이벤트 12를 찾을 수 없습니다" } }
```

| HTTP 코드 | 상황 |
| :--- | :--- |
| `400` | 입력 오류 (필드 누락, 형식 오류) |
| `404` | 이벤트나 접수번호가 없음 |
| `409` | 이미 처리된 이벤트를 다시 확인하거나 무시하려고 함 |

---

## 2. 판정 방식

모델 두 개의 결과를 합쳐 판정합니다.

| 모델 | 입력 | 출력 | 이상 기준 |
| :--- | :--- | :--- | :--- |
| 이미지 모델 (YOLO26n, `fire5_weld_ft10`) | CCTV 사진 | 박스별 확신도 | `image_score`: 박스 확신도 중 최댓값 |
| 센서 모델 (XGBoost, `sensor_model_xgb.json`) | 센서 특성 6개 | 화재 확률과 SHAP | `sensor_score >= 0.5`이거나 측정값이 기준값 이상이면 `sensor_abnormal: true` |

### 센서 기준값 규칙

연기 58.5% 이상이거나 온도 71.2°C 이상이면, 센서 모델이 정상이라고 해도 센서 이상으로 봅니다. 2~6월로 학습한 모델이 7~8월 테스트에서 놓친 경보 6건을 이 규칙은 모두 찾았습니다. 기준값은 2~6월 데이터로 정했고 `backend/app/config.py`의 `SENSOR_LIMIT`에 있습니다.

모델은 정상인데 규칙 때문에 이상이 되면 `reason`에 `센서 이상 (확률 0.10, 기준값 58.5% 이상)`처럼 적습니다. 이때 `sensor_score`는 0.5 미만이어도 `sensor_abnormal`은 `true`입니다.

### 판정 (`decision`)

이미지와 센서 중 하나라도 이상하면 최소 `REVIEW`입니다.

| `image_score` | 센서 | 판정 | 이유 |
| :--- | :--- | :--- | :--- |
| 0.5 이상 | 이상 | `REPORT` (즉시 신고) | 두 근거가 모두 화재를 가리킴 |
| 0.5 이상 | 정상 | `REVIEW` (사람 확인) | 화재 초기에는 연기가 감지기에 닿기 전에 카메라가 먼저 볼 수 있음 |
| 0.15 이상 0.5 미만 | 이상 / 정상 | `REVIEW` | 카메라 확신이 낮음 |
| 0.15 미만 | 이상 | `REVIEW` | 카메라가 못 보는 곳(기계 뒤, 천장)의 화재일 수 있음. 센서는 용접 불똥에도 울리므로 즉시 신고는 하지 않음 |
| 0.15 미만 | 정상 | `NORMAL` | |
| 상관없음 | 고장 | `REVIEW` | 센서 값이 없어 사진만으로 판정함. 사진이 정상이어도 센서를 점검해야 하므로 사람이 확인함 |
| 사진 없음 | 상관없음 | `REVIEW` | 센서만으로 판정함. 센서가 정상이어도 카메라를 점검해야 하므로 사람이 확인함 |

### 빠지거나 이상한 값

센서, 사진, 위치 중 하나가 빠져도 요청을 거절하지 않고 남은 자료로 판정합니다. 거절하면 불이 나도 알림이 뜨지 않습니다.

| 상황 | 처리 |
| :--- | :--- |
| 센서 값이 비어 있거나 숫자가 아님 | 센서 고장 |
| 나올 수 있는 범위(연기 0~100%, 온도 -30~150°C)를 벗어난 센서 값 | 센서 고장. 받은 값은 `reason`에 남음 |
| 사진이 없음, 열 수 없음, 10MB를 넘음 | 사진 없음 (`image_fault`) |
| 위치가 비어 있거나 공백뿐임 | `zone_id`를 `위치 모름 (감지기 ID)`로 저장하고 위치 확인 필요로 표시 (`zone_known: false`). 어디인지 모르는 다른 불끼리 묶이지 않게 감지기마다 따로 알림 |
| 등록되지 않은 구역 | 받은 이름을 그대로 쓰고 위치 확인 필요로 표시 (`zone_known: false`) |

등록된 구역은 `backend/app/config.py`의 `ZONES`입니다. 환경 변수 `ZONES`에 쉼표로 이어 적어 바꿀 수 있습니다. 위치를 몰라도 판정은 바뀌지 않습니다. 정상 판정이면 알림은 띄우지 않습니다.

### 이벤트 상태 (`status`)

| 값 | 뜻 |
| :--- | :--- |
| `WAITING` | 판정이 `REPORT`나 `REVIEW`라서 관리자 확인을 기다리는 중 |
| `CONFIRMED` | 관리자가 확인해서 접수번호가 발급됨 |
| `DISMISSED` | 관리자가 오탐으로 처리함 |
| `RESOLVED` | 관리자가 불을 끄고 진화 완료로 처리함. 접수번호는 없음 |
| `NORMAL` | 판정이 정상이라 따로 처리할 필요 없음 |
| `MERGED` | 같은 구역의 확인 대기 알림에 묶임. 목록에는 나오지 않고, 묶인 알림은 `merged_into`에 있음 |

### 같은 불을 알림 하나로 묶기

- 같은 `zone_id`에 `WAITING` 알림이 있으면 새 알림을 만들지 않고 거기에 묶습니다. 알림의 `detected_count`가 1 늘고 `last_received_at`이 바뀝니다. 그래서 접수번호도 하나만 나옵니다.
- 새 감지가 더 위험하면 알림의 판정, 사진, 센서 기록을 새 감지로 바꿉니다. `REVIEW`는 `REPORT`로 올라가고, 다시 약해져도 내려가지 않습니다.
- 위험한 순서: `REPORT` > 이미지 확신도 구간(0.5 이상 > 0.15 이상 > 미만) > 센서 이상 > 사진이 있음
- 관리자가 처리한 뒤(`CONFIRMED`, `DISMISSED`, `RESOLVED`)에 또 감지되면 새 알림입니다.
- `NORMAL` 판정은 묶지 않습니다. 묶인 감지의 측정값, 사진, 판정은 모두 DB에 남습니다.

### 확인이 늦으면 즉시 신고로 올리기

- `REVIEW` 알림을 1분 동안 아무도 확인하지 않으면 `REPORT`로 올립니다. `ack`로 조치하러 간 뒤에는 10분 동안 결과(`resolve`, `confirm`, `dismiss`)가 없으면 올립니다.
- 서버가 1초마다 확인하므로 화면을 열어 두지 않아도 올라갑니다. 남은 시간은 이벤트 상세의 `due_in`(초)이고, 올라간 이유는 `overdue_reason`입니다.
- 센서 고장이나 사진 없음뿐이고 위험 신호가 없으면 시간을 재지 않습니다(`due_in`이 `null`). 그 알림에 위험한 감지가 묶이면 그때부터 1분을 잽니다.
- 시간은 환경 변수 `ACK_SECONDS`(기본 60), `RESOLVE_SECONDS`(기본 600)로 바꿉니다.

### 동영상 알림

`serve_all.py`의 동영상 화면에서 1초마다 뽑은 사진이 3장 연속 감지되면 고른 구역에 알림을 만듭니다. 센서가 없으므로 판정은 `REVIEW`이고 `source`가 `"VIDEO"`, `sensor_type`이 `"video"`입니다. 묶기와 시간 규칙은 똑같이 적용됩니다.

`REPORT` 판정도 자동으로 접수하지 않습니다. 관리자가 확인을 눌러야 접수되고, 화면에서는 긴급으로 강조만 합니다.

### 처리 이력 (`action`)

| 값 | 뜻 |
| :--- | :--- |
| `DETECTED` | 이벤트 수신과 판정 |
| `CONFIRMED` | 관리자 확인 |
| `DISMISSED` | 관리자 오탐 처리 |
| `RECEIVED` | 모의 119 접수 완료 |
| `ESCALATED` | 묶인 감지 때문에 `REVIEW`에서 `REPORT`로 올라감 |
| `UPDATED` | 판정은 같지만 더 뚜렷한 감지로 사진과 근거가 바뀜 |
| `ACKED` | 관리자가 조치하러 감 |
| `RESOLVED` | 진화 완료 |
| `OVERDUE` | 확인이나 결과가 늦어 `REPORT`로 올라감 |

### 박스 라벨 (`label`)

| `class_id` | `label` | 뜻 | 기준 (화면에서 차지하는 넓이) |
| :--- | :--- | :--- | :--- |
| 0 | `smoke` | 연기 | 연기 박스 |
| 1 | `fire` | 불꽃 | 5% 미만 |
| 2 | `fire_large` | 큰 불꽃 | 5% 이상 20% 미만 |
| 3 | `fire_xlarge` | 더 큰 불꽃 | 20% 이상 |

확신도 0.15 미만인 박스는 응답에 넣지 않습니다.

---

## 3. 센서 값 처리

센서 모델은 특성 6개를 입력으로 받습니다. 이 중 4개는 **같은 감지기의 이전 기록**이 있어야 계산됩니다. 그래서 시뮬레이터는 측정값 하나만 보내고, **서버가 감지기별 기록을 DB에 저장해 6개를 계산**합니다.

| 키 | 뜻 | 단위 | 계산 |
| :--- | :--- | :--- | :--- |
| `val` | 현재 센서 값 | 온도는 °C, 연기는 % | 원래 값 × 0.1 |
| `is_smoke` | 연기 감지기면 1, 온도 감지기면 0 | - | `sensor_type`으로 결정 |
| `prev` | 같은 감지기의 직전 값 | 위와 같음 | DB에서 조회 |
| `diff` | `val - prev` (얼마나 올랐나) | 위와 같음 | |
| `gap_min` | 직전 기록과의 시간 차이 | 분 | DB에서 조회 |
| `max3` | 같은 감지기의 최근 3개 값 중 최댓값 | 위와 같음 | DB에서 조회 (현재 값 포함) |

- 모델에는 위 순서대로 넣습니다. 계산은 예나님 코드(`model/sensor/colab_sensor_model_save.py` 셀 4)의 `make_features`, `judge`를 그대로 씁니다.
- **센서 종류 코드:** API는 `smoke`/`heat` 문자열로 받고, 서버가 모델 코드로 바꿉니다 (`smoke` → 3, `heat` → 1). 원본 데이터의 센서타입 값과 같습니다.
- **첫 기록:** 직전 기록이 없으면 `prev`, `diff`, `gap_min`은 빈 값(NaN)으로 넣습니다. XGBoost가 빈 값을 처리합니다. API 응답에서는 `null`로 보입니다. `max3`는 현재 값만으로 계산합니다.
- **값 범위 참고:** 실제 화재 기록은 온도 71.5~110°C, 연기 58.9~100%입니다. 평소 값은 온도 약 23°C, 연기 약 0%입니다.
- **전송 간격:** 학습 데이터는 감지기 기록 간격이 분 단위입니다. 가상 값으로 1초, 5초, 1분, 10분 간격을 시험했을 때 판정은 모두 같았습니다. 실제 현장 데이터로는 아직 시험하지 않았습니다.

---

## 4. 엔드포인트 요약

| 메서드 | 주소 | 호출하는 쪽 | 하는 일 |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/events` | 시뮬레이터 | 센서 측정값과 사진을 보내고 판정을 받음 |
| `GET` | `/api/events` | 관리자 화면 | 이벤트 목록 |
| `GET` | `/api/events/{id}` | 관리자 화면 | 이벤트 상세와 판정 근거 |
| `GET` | `/api/events/{id}/image` | 관리자 화면 | 원본 사진 |
| `POST` | `/api/events/{id}/ack` | 관리자 화면 | 현장 확인하러 감 |
| `POST` | `/api/events/{id}/resolve` | 관리자 화면 | 진화 완료 |
| `POST` | `/api/events/{id}/confirm` | 관리자 화면 | 확인 후 모의 접수 |
| `POST` | `/api/events/{id}/dismiss` | 관리자 화면 | 오탐 처리 |
| `GET` | `/api/reports/{receipt_no}` | 관리자 화면 | 접수번호로 상태와 이력 조회 |
| `GET` | `/api/stats` | 관리자 화면 | 구역별 알림 수와 오탐 원인 |
| `GET` | `/api/health` | 공통 | 서버와 모델 상태 |

---

## 5. 엔드포인트 상세

### `POST /api/events`

시뮬레이터가 센서 측정값 1개와 사진 1장을 보냅니다. 형식은 `multipart/form-data`입니다.

| 필드 | 형식 | 필수 | 내용 |
| :--- | :--- | :--- | :--- |
| `detector_id` | 문자열 | O | 감지기 ID. 같은 감지기의 이전 기록을 찾는 데 씀 |
| `sensor_type` | 문자열 | O | `smoke` (연기 감지기) 또는 `heat` (온도 감지기) |
| `value` | 숫자 | X | 비어 있거나 숫자가 아니거나 범위(연기 0~1000, 온도 -300~1500)를 벗어나면 센서 고장으로 처리. 원래 측정값. 데이터의 센서값 그대로 (예: 연기 90% → `900`). 서버가 × 0.1 해서 `val`로 씀 |
| `measured_at` | 문자열 | O | 측정 시각 |
| `image` | 파일 | X | jpg 또는 png. 없거나 열 수 없으면 센서만으로 판정 |
| `zone_id` | 문자열 | X | 구역. 예: `"A동-3층"`. 없으면 위치 확인 필요로 표시 |

응답: `201 Created`. 본문은 `GET /api/events/{id}`와 같은 이벤트 객체입니다. 기존 알림에 묶였으면 그 알림을 돌려줍니다. 방금 보낸 감지의 결과는 `detection`에 따로 있습니다.

```json
"detection": { "id": 15, "decision": "REPORT", "reason": "이미지 확신도 0.62 (0.5 이상), 센서 이상 (확률 0.97)", "merged": true }
```

---

### `GET /api/events`

| 쿼리 | 필수 | 내용 |
| :--- | :--- | :--- |
| `status` | X | 상태로 거르기. 예: `WAITING` |
| `since` | X | 이 시각부터 감지된 이벤트만 (같은 시각 포함). 새 감지가 묶인 알림도 다시 나옴. 마지막으로 받은 이벤트의 `last_received_at`을 넣으면 됨. 같은 이벤트가 다시 올 수 있으니 `id`로 구분 |
| `limit` | X | 최대 개수. 기본 50, 최대 200 |

최근에 감지된 이벤트가 먼저 나옵니다 (`last_received_at` 순).

```json
[
  {
    "id": 12,
    "zone_id": "A동-3층",
    "zone_known": true,
    "detector_id": "SD-0301",
    "measured_at": "2026-12-24T14:03:21+09:00",
    "received_at": "2026-12-24T14:03:22+09:00",
    "last_received_at": "2026-12-24T14:03:22+09:00",
    "detected_count": 1,
    "decision": "REPORT",
    "image_score": 0.62,
    "image_fault": false,
    "sensor_abnormal": true,
    "sensor_fault": false,
    "status": "WAITING",
    "receipt_no": null
  }
]
```

---

### `GET /api/events/{id}`

```json
{
  "id": 12,
  "zone_id": "A동-3층",
  "zone_known": true,
  "measured_at": "2026-12-24T14:03:21+09:00",
  "received_at": "2026-12-24T14:03:22+09:00",
  "last_received_at": "2026-12-24T14:03:22+09:00",
  "detected_count": 1,
  "merged_into": null,
  "dismiss_cause": null,
  "sensor": {
    "detector_id": "SD-0301",
    "sensor_type": "smoke",
    "value": 900,
    "fault": false,
    "features": { "val": 90.0, "is_smoke": 1, "prev": 0.0, "diff": 90.0, "gap_min": 10.0, "max3": 90.0 }
  },
  "image_url": "/api/events/12/image",
  "status": "WAITING",
  "judgment": {
    "decision": "REPORT",
    "reason": "이미지 확신도 0.62 (0.5 이상), 센서 이상 (확률 0.97)",
    "image_score": 0.62,
    "sensor_score": 0.97,
    "sensor_abnormal": true,
    "boxes": [
      { "class_id": 1, "label": "fire", "confidence": 0.62, "x": 120, "y": 80, "w": 60, "h": 90 },
      { "class_id": 0, "label": "smoke", "confidence": 0.41, "x": 90, "y": 20, "w": 140, "h": 110 }
    ],
    "shap": [
      { "feature": "diff", "value": 90.0, "contribution": 3.1 },
      { "feature": "val", "value": 90.0, "contribution": 2.4 },
      { "feature": "max3", "value": 90.0, "contribution": 1.2 },
      { "feature": "prev", "value": 0.0, "contribution": -0.3 },
      { "feature": "gap_min", "value": 10.0, "contribution": 0.1 },
      { "feature": "is_smoke", "value": 1, "contribution": 0.05 }
    ],
    "model_version": { "image": "fire5_weld_ft10", "sensor": "sensor_model_xgb" }
  },
  "receipt_no": null
}
```

예시의 점수와 SHAP 숫자는 형식을 보여주기 위한 값입니다. 실제 값은 모델이 계산합니다.

- `sensor.features`: 첫 기록이면 `prev`, `diff`, `gap_min`이 `null`입니다.
- `sensor.fault`: 센서 고장이면 `true`입니다. 이때 `sensor.value`, `sensor.features`, `judgment.sensor_score`, `judgment.shap`은 `null`이고 `sensor_abnormal`은 `false`입니다.
- 사진 없음이면 `image_url`과 `judgment.image_score`가 `null`이고 `boxes`는 빈 배열입니다.
- `boxes`: 원본 사진 기준 픽셀 좌표입니다. `x`, `y`는 왼쪽 위 모서리입니다. 확신도 0.15 이상인 박스만 넣고, 없으면 빈 배열입니다.
- `shap`: 센서 모델 입력 6개가 판정에 준 영향입니다. 예나님 `judge()`가 주는 `{특성: 값}`을 서버가 이 목록 형식으로 바꿉니다. 기여도 절댓값이 큰 순서로 정렬하고, 양수는 화재 쪽, 음수는 정상 쪽입니다. 단위는 확률이 아니라 모델 내부 점수(log-odds)라서 1보다 클 수 있습니다. 센서 모델이 임시 판정(`"stub"`)이거나 센서 고장일 때 `null`입니다.

오류: `404 EVENT_NOT_FOUND`

---

### `GET /api/events/{id}/image`

원본 사진 파일을 돌려줍니다 (`image/jpeg` 또는 `image/png`).

오류: `404 EVENT_NOT_FOUND`, 사진이 없으면 `404 IMAGE_NOT_FOUND`

---

### `POST /api/events/{id}/ack`, `POST /api/events/{id}/resolve`

요청: `{ "operator": "관리자1", "memo": "소화기로 진화" }` (`memo`는 선택)

응답: `200 OK`. 본문은 갱신된 이벤트 객체입니다. `ack`는 상태를 `WAITING`으로 두고 `acked_at`을 채우며, `resolve`는 `RESOLVED`로 바꿉니다.

오류:
- `404 EVENT_NOT_FOUND`
- `409 ALREADY_HANDLED`: `ack`는 아직 확인하지 않은 `REVIEW` 알림에만, `resolve`는 `WAITING`에만 됩니다

---

### `POST /api/events/{id}/confirm`

요청:

```json
{ "operator": "관리자1", "memo": "CCTV로 불꽃 확인" }
```

`memo`는 선택입니다.

응답: `201 Created`

```json
{
  "receipt_no": "E-20261224-0001",
  "status": "RECEIVED",
  "received_at": "2026-12-24T14:04:02+09:00"
}
```

오류:
- `404 EVENT_NOT_FOUND`
- `409 ALREADY_HANDLED`: 상태가 `WAITING`이 아님

---

### `POST /api/events/{id}/dismiss`

요청:

```json
{ "operator": "관리자1", "cause": "WELDING", "reason": "2번 작업대 용접 불똥" }
```

`cause`는 필수이고 아래 다섯 개 중 하나입니다. 글로 쓰면 같은 원인이 따로 세어져서 정해진 값만 받습니다. `reason`은 선택입니다.

| `cause` | 뜻 |
| :--- | :--- |
| `WELDING` | 용접 |
| `LIGHT` | 조명·노을 |
| `STEAM_DUST` | 수증기·먼지 |
| `SENSOR_FAULT` | 센서 고장 |
| `OTHER` | 기타 |

응답: `200 OK`. 본문은 갱신된 이벤트 객체입니다 (`status: "DISMISSED"`).

오류:
- `404 EVENT_NOT_FOUND`
- `409 ALREADY_HANDLED`: 상태가 `WAITING`이 아님

---

### `GET /api/reports/{receipt_no}`

새로고침한 뒤 접수번호로 다시 열 때 씁니다.

```json
{
  "receipt_no": "E-20261224-0001",
  "event_id": 12,
  "status": "RECEIVED",
  "history": [
    { "at": "2026-12-24T14:03:22+09:00", "action": "DETECTED", "actor": "system", "detail": "REPORT: 이미지 확신도 0.62 (0.5 이상), 센서 이상 (확률 0.97)" },
    { "at": "2026-12-24T14:04:02+09:00", "action": "CONFIRMED", "actor": "관리자1", "detail": "CCTV로 불꽃 확인" },
    { "at": "2026-12-24T14:04:02+09:00", "action": "RECEIVED", "actor": "system", "detail": "모의 119 접수" }
  ]
}
```

모의 접수 상태는 MVP에서 `RECEIVED` 하나만 씁니다. 출동, 완료 같은 상태는 고도화 기간(1/4~1/8)에 추가합니다.

오류: `404 REPORT_NOT_FOUND`

---

### `GET /api/stats`

어느 구역에서 자주 감지되고, 어디서 왜 오탐이 나는지 봅니다. 정상 판정은 세지 않습니다.

```json
{
  "zones": [
    { "zone_id": "A동-3층", "alerts": 5, "detections": 12, "confirmed": 2, "dismissed": 1, "resolved": 1, "waiting": 1 }
  ],
  "causes": [
    { "cause": "WELDING", "count": 2, "label": "용접" }
  ]
}
```

- 위치가 비어 있던 알림은 `위치 모름` 한 줄로 합칩니다.
- `alerts`: 알림 수. 묶인 감지는 알림 하나로 셉니다. `detections`는 묶인 것까지 센 감지 횟수입니다.
- `confirmed`는 접수, `dismissed`는 오탐, `resolved`는 진화 완료, `waiting`은 확인 대기 수입니다.
- `cause`가 생기기 전에 오탐 처리한 기록은 `cause`가 `null`이고 `label`이 "기록 없음"입니다.

---

### `GET /api/health`

```json
{ "status": "ok", "models": { "image": "loaded", "sensor": "loaded" } }
```

모델마다 실제 모델을 불러왔으면 `"loaded"`, 파일이 없어 임시 판정을 쓰고 있으면 `"stub"`입니다. 이때 판정의 `model_version`도 `"stub"`입니다.

---

## 6. 변경 이력

| 날짜 | 내용 |
| :--- | :--- |
| 12/21 | 초안 |
| 12/21 | 모델 결과 반영: 판정을 이미지 확신도와 센서 이상 조합으로 변경(`fire_score` 삭제), 센서 입력을 감지기 측정값으로 변경하고 특성 6개는 서버가 계산, 박스 라벨 4종과 `class_id` 추가, `reason`·`sensor_abnormal` 추가, `shap`은 준비 전까지 `null` |
| 12/21 | 센서 모델 연동 정보 반영: SHAP 제공(`judge()` 결과를 목록으로 변환), 첫 기록은 `prev`·`diff`·`gap_min`을 NaN(`null`)으로, 센서 종류 코드(`smoke` → 3, `heat` → 1), 화재 예시 값을 `900`(연기 90%)으로 변경, 전송 간격 주의 추가, 가짜 모델 대신 실제 모델 파일 기준으로 `health` 변경 |
| 12/23 | 서버 뼈대 구현에 맞춤: 목록에 `received_at` 추가, `since`는 같은 시각 포함, 모델 파일이 없으면 `health`에 `"stub"` 표시 |
| 12/24 | 센서 고장이면 거절하지 않고 사진만으로 판정(`fault`, `sensor_fault` 추가), 같은 구역의 알림을 하나로 묶기(`detected_count`, `last_received_at`, `merged_into`, `detection` 추가, `since`와 정렬은 `last_received_at` 기준) |
| 12/24 | 오탐 처리에 원인(`cause`) 필수로 추가, 이벤트에 `dismiss_cause` 추가, 구역별 통계 `GET /api/stats` 추가 |
| 12/28 | 사진이나 위치가 없어도 거절하지 않고 판정(`image_fault`, `zone_known` 추가, `image_url`과 `image_score`가 `null`일 수 있음), 나올 수 없는 센서 값(연기 0~100%, 온도 -30~150°C 밖)은 센서 고장으로 처리 |
| 12/28 | 센서 기준값 규칙 추가: 연기 58.5%, 온도 71.2°C 이상이면 모델과 상관없이 `sensor_abnormal: true` |
| 12/30 | 확인이 1분, 결과가 10분 늦으면 즉시 신고로 올림(`ack`, `resolve`, `RESOLVED`, `OVERDUE`, `due_in`, `overdue_reason`), 동영상 3장 연속 감지 알림(`source`), 이벤트 상세에 `history` 추가 |
