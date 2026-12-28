#!/bin/bash
# 서버와 화면을 AWS에 올려요. GitHub Actions(deploy.yml)가 실행해요.
# 필요한 값: TAG(커밋), WEB_BUCKET(화면 버킷), ALLOWED_ORIGINS(허용할 화면 주소, 쉼표로 구분)
# SITE_URL은 회사 로그인을 마치고 돌아올 주소예요.
# LOGIN_ENABLED가 true면 로그인 API와 관리자 화면도 올려요. 없으면 꺼져요.
set -euo pipefail
cd "$(dirname "$0")/.."
export LOGIN_ENABLED="${LOGIN_ENABLED:-false}"
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2

echo "1. 서버 이미지 만들기"
read -r ID ARCH < <(aws ec2 describe-instances --filters Name=tag:Name,Values=audivia-server Name=instance-state-name,Values=running \
  --query 'Reservations[0].Instances[0].[InstanceId,Architecture]' --output text)
REPO=$(aws ecr describe-repositories --repository-names audivia-api --query 'repositories[0].repositoryUri' --output text)
aws ecr get-login-password | docker login --username AWS --password-stdin "${REPO%%/*}" >/dev/null
# 서버 CPU에 맞춰 만들어요. 배포 컴퓨터와 CPU가 다르면 여기서 멈춰서, 돌던 서버는 그대로예요.
docker build -q --platform "linux/${ARCH/x86_64/amd64}" -t "$REPO:$TAG" backend
docker push -q "$REPO:$TAG"

echo "2. 서버 바꾸기"
PARAMS=$(jq -n --rawfile s infra/run-on-server.sh --arg i "$REPO:$TAG" --arg o "$ALLOWED_ORIGINS" --arg l "$LOGIN_ENABLED" --arg u "$SITE_URL" \
  '{commands: (["#!/bin/bash", "export IMAGE=\($i|@sh) ALLOWED_ORIGINS=\($o|@sh) LOGIN_ENABLED=\($l|@sh) SITE_URL=\($u|@sh)"] + ($s | split("\n")))}')
CMD=$(aws ssm send-command --instance-ids "$ID" --document-name AWS-RunShellScript --comment "deploy $TAG" \
  --parameters "$PARAMS" --query Command.CommandId --output text)
OK=1
aws ssm wait command-executed --command-id "$CMD" --instance-id "$ID" || OK=0
aws ssm get-command-invocation --command-id "$CMD" --instance-id "$ID" --query '[Status,StandardOutputContent,StandardErrorContent]' --output text
[ "$OK" = 1 ]

echo "3. 화면 올리기"
# 주소를 비우면 화면이 자기 주소의 /api로 요청해요. 그래서 도메인이 바뀌어도 화면을 고칠 필요가 없어요.
(cd frontend && npm ci --no-audit --no-fund && VITE_API_URL= npm run build)
# assets는 이름에 해시가 붙어서 오래 저장해도 되고, 나머지는 매번 새로 확인해요.
aws s3 sync frontend/dist/assets "s3://$WEB_BUCKET/assets" --only-show-errors --cache-control "public,max-age=31536000,immutable"
aws s3 sync frontend/dist "s3://$WEB_BUCKET" --only-show-errors --exclude "assets/*" --delete --cache-control "no-cache"
echo "배포 완료: $TAG"
