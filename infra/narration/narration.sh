#!/bin/bash
# GPU 라이브 서버에서 라이브 해설 워커를 켜고 꺼요. AWS CloudShell(서울)에서 저장소를 받은 뒤 실행해요.
#   bash infra/narration/narration.sh key              처음 한 번: 구글 키를 넣어요. 화면에 보이지 않아요
#   bash infra/narration/narration.sh on 채널번호...   깃허브에 올린 지금 커밋으로 만들어서 켜요. 적은 채널의 방송에만 해설을 넣어요
#   bash infra/narration/narration.sh model 모델 [목소리모델]   이미지를 다시 만들지 않고 AI 모델만 바꿔요. 예) model gemini-3.6-flash
#   bash infra/narration/narration.sh status           램, 그래픽카드, 최근 기록을 봐요
#   bash infra/narration/narration.sh off              꺼요. 방송은 끊기지 않고 해설만 없어져요
# 켤 때 모델을 정하려면 앞에 적어요: MODEL=gemini-3.6-flash TTS=gemini-3.8-flash-lite-tts bash ... on 채널번호. 적지 않으면 쓰던 모델을 그대로 써요.
# 켜거나 모델을 바꾸면 방송은 그대로고, 워커가 다시 준비될 때까지 해설만 빠져요.
# 먼저 디스코드 버튼으로 라이브 서버를 켜요. 서버를 껐다 켜면 워커도 저절로 다시 켜져요.
# 서버 요금은 버튼의 안내와 같고, 해설을 만드는 동안 구글 요금이 더 들어요. 하루에 HOURS시간까지만 만들어요(기본 3).
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
cd "$(dirname "$0")/../.."

on_server() { # 서버 안에서 실행할 글
  local id cmd state file
  id=$(aws ec2 describe-instances --filters Name=tag:Name,Values=audivia-live Name=instance-type,Values=g4dn.xlarge \
    Name=instance-state-name,Values=running --query 'Reservations[0].Instances[0].InstanceId' --output text)
  [[ $id == i-* ]] || { echo "라이브 서버가 꺼져 있어요. 디스코드에서 켠 뒤 다시 실행해 주세요."; return 1; }
  file=$(mktemp)
  # 이미지를 처음 만들 때는 10분이 넘을 수 있어서 한 시간까지 기다려요.
  jq -n --arg s "$1" '{commands: (["#!/bin/bash", "set -euo pipefail", "export HOME=/root"] + ($s | split("\n"))), executionTimeout: ["3600"]}' >"$file"
  cmd=$(aws ssm send-command --instance-ids "$id" --document-name AWS-RunShellScript --comment narration \
    --parameters "file://$file" --query Command.CommandId --output text)
  rm -f "$file"
  while state=$(aws ssm list-commands --command-id "$cmd" --query 'Commands[0].Status' --output text); [[ $state =~ Pending|InProgress ]]; do sleep 5; done
  aws ssm get-command-invocation --command-id "$cmd" --instance-id "$id" \
    --query '[Status,StandardOutputContent,StandardErrorContent]' --output text
  [ "$state" = Success ]
}

name() { # 모델 이름. 비었으면 쓰던 것을 써요
  [[ -z $1 || $1 =~ ^gemini-[a-z0-9.-]+$ ]] || { echo "모델 이름은 gemini-로 시작하고 소문자, 숫자, 점, -만 써요: $1"; exit 1; }
}

# 서버에서 IMAGE, ARGS, MODEL, TTS로 워커를 바꿔 켜요. 없는 모델이면 바꾸기 전에 멈춰서 돌던 워커가 그대로예요.
START='
secret() { aws ssm get-parameter --region ap-northeast-2 --name "/audivia/$1" --with-decryption --query Parameter.Value --output text; }
was() { docker inspect -f "{{range .Config.Env}}{{println .}}{{end}}" narration 2>/dev/null | sed -n "s/^$1=//p" || true; }
export GEMINI_API_KEY BUCKET VLM_MODEL TTS_MODEL
GEMINI_API_KEY=$(secret live-gemini-key); BUCKET=$(secret media-bucket)
VLM_MODEL=${MODEL:-$(was VLM_MODEL)}; TTS_MODEL=${TTS:-$(was TTS_MODEL)}
for m in $VLM_MODEL $TTS_MODEL; do
  printf "x-goog-api-key: %s" "$GEMINI_API_KEY" | curl -fsS -m 15 -o /dev/null -H @- "https://generativelanguage.googleapis.com/v1beta/models/$m" ||
    { echo "이 키로 $m 모델을 확인하지 못해서 바꾸지 않았어요."; exit 1; }
