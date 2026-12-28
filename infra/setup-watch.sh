#!/bin/bash
# 메인 서버에 자동 재시작(watch-on-server.sh)을 설치해요. AWS CloudShell에서 실행해요. 추가 비용은 없어요.
#   bash setup-watch.sh install   설치하고 켜요. 고친 뒤 다시 실행해도 괜찮아요.
#   bash setup-watch.sh discord   디스코드 웹후크 주소를 넣고 시험 알림을 보내요. 주소는 화면에 보이지 않아요.
#   bash setup-watch.sh remove    끄고 지워요.
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2

on_server() { # 표준 입력으로 받은 명령을 서버에서 실행해요
  local id cmd
  id=$(aws ec2 describe-instances --filters Name=tag:Name,Values=audivia-server Name=instance-state-name,Values=running \
    --query 'Reservations[0].Instances[0].InstanceId' --output text)
  [[ $id == i-* ]] || { echo "서버를 찾지 못했어요."; exit 1; }
  jq -Rs '{commands: split("\n")}' >/tmp/watch.json
  cmd=$(aws ssm send-command --instance-ids "$id" --document-name AWS-RunShellScript --comment "watch" \
    --parameters file:///tmp/watch.json --query Command.CommandId --output text)
  while [[ $(aws ssm list-commands --command-id "$cmd" --query 'Commands[0].Status' --output text) =~ Pending|InProgress ]]; do sleep 2; done
  aws ssm get-command-invocation --command-id "$cmd" --instance-id "$id" --query '[Status,StandardOutputContent,StandardErrorContent]' --output text
  [[ $(aws ssm get-command-invocation --command-id "$cmd" --instance-id "$id" --query Status --output text) == Success ]]
}

case ${1:-} in
install)
  on_server <<S
#!/bin/bash
set -euo pipefail
mkdir -p /opt/audivia-watch
echo $(base64 -w0 "$(dirname "$0")/watch-on-server.sh") | base64 -d >/opt/audivia-watch/watch.sh
cat >/etc/systemd/system/audivia-watch.service <<U
[Unit]
After=docker.service
[Service]
ExecStart=/bin/bash /opt/audivia-watch/watch.sh
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload
systemctl enable audivia-watch >/dev/null 2>&1
systemctl restart audivia-watch
sleep 3
systemctl is-active audivia-watch
S
  ;;
discord)
  read -rsp "디스코드 웹후크 주소를 붙여 넣고 Enter: " HOOK && echo
  [[ $HOOK =~ ^https://(discord|discordapp)\.com/api/webhooks/[0-9]+/[A-Za-z0-9_-]+$ ]] || { echo "웹후크 주소가 아니에요."; exit 1; }
  curl -fsS -m 10 -o /dev/null -H 'Content-Type: application/json' -d '{"content":"✅ 오디비아 서버 알림을 연결했어요."}' "$HOOK"
  aws ssm put-parameter --name /audivia/discord-webhook --type SecureString --overwrite --value "$HOOK" >/dev/null
  echo "넣었어요. 디스코드에 시험 알림이 왔는지 확인해요."
  ;;
remove)
  on_server <<'S'
systemctl disable --now audivia-watch
rm -rf /opt/audivia-watch /etc/systemd/system/audivia-watch.service
systemctl daemon-reload
S
  ;;
*) sed -n 2,5p "$0"; exit 1 ;;
esac
