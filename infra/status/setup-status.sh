#!/bin/bash
# 현황에 필요한 것을 준비해요. AWS CloudShell에서 실행해요. 추가 비용은 없어요.
#   bash setup-status.sh install   메인 서버와 (켜져 있으면) 라이브 서버에 상태 기록기를 켜요. 다시 실행해도 괜찮아요.
#   bash setup-status.sh discord   현황을 띄울 디스코드 채널의 웹후크 주소를 넣어요. 바꿀 때도 이것만 하면 돼요.
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
cd "$(dirname "$0")"

install() { # AWS에 있는 이름, 기록에 쓸 이름
  local id cmd
  id=$(aws ec2 describe-instances --filters Name=tag:Name,Values="$1" Name=instance-state-name,Values=running \
    --query 'Reservations[0].Instances[0].InstanceId' --output text)
  [[ $id == i-* ]] || { echo "$1: 꺼져 있어서 건너뛰어요."; return 0; }
  jq -n --arg f "$FILES" --arg s "$2" '{commands: ["set -eu", "export HOME=/root",
    "cloud-init status --wait >/dev/null || true", "rm -rf /opt/audivia-status && mkdir -p /opt/audivia-status && cd /opt/audivia-status",
    "echo \($f) | base64 -d | tar xz", "docker build -q -t audivia-status . >/dev/null", "docker rm -f status >/dev/null 2>&1 || true",
    "docker run -d --name status --restart unless-stopped --network host --memory 250m -v live-rec:/rec:ro -e SERVER=\($s) --log-opt max-size=1m audivia-status >/dev/null",
    "sleep 65", "docker ps --filter name=status --format \"{{.Names}} {{.Status}}\"", "docker logs status 2>&1 | tail -3"]}' >"/tmp/$1.json"
  cmd=$(aws ssm send-command --instance-ids "$id" --document-name AWS-RunShellScript --comment status \
    --parameters "file:///tmp/$1.json" --query Command.CommandId --output text)
  while [[ $(aws ssm list-commands --command-id "$cmd" --query 'Commands[0].Status' --output text) =~ Pending|InProgress ]]; do sleep 3; done
  aws ssm get-command-invocation --command-id "$cmd" --instance-id "$id" \
    --query '[Status,StandardOutputContent,StandardErrorContent]' --output text | sed "s/^/$1: /"
}

case ${1:-} in
install)
  # 디스코드 메시지를 만드는 코드는 웹 화면과 같은 것을 써요.
  FILES=$(tar cz agent.py Dockerfile -C ../../backend \
    src/config.py src/db.py src/modules/stats/{read,aws,discord}.py | base64 -w0)
  install audivia-server main &
  install audivia-live live &
  wait
  ;;
discord)
  read -rsp "디스코드 웹후크 주소를 붙여 넣고 Enter (화면에 보이지 않아요): " HOOK && echo
  [[ $HOOK =~ ^https://(discord|discordapp)\.com/api/webhooks/[0-9]+/[A-Za-z0-9_-]+$ ]] || { echo "웹후크 주소가 아니에요."; exit 1; }
  aws ssm put-parameter --name /audivia/discord-status --type SecureString --overwrite --value "$HOOK" >/dev/null
  echo "넣었어요. 상태 기록기가 켜져 있으면 1분 안에 현황 메시지가 나타나요."
  ;;
*) sed -n 3,4p "$0"; exit 1 ;;
esac
