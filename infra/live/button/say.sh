#!/bin/bash
# bash say.sh "할 말" — 이 서버를 켠 사람에게 DM을 보내요. 버튼으로 켠 라이브 서버 안에서 boot.sh가 불러요.
set -euo pipefail
export AWS_DEFAULT_REGION=ap-northeast-2
META=http://169.254.169.254/latest DISCORD=https://discord.com/api/v10
key=$(curl -fsS -m 5 -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' $META/api/token)
meta() { curl -fsS -m 5 -H "X-aws-ec2-metadata-token: $key" "$META/meta-data/$1"; }
who=$(meta tags/instance/StartedBy)
[[ $(meta instance-type) == t3.* ]] && name='일반 서버' || name='GPU 서버'
bot=$(aws ssm get-parameter --name /audivia/discord-bot --with-decryption --query Parameter.Value --output text)
api() { # 주소, 보낼 내용. 토큰이 프로세스 목록에 보이지 않게 표준 입력으로 줘요.
  curl -fsS -m 10 --retry 2 -K - -H 'Content-Type: application/json' -A 'DiscordBot (https://audivia.cloud, 1.0)' \
    -d "$2" "$DISCORD$1" <<<"header = \"Authorization: Bot $bot\""
}
room=$(api /users/@me/channels "{\"recipient_id\":\"$who\"}" | python3 -c 'import json, sys; print(json.load(sys.stdin)["id"])')
api "/channels/$room/messages" "{\"content\":\"<@$who> $name: $1\",\"allowed_mentions\":{\"users\":[\"$who\"]}}" >/dev/null
