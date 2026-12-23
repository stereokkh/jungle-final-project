# deploy.sh가 서버 안에서 실행하는 부분이에요. 새 서버가 응답하지 않으면 이전 이미지로 되돌려요.
# 저장소와 Actions 기록이 공개라서 서버 로그는 여기 출력하지 않아요. 서버에서 docker logs api 로 봐요.
set -euo pipefail
export HOME=/root
aws ecr get-login-password --region ap-northeast-2 | docker login --username AWS --password-stdin "${IMAGE%%/*}" >/dev/null 2>&1
docker pull -q "$IMAGE" >/dev/null
# DB 주소는 connect-db.sh가 넣어 둬요. 비밀번호가 들어 있으니 출력하지 않아요.
export DATABASE_URL
DATABASE_URL=$(aws ssm get-parameter --region ap-northeast-2 --name /audivia/database-url --with-decryption \
  --query Parameter.Value --output text 2>/dev/null) || echo "DB 주소를 읽지 못했어요. DB를 쓰는 API는 500이 나와요."

start() {
  docker rm -f api >/dev/null 2>&1
  docker run -d --name api --restart unless-stopped -p 80:8000 -e ALLOWED_ORIGINS -e DATABASE_URL \
    --log-opt max-size=10m --log-opt max-file=3 "$1" >/dev/null
  for _ in $(seq 30); do
    curl -fsS -m 2 http://localhost/api/v1/health 2>/dev/null && return 0
    sleep 1
  done
  return 1
}

OLD=$(docker inspect -f '{{.Config.Image}}' api 2>/dev/null || true)
if start "$IMAGE"; then
  docker image prune -af >/dev/null
  exit 0
fi
echo "새 서버가 30초 안에 응답하지 않았어요."
if [ -n "$OLD" ] && start "$OLD"; then echo "이전 버전으로 되돌렸어요."; fi
exit 1
