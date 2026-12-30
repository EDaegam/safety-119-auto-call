# backend (이설혜)

FastAPI + SQLite 서버입니다. API 명세는 [API.md](API.md)를 보세요.

## 실행 (Windows PowerShell, `backend/` 폴더에서)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

- 시연 화면: http://localhost:8000 (시뮬레이터 버튼, 이벤트 목록, 사진 박스, AI가 위험하다고 본 이유, 확인·진화 완료·오탐 처리, 접수 조회, 구역별 통계)
- API를 눌러 볼 수 있는 화면: http://localhost:8000/docs
- 다른 PC에서 접속하려면 `--host 0.0.0.0`을 붙입니다. 로그인 기능이 없으므로 시연할 때 같은 네트워크에서만 씁니다.
- DB와 받은 사진은 `data/`에 저장됩니다. 서버를 끄고 이 폴더를 지우면 처음 상태로 돌아갑니다.

## 모델 파일

`models/` 폴더를 만들어 저장소의 `model/weights/`에 있는 아래 파일을 복사해 넣고 서버를 다시 켭니다. `models/`는 Git에 올라가지 않습니다.

| 파일 | 원본 위치 (예나님 구글 드라이브) | 추가 설치 |
| :--- | :--- | :--- |
| `sensor_model_xgb.json` | `sensor_model/` | Microsoft Visual C++ 재배포 패키지 (x64) |
| `best.pt` | `yolo_runs/fire5_weld_ft10/weights/` | 위 패키지, `pip install -r requirements-image.txt` |

파일이 없으면 **임시 판정**을 씁니다. `/api/health`와 판정의 `model_version`에 `stub`으로 나옵니다.

- 이미지: 사진을 보지 않고 파일 이름으로 정합니다. `fire`가 있으면 확신도 0.62, `unsure`가 있으면 0.30, 그 외는 박스 없음
- 센서: 연기 55%, 온도 70°C 이상이면 이상

## 테스트

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```
