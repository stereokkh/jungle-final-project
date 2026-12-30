# 라이브 해설을 만드는 워커. 저장소 맨 위 폴더에서 만들어요: docker build -f infra/narration/Dockerfile .
# NVIDIA 그래픽카드가 있어야 돌아요: docker run --gpus all ...
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN pip install -q --no-cache-dir torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cu126
COPY experiments/vlm-input/requirements-*.txt /tmp/
RUN pip install -q --no-cache-dir -r /tmp/requirements-look.txt -r /tmp/requirements-listen.txt -r /tmp/requirements-onair.txt sherpa-onnx==2.0.4
WORKDIR /app
# 모델은 거의 바뀌지 않아서 코드보다 먼저 받아요. 코드만 고치면 다시 받지 않아요.
# 받아쓰기는 사용 조건이 분명한 whisper-large-v3-turbo(MIT)를 써요. PC에서 쓰는 whisper-small-komixv2는 조건이 없어서 서버에 올리지 않아요.
COPY infra/narration/get_models.py infra/narration/models.txt /tmp/models/
RUN python /tmp/models/get_models.py /app
COPY experiments/audio-timeline ./audio-timeline
COPY experiments/live-caption ./live-caption
COPY experiments/screen-text ./screen-text
COPY experiments/vlm-input ./vlm-input
# 받아쓰기(ctranslate2)가 torch와 함께 설치된 CUDA 라이브러리를 찾게 해요
ENV LD_LIBRARY_PATH=/usr/local/lib/python3.13/site-packages/nvidia/cublas/lib:/usr/local/lib/python3.13/site-packages/nvidia/cudnn/lib \
    KOREAN_MODEL=/app/audio-timeline/.cache/models/whisper-large-v3-turbo \
    TZ=KST-9 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 YOLO_CONFIG_DIR=/tmp YOLO_OFFLINE=true HF_HUB_OFFLINE=1
RUN mkdir -p vlm-input/out && chown -R nobody vlm-input/out
USER nobody
WORKDIR /app/vlm-input
ENTRYPOINT ["python", "-u", "worker.py"]
