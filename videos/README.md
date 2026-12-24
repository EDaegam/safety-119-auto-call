# 동영상 판정

영상에서 1초마다 사진을 1장씩 뽑아 이미지 모델로 판정합니다. 3장 연속 감지되면 "현장 확인"으로 표시합니다. 알림 기록(DB)에는 남기지 않습니다.

| 파일 | 하는 일 |
|---|---|
| `serve_all.py` | 관제 화면(`/`), 백엔드(`/api`, `/server/`), 동영상(`/video/`)을 한 주소로 묶음. 실시간 판정 기록 비우기(`/demo/reset`)도 여기 있음 |
| `video_judge.py` | 영상을 받아 사진을 뽑고 판정 |
| `video.html` | 동영상 화면 |
| `videos/list.json` | 영상 목록과 출처 |

## 실행

저장소 맨 위 폴더에서 실행합니다.

```
pip install -r backend/requirements-image.txt
python -m uvicorn serve_all:app --port 8000
```

`http://localhost:8000/video/`로 들어갑니다.

영상 파일은 저작권 때문에 올리지 않았습니다. 목록의 영상을 보려면 `videos/`에 `list.json`의 `id`와 같은 이름으로 `.mp4`와 `.jpg`를 넣습니다. 파일이 없어도 "내 영상 넣기"는 쓸 수 있습니다.
