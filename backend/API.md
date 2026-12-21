# 백엔드 API 명세 (MVP)

12/24 1차 시연용 API입니다. 담당: 이설혜

> **확정 전 항목** (12/22 모델 발표 후 수정)
> - `sensor`의 실제 키 이름
> - 판정 기준값 `0.8` / `0.5`
> - `sensor_score`와 `image_score`를 `fire_score`로 합치는 방법
> - `boxes` 좌표 형식
>
> 그 전까지는 가짜 모델(`model_version: "stub-0.1"`)이 이 문서의 형식대로 값을 돌려줍니다.

---

## 1. 공통 규칙

- 모든 주소는 `/api`로 시작합니다.
- 요청과 응답은 JSON입니다. 사진을 보낼 때만 `multipart/form-data`를 씁니다.
- 시간은 ISO 8601에 한국 시간대를 붙입니다. 예: `2026-12-24T14:03:21+09:00`
- 이벤트 ID는 정수입니다.
- 접수번호는 `119-YYYYMMDD-NNNN` 형식입니다. 예: `119-20261224-0001`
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

## 2. 값 정의

### 판정 (`decision`)

| 값 | 뜻 | 기준 (임시) |
| :--- | :--- | :--- |
| `REPORT` | 즉시 신고 | `fire_score >= 0.8` |
| `REVIEW` | 사람 확인 | `0.5 <= fire_score < 0.8` |
| `NORMAL` | 정상 | `fire_score < 0.5` |

### 이벤트 상태 (`status`)

| 값 | 뜻 |
| :--- | :--- |
| `WAITING` | 판정이 `REPORT`나 `REVIEW`라서 관리자 확인을 기다리는 중 |
| `CONFIRMED` | 관리자가 확인해서 접수번호가 발급됨 |
| `DISMISSED` | 관리자가 오탐으로 처리함 |
| `NORMAL` | 판정이 정상이라 따로 처리할 필요 없음 |

`REPORT` 판정도 자동으로 접수하지 않습니다. 관리자가 확인을 눌러야 접수되고, 화면에서는 긴급으로 강조만 합니다.

### 처리 이력 (`action`)

| 값 | 뜻 |
| :--- | :--- |
| `DETECTED` | 이벤트 수신과 판정 |
| `CONFIRMED` | 관리자 확인 |
| `DISMISSED` | 관리자 오탐 처리 |
| `RECEIVED` | 모의 119 접수 완료 |

---

## 3. 엔드포인트 요약

