FROM python:3.13-slim
RUN pip install -q --no-cache-dir boto3==1.42.0
COPY live.py mpegts.py /
CMD ["python", "-u", "/live.py"]
