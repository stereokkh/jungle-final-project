# deploy.sh가 서버 안에서 실행하는 부분이에요. 새 서버가 응답하지 않으면 이전 이미지로 되돌려요.
# 저장소와 Actions 기록이 공개라서 서버 로그는 여기 출력하지 않아요. 서버에서 docker logs api 로 봐요.
set -euo pipefail
export HOME=/root
aws ecr get-login-password --region ap-northeast-2 | docker login --username AWS --password-stdin "${IMAGE%%/*}" >/dev/null 2>&1
docker pull -q "$IMAGE" >/dev/null
# DB 주소와 관리자 비밀번호는 connect-db.sh가 넣어 둬요. 비밀번호가 들어 있으니 출력하지 않아요.
secret() {
  aws ssm get-parameter --region ap-northeast-2 --name "/audivia/$1" --with-decryption \
    --query Parameter.Value --output text 2>/dev/null
}
export DATABASE_URL ADMIN_PASSWORD
DATABASE_URL=$(secret database-url) || echo "DB 주소를 읽지 못했어요. DB를 쓰는 API는 500이 나와요."
ADMIN_PASSWORD=$(secret admin-password) || echo "관리자 비밀번호를 읽지 못했어요. 비용 화면에 로그인할 수 없어요."

# 회사 로그인 키(JSON). 없으면 회사 로그인만 꺼져요. 넣는 방법: docs/AWS_SETUP.md
export LOGIN_KEYS
LOGIN_KEYS=$(secret login-keys) || LOGIN_KEYS='{}'

# 영상 올리기. 역할 주소에는 계정 번호가 있어서 저장소에 적지 않고 여기서 만들어요.
export MEDIA_BUCKET MEDIA_URL=https://d1vj7lxk8dtcnh.cloudfront.net CONVERT_ROLE
MEDIA_BUCKET=$(secret media-bucket) || echo "영상 버킷을 읽지 못했어요. 영상을 올릴 수 없어요. create-upload.sh를 실행해요."
CONVERT_ROLE=arn:aws:iam::$(aws sts get-caller-identity --query Account --output text):role/audivia-convert
# 방송하는 사람이 OBS에 넣을 주소. 메인 서버가 받아요. 1935번 문은 setup-live.sh가 열어요.
export LIVE_URL=rtmp://origin.audivia.cloud/live

start() {
  docker rm -f api >/dev/null 2>&1
  docker run -d --name api --restart unless-stopped -p 80:8000 -e ALLOWED_ORIGINS -e DATABASE_URL -e ADMIN_PASSWORD -e LOGIN_ENABLED -e SITE_URL -e LOGIN_KEYS \
    -e MEDIA_BUCKET -e MEDIA_URL -e CONVERT_ROLE -e LIVE_URL \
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