| 메서드 | 주소 | 호출하는 쪽 | 하는 일 |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/events` | 시뮬레이터 | 센서 값과 사진을 보내고 판정을 받음 |
| `GET` | `/api/events` | 관리자 화면 | 이벤트 목록 |
| `GET` | `/api/events/{id}` | 관리자 화면 | 이벤트 상세와 판정 근거 |
| `GET` | `/api/events/{id}/image` | 관리자 화면 | 원본 사진 |
| `POST` | `/api/events/{id}/confirm` | 관리자 화면 | 확인 후 모의 접수 |
| `POST` | `/api/events/{id}/dismiss` | 관리자 화면 | 오탐 처리 |
| `GET` | `/api/reports/{receipt_no}` | 관리자 화면 | 접수번호로 상태와 이력 조회 |
| `GET` | `/api/health` | 공통 | 서버와 모델 상태 |

---

## 4. 엔드포인트 상세

### `POST /api/events`

시뮬레이터가 센서 기록 1줄과 사진 1장을 보냅니다. 형식은 `multipart/form-data`입니다.

| 필드 | 형식 | 필수 | 내용 |
| :--- | :--- | :--- | :--- |
| `sensor` | 문자열 (JSON) | O | 센서 값. 키는 모델 입력 컬럼과 같게 맞춤 |
| `image` | 파일 | O | jpg 또는 png |
| `zone_id` | 문자열 | O | 구역. 예: `"A동-3층"` |
| `captured_at` | 문자열 | O | 측정 시각 |

`sensor` 예시:

```json
{ "temperature": 58.2, "humidity": 21.0, "smoke": 0.41, "co": 35 }
```

응답: `201 Created`. 본문은 `GET /api/events/{id}`와 같은 이벤트 객체입니다.

---

### `GET /api/events`

| 쿼리 | 필수 | 내용 |
| :--- | :--- | :--- |
| `status` | X | 상태로 거르기. 예: `WAITING` |
| `since` | X | 이 시각 이후에 받은 이벤트만 |
| `limit` | X | 최대 개수. 기본 50 |

최신 이벤트가 먼저 나옵니다.

```json
[
  {
    "id": 12,
    "zone_id": "A동-3층",
    "captured_at": "2026-12-24T14:03:21+09:00",
    "decision": "REPORT",
    "fire_score": 0.91,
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
  "captured_at": "2026-12-24T14:03:21+09:00",
  "received_at": "2026-12-24T14:03:22+09:00",
  "sensor": { "temperature": 58.2, "humidity": 21.0, "smoke": 0.41, "co": 35 },
  "image_url": "/api/events/12/image",
  "status": "WAITING",
  "judgment": {
    "decision": "REPORT",
    "fire_score": 0.91,
    "sensor_score": 0.87,
    "image_score": 0.94,
    "shap": [
      { "feature": "temperature", "value": 58.2, "contribution": 0.31 },
      { "feature": "smoke", "value": 0.41, "contribution": 0.22 },
      { "feature": "humidity", "value": 21.0, "contribution": -0.04 }
    ],
    "boxes": [
      { "label": "fire", "confidence": 0.88, "x": 120, "y": 80, "w": 60, "h": 90 }
    ],
    "model_version": "stub-0.1"
  },
  "receipt_no": null
}
```

- `shap`: 기여도 절댓값이 큰 순서로 정렬합니다. 그대로 막대 차트로 그리면 됩니다. 양수는 화재 쪽, 음수는 정상 쪽입니다.
- `boxes`: 원본 사진 기준 픽셀 좌표입니다. `x`, `y`는 왼쪽 위 모서리입니다. 박스가 없으면 빈 배열입니다.

오류: `404 EVENT_NOT_FOUND`

---

### `GET /api/events/{id}/image`

원본 사진 파일을 돌려줍니다 (`image/jpeg` 또는 `image/png`).

오류: `404 EVENT_NOT_FOUND`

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
  "receipt_no": "119-20261224-0001",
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
{ "operator": "관리자1", "reason": "조리 연기" }
```

응답: `200 OK`. 본문은 갱신된 이벤트 객체입니다 (`status: "DISMISSED"`).

오류:
- `404 EVENT_NOT_FOUND`
- `409 ALREADY_HANDLED`: 상태가 `WAITING`이 아님

---

### `GET /api/reports/{receipt_no}`

새로고침한 뒤 접수번호로 다시 열 때 씁니다.

```json
{
  "receipt_no": "119-20261224-0001",
  "event_id": 12,
  "status": "RECEIVED",
  "history": [
    { "at": "2026-12-24T14:03:22+09:00", "action": "DETECTED", "actor": "system", "detail": "REPORT 판정 (0.91)" },
    { "at": "2026-12-24T14:04:02+09:00", "action": "CONFIRMED", "actor": "관리자1", "detail": "CCTV로 불꽃 확인" },
    { "at": "2026-12-24T14:04:02+09:00", "action": "RECEIVED", "actor": "system", "detail": "모의 119 접수" }
  ]
}
```

모의 접수 상태는 MVP에서 `RECEIVED` 하나만 씁니다. 출동, 완료 같은 상태는 고도화 기간(1/4~1/8)에 추가합니다.

오류: `404 REPORT_NOT_FOUND`

---

### `GET /api/health`

```json
{ "status": "ok", "model": "stub" }
```

`model`은 가짜 모델이면 `"stub"`, 실제 모델을 불러왔으면 `"loaded"`입니다.

---

## 5. 변경 이력

| 날짜 | 내용 |
| :--- | :--- |
| 12/21 | 초안 |
