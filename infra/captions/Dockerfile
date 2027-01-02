# 자막을 만드는 서버. 저장소 맨 위 폴더에서 만들어요: docker build -f infra/captions/Dockerfile .
FROM python:3.13-slim
COPY backend/requirements.txt /tmp/
RUN pip install -q --no-cache-dir -r /tmp/requirements.txt av==19.1.0 onnxruntime==1.32.0
WORKDIR /app
COPY backend/src ./src
COPY prototypes/junghyuk/ai-captions /captions
ENV CAPTION_CODE=/captions CAPTION_MODEL=/model CAPTION_DATA=/data PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
# 소리 모델 YAMNet(Apache-2.0, 16MB). --split이 받은 파일을 코드에 적힌 값과 견줘서 다르면 멈춰요.
# 얼굴 찾는 모델 YuNet(MIT, 0.23MB)은 speaker_spot.py --get이 받아 견줘요. 출처와 저작권 표시는 그 파일에 있어요.
# 웃는 얼굴을 가리는 표정 모델(Apache-2.0, 4.6MB)은 laugh_spot.py --get이 받아 견줘요.
# 소리 모델 ATST-F(CC BY 4.0, 87MB)는 팀 저장소의 릴리스 captions-model-1에서 받아요. 출처는 sure_sfx.py에 있고, --get도 받은 파일을 견줘요.
RUN mkdir /model /data && chown nobody /data \
 && python -c "from urllib.request import urlretrieve as get; get('https://huggingface.co/bragigmbh/yamnet-onnx/resolve/main/yamnet_wave15600.onnx', '/model/yamnet_wave15600.onnx')" \
 && python /captions/yamnet.py --split && python /captions/sure_sfx.py --get && python /captions/speaker_spot.py --get && python /captions/laugh_spot.py --get && chmod -R a+rX /model
USER nobody
CMD ["python", "-u", "-m", "src.modules.sound.worker"]
