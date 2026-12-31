# 해설 대시보드. 이 폴더에서 docker compose up --build 로 켠다. 안내는 INSTALL.md에 있다.
FROM python:3.13-slim
ARG TORCH=cpu
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN pip install -q --no-cache-dir torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/$TORCH
WORKDIR /app/experiments/vlm-input
COPY experiments/vlm-input/requirements-look.txt experiments/vlm-input/requirements-listen.txt ./
RUN pip install -q --no-cache-dir -r requirements-look.txt -r requirements-listen.txt sherpa-onnx==2.0.4
# 모델은 거의 바뀌지 않아서 코드보다 먼저 받는다
COPY infra/narration/models.txt /app/infra/narration/
COPY experiments/vlm-input/start.py experiments/vlm-input/models.txt ./
RUN python start.py --only-models $([ "$TORCH" = cpu ] && echo small || echo all)
COPY experiments /app/experiments
# DATA는 compose.yaml이 이 폴더와 이어 준다. 결과와 올린 영상이 컨테이너 밖에 남는다
ENV IN_DOCKER=1 DATA=/data PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 YOLO_CONFIG_DIR=/tmp HOME=/tmp
ENTRYPOINT ["python", "-u", "start.py"]
