#!/bin/bash
# 메인 서버(ARM)에서 자막 만들기를 임시로 켜고 꺼요. AWS CloudShell(서울)에서 저장소를 받은 뒤 실행해요.
#   bash infra/captions/captions.sh allow        처음 한 번: 서버가 수집한 영상의 원본을 읽을 수 있게 해요
#   bash infra/captions/captions.sh allow-bedrock  처음 한 번: 구글 대신 AWS의 AI를 쓸 수 있게 해요. 쓴 만큼 돈이 들어요
#   bash infra/captions/captions.sh on           AWS의 AI로 켜요. 구글은 쓰지 않아요
#   bash infra/captions/captions.sh add 영상id    그 영상의 자막을 만들게 해요. 수집한 영상만 돼요
#   bash infra/captions/captions.sh status       램, CPU, 최근 기록을 봐요
#   bash infra/captions/captions.sh off          끄고 이미지까지 지워요. 만든 자막은 DB에 남아요
# 먼저 DB에 자막 표가 있어야 해요(infra/connect-db.sh).
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
cd "$(dirname "$0")/../.."

on_server() { # 서버 안에서 실행할 글
  local id cmd state
  id=$(aws ec2 describe-instances --filters Name=tag:Name,Values=audivia-server Name=instance-state-name,Values=running \
    --query 'Reservations[0].Instances[0].InstanceId' --output text)
  jq -n --arg s "$1" '{commands: (["#!/bin/bash", "set -euo pipefail", "export HOME=/root"] + ($s | split("\n")))}' >/tmp/captions.json
  cmd=$(aws ssm send-command --instance-ids "$id" --document-name AWS-RunShellScript --comment captions \
    --parameters file:///tmp/captions.json --query Command.CommandId --output text)
  while state=$(aws ssm list-commands --command-id "$cmd" --query 'Commands[0].Status' --output text); [[ $state =~ Pending|InProgress ]]; do sleep 3; done
  aws ssm get-command-invocation --command-id "$cmd" --instance-id "$id" \
    --query '[Status,StandardOutputContent,StandardErrorContent]' --output text
  [ "$state" = Success ]
}

case ${1:-} in
allow)
  BUCKET=$(aws ssm get-parameter --name /audivia/media-bucket --query Parameter.Value --output text)
  aws iam put-role-policy --role-name audivia-server --policy-name captions --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
{\"Effect\":\"Allow\",\"Action\":\"s3:GetObject\",\"Resource\":\"arn:aws:s3:::$BUCKET/raw/youtube/*\"}]}"
  echo "수집한 영상을 읽을 수 있어요."
  ;;
allow-bedrock)
  BUCKET=$(aws ssm get-parameter --name /audivia/media-bucket --query Parameter.Value --output text)
  aws iam put-role-policy --role-name audivia-server --policy-name captions-bedrock --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
{\"Effect\":\"Allow\",\"Action\":[\"transcribe:StartTranscriptionJob\",\"transcribe:GetTranscriptionJob\",\"transcribe:DeleteTranscriptionJob\",\"transcribe:StartStreamTranscriptionWebSocket\"],\"Resource\":\"*\"},
{\"Effect\":\"Allow\",\"Action\":[\"s3:PutObject\",\"s3:GetObject\",\"s3:DeleteObject\"],\"Resource\":\"arn:aws:s3:::$BUCKET/captions-tmp/*\"},
{\"Effect\":\"Allow\",\"Action\":\"bedrock:InvokeModel\",\"Resource\":[\"arn:aws:bedrock:*:*:inference-profile/global.anthropic.claude-haiku-5-5\",\"arn:aws:bedrock:*::foundation-model/anthropic.claude-haiku-5-5\",\"arn:aws:bedrock:::foundation-model/anthropic.claude-haiku-5-5\"]}]}"
  echo "AWS의 AI를 쓸 수 있어요."
  ;;
on)
  SHA=$(git rev-parse HEAD)
  # API와 CPU, 램을 나눠 쓰니 한도를 둬요. 넘으면 자막만 멈추고 API는 그대로예요.
  on_server "SHA=$SHA"'
D=$(mktemp -d); trap "rm -rf $D" EXIT
curl -fsSL "https://github.com/stereokkh/jungle-final-project/archive/$SHA.tar.gz" | tar xz -C "$D" --strip-components=1
docker build -q -t "audivia-captions:$SHA" -f "$D/infra/captions/Dockerfile" "$D" >/dev/null
secret() { aws ssm get-parameter --region ap-northeast-2 --name "/audivia/$1" --with-decryption --query Parameter.Value --output text; }
export DATABASE_URL MEDIA_BUCKET CAPTION_AI=bedrock
DATABASE_URL=$(secret database-url); MEDIA_BUCKET=$(secret media-bucket)
LIMITS="--memory 900m --memory-swap 900m --cpus 1 -e DATABASE_URL -e MEDIA_BUCKET -e CAPTION_AI"
docker run --rm $LIMITS "audivia-captions:$SHA" python -m src.modules.sound.worker check
docker rm -f captions >/dev/null 2>&1 || true
docker run -d --name captions --restart unless-stopped $LIMITS --log-opt max-size=10m --log-opt max-file=3 "audivia-captions:$SHA" >/dev/null
sleep 5; docker ps --filter name=captions --format "{{.Names}} {{.Status}}"'
  ;;
add)
  [[ ${2:-} =~ ^[A-Za-z0-9_-]+$ ]] || { echo "영상 id를 적어요."; exit 1; }
  on_server "docker exec captions python -m src.modules.sound.worker add $2"
  ;;
status) on_server 'docker stats --no-stream --format "{{.Name}} 램 {{.MemUsage}} CPU {{.CPUPerc}}"; docker logs --tail 30 captions 2>&1' ;;
off) on_server 'docker rm -f captions >/dev/null; docker images -q audivia-captions | xargs -r docker rmi -f >/dev/null; echo 껐어요' ;;
*) sed -n 3,10p "$0"; exit 1 ;;
esac
