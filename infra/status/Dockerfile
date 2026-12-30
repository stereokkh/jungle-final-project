FROM python:3.13-slim
RUN pip install -q --no-cache-dir boto3==1.45.8 "psycopg[binary]==3.3.10" psycopg-pool==3.3.4 pydantic-settings==2.16.4
# setup-status.sh가 backend에서 필요한 파일만 골라 함께 보내요.
COPY . /app
WORKDIR /app
CMD ["python", "-u", "agent.py"]