done
docker rm -f narration >/dev/null 2>&1 || true
docker volume create narration-out >/dev/null
docker run -d --init --name narration --restart unless-stopped --gpus all --memory 11g --cpus 3.5 -v narration-out:/app/vlm-input/out \
  -e GEMINI_API_KEY -e BUCKET -e VLM_MODEL -e TTS_MODEL -e API=https://audivia.cloud/api/v1 -e AWS_DEFAULT_REGION=ap-northeast-2 \
  --log-opt max-size=10m --log-opt max-file=3 "$IMAGE" $ARGS >/dev/null
echo "모델: ${VLM_MODEL:-기본}, 목소리: ${TTS_MODEL:-기본}"
docker images audivia-narration --format "{{.Repository}}:{{.Tag}}" | grep -vxF "$IMAGE" | xargs -r docker rmi >/dev/null || true
for _ in $(seq 60); do # 모델을 그래픽카드에 올릴 때까지 3분까지 기다려요
  sleep 3
  [ "$(docker inspect -f "{{.State.Running}} {{.RestartCount}}" narration)" = "true 0" ] || break
  docker logs narration 2>&1 | grep -E "모델이 준비됐습니다|맡음|내일까지 쉽니다" && exit 0
done
docker logs --tail 30 narration 2>&1
echo "워커가 준비되지 않았어요. 위 기록을 보고 off로 꺼 주세요."; exit 1'

case ${1:-} in
key)
  # 방송 화면과 말이 구글로 가요. 무료 키로 보낸 것은 구글의 제품 개선에 쓰일 수 있어서 결제를 연결한 키를 써요.
  read -rsp "결제를 연결한 구글 키를 붙여 넣고 Enter: " KEY && echo
  [[ $KEY =~ ^[A-Za-z0-9._-]{20,}$ ]] || { echo "구글 키 모양이 아니에요."; exit 1; }
  aws ssm put-parameter --name /audivia/live-gemini-key --type SecureString --overwrite --value "$KEY" >/dev/null
  echo "넣었어요. 워커를 다시 켜면(on) 새 키를 써요."
  ;;
on)
  shift
  CHANNELS=
  for n in "$@"; do
    [[ $n =~ ^[0-9]+$ ]] || { echo "채널 번호를 숫자로 적어요. 방송 중에 https://audivia.cloud/api/v1/lives 의 channel.id에서 봐요."; exit 1; }
    CHANNELS+=" --channel $n"
  done
  [[ $CHANNELS ]] || { echo "해설을 넣을 채널 번호를 적어요."; exit 1; }
  HOURS=${HOURS:-3}
  [[ $HOURS =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo "HOURS는 숫자로 적어요."; exit 1; }
  name "${MODEL:-}"; name "${TTS:-}"
  SHA=$(git rev-parse HEAD)
  # 새 이미지를 다 만든 뒤에 옛 워커를 바꿔요. 만들다 실패하면 돌던 워커는 그대로예요.
  # 방송을 받는 프로그램이 밀리지 않게 CPU와 램에 한도를 둬요.
  on_server "SHA=$SHA IMAGE=audivia-narration:$SHA ARGS='$CHANNELS --hours $HOURS' MODEL=${MODEL:-} TTS=${TTS:-}"'
docker run --rm --gpus all ubuntu:24.04 nvidia-smi -L || { echo "도커가 그래픽카드를 쓰지 못해요."; exit 1; }
D=$(mktemp -d); trap "rm -rf $D" EXIT
curl -fsSL "https://github.com/stereokkh/jungle-final-project/archive/$SHA.tar.gz" | tar xz -C "$D" --strip-components=1
docker build -q -t "$IMAGE" -f "$D/infra/narration/Dockerfile" "$D" >/dev/null'"$START"
  ;;
model)
  [[ ${2:-} ]] || { echo "바꿀 모델 이름을 적어요."; exit 1; }
  name "$2"; name "${3:-}"
  on_server "MODEL=$2 TTS=${3:-}"'
IMAGE=$(docker inspect -f "{{.Config.Image}}" narration 2>/dev/null) || { echo "워커가 없어요. 먼저 on으로 켜 주세요."; exit 1; }
ARGS=$(docker inspect -f "{{join .Config.Cmd \" \"}}" narration)'"$START"
  ;;
status) on_server 'docker stats --no-stream --format "{{.Name}} 램 {{.MemUsage}} CPU {{.CPUPerc}}"
nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader
docker logs --tail 30 narration 2>&1' ;;
off) on_server 'docker rm -f narration >/dev/null; echo 껐어요' ;;
*) sed -n 3,7p "$0"; exit 1 ;;
esac
