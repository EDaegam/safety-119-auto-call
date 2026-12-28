# simulator (이설혜)

시연용 센서 기록과 CCTV 사진을 백엔드로 보냅니다. Python만 있으면 되고 따로 설치할 것은 없습니다. 시연 화면 왼쪽의 시뮬레이터 버튼으로도 같은 상황과 내 사진을 보낼 수 있습니다.

## 실행

[백엔드](../backend/README.md)를 먼저 켠 다음, 저장소 폴더에서 다른 터미널로 실행합니다.

```powershell
python simulator/simulate.py
```

| 시나리오 | 상황 | 예상 판정 |
| :--- | :--- | :--- |
| `fire` (기본) | 연기 0% → 90%, 화재 사진 | 즉시 신고 |
| `camera` | 연기 0% 그대로, 화재 사진 | 사람 확인 |
| `sensor` | 온도 24°C → 90°C, 정상 사진 | 사람 확인 |
| `normal` | 연기 0% 그대로, 정상 사진 | 정상 |
| `fault` | 센서 값이 비어 있음, 화재 사진 | 사람 확인 (센서 고장) |
| `nophoto` | 연기 0% → 90%, 사진 없음 | 사람 확인 (사진 없음) |
| `nozone` | 연기 0% → 90%, 화재 사진, 위치가 비어 있음 | 즉시 신고 (위치 확인 필요) |
| `all` | 위 일곱 가지를 차례로 | |

| 옵션 | 뜻 |
| :--- | :--- |
| `--image 사진.jpg` | 마지막 기록에 넣을 사진을 바꿈 |
| `--delay 5` | 기록 사이에 기다릴 시간(초), 기본 2 |
| `--server 주소` | 백엔드 주소, 기본 `http://127.0.0.1:8000` |

판정이 예상과 다르면 `!`로 표시합니다. 같은 구역에 처리하지 않은 알림이 있으면 새 알림을 만들지 않고 거기에 묶습니다.

## 코랩에서 시연

[demo_colab.ipynb](demo_colab.ipynb)를 [코랩에서 열어](https://colab.research.google.com/github/EDaegam/safety-119-auto-call/blob/main/simulator/demo_colab.ipynb) 차례로 실행합니다. PC에 설치할 것은 없고, 모델 파일이 있는 구글 계정이 필요합니다.

## 시연 데이터 (`data/sample/`)

- `demo.csv`: 시나리오별 기록. `value`는 원래 측정값(연기 90% → `900`, 비어 있으면 센서 고장), `minute`은 측정 간격(분)
- `images/fire.jpg`: 화재 사진. 예나님이 이미지 모델로 확인한 확신도 0.76
- `images/normal.jpg`: 공장 평소 사진. 같은 모델로 확인했을 때 박스 없음

| 사진 | 출처 |
| :--- | :--- |
| `fire.jpg` | NIST, [Room Flashover Experiments, Test 7](https://www.nist.gov/el/fcd/room-flashover-experiments-demonstrate-effectiveness-barrier-fabrics/test7) |
| `normal.jpg` | Pixabay / Wikimedia Commons (CC0), [Conveyor system in a factory](https://commons.wikimedia.org/wiki/File:Conveyor_system_in_a_factory.jpg) |

## 동작 방식

- 전송은 몇 초 간격이지만 측정 시각은 10분 간격으로 넣습니다. 센서 모델이 분 단위 기록으로 학습했기 때문입니다.
- 감지기 ID 뒤에 실행 시각을 붙입니다 (`SD-0301-143005`). 여러 번 시연해도 지난번 화재 값이 이전 기록으로 섞이지 않습니다.
