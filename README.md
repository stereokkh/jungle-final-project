# 해설 대시보드

방송 화면을 공유하면 AI가 화면해설을 만들고, VLM에 들어간 프레임·소리·글자와 나온 해설을 함께 돌아보는 도구다. 이 브랜치에는 대시보드를 켜는 데 필요한 것만 있다.

**설치와 실행: [experiments/vlm-input/INSTALL.md](experiments/vlm-input/INSTALL.md)**

윈도우에서 [파이썬 3.13](https://www.python.org/downloads/)이 있으면:

```
cd experiments/vlm-input
py -3.13 start.py
```

도커가 있으면:

```
cd experiments/vlm-input
docker compose up --build
```

구조와 API는 [DASHBOARD.md](experiments/vlm-input/DASHBOARD.md)에 있다. 코드는 `feat/#191-analysis-dashboard` 브랜치에서 고치고, 이 브랜치는 거기서 필요한 파일만 옮겨 만든다. `dev`에 합치지 않는다.
