#!/bin/bash
# 메인 서버와 (켜져 있으면) 라이브 서버에 방송 받기를 올려요. AWS CloudShell에서 실행해요.
#   bash setup-live.sh <송출할 컴퓨터의 IP>      누구나 송출하게 하려면 0.0.0.0/0을 적어요. 송출 키가 있어야 받아요.
# 송출 키를 확인하는 API(/live-hooks)를 먼저 배포해야 해요. API="" bash setup-live.sh <IP>는 비밀번호 하나로 시험하는 옛 방식이에요.
# 새 서버를 만들지 않아서 고정 요금은 없어요. 방송 1개에 1시간 약 $0.03(S3 요청)이 들어요.
# 라이브 서버는 디스코드 버튼으로 켜요. 없으면 메인 서버 혼자 방송을 내보내요.
# 다시 실행해도 괜찮아요. 되돌리기: 서버에서 docker rm -f live-in live-up, 보안 그룹에서 1935 규칙 삭제.
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
IP=${1:?송출할 컴퓨터의 IP를 적어 주세요}
[[ $IP == */* ]] || IP=$IP/32
[[ $IP != */0 || ${API-on} ]] || { echo "비밀번호 하나로 시험할 때는 모두에게 열 수 없어요."; exit 1; }
BUCKET=$(aws s3api list-buckets --query "Buckets[?starts_with(Name,'audivia-media-')].Name | [0]" --output text)
[[ $BUCKET == audivia-media-* ]] || { echo "영상 버킷을 찾지 못했어요."; exit 1; }
cd "$(dirname "$0")"

# 1. hls/live/는 7일 뒤 지워요. 이 명령은 규칙 전체를 바꾸기 때문에, 있던 규칙에 더해서 저장해요.
OLD=$(aws s3api get-bucket-lifecycle-configuration --bucket $BUCKET --query Rules --output json 2>/dev/null || echo '[]')
NEW=$(jq -c '{Rules: (map(select(.ID != "live-7days")) + [{ID: "live-7days", Status: "Enabled",
  Filter: {Prefix: "hls/live/"}, Expiration: {Days: 7}}])}' <<<"$OLD")
aws s3api put-bucket-lifecycle-configuration --bucket $BUCKET --lifecycle-configuration "$NEW" >/dev/null

# 2. 서버는 hls/live/에서만 읽고 쓸 수 있어요. 모아 둔 영상은 건드리지 못해요.
aws iam put-role-policy --role-name audivia-server --policy-name live-upload --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
{\"Effect\":\"Allow\",\"Action\":[\"s3:PutObject\",\"s3:GetObject\"],\"Resource\":\"arn:aws:s3:::$BUCKET/hls/live/*\"},
{\"Effect\":\"Allow\",\"Action\":\"s3:ListBucket\",\"Resource\":\"arn:aws:s3:::$BUCKET\",\"Condition\":{\"StringLike\":{\"s3:prefix\":\"hls/live/*\"}}}]}"

# 3. 시험용 송출 비밀번호. 처음 한 번만 만들고 화면에는 보여 주지 않아요.
aws ssm get-parameter --name /audivia/live-pass >/dev/null 2>&1 ||
  aws ssm put-parameter --name /audivia/live-pass --type SecureString --value "$(openssl rand -hex 16)" >/dev/null

# 4. 1935번은 적어 준 IP에서만 들어올 수 있어요.
SG=$(aws ec2 describe-security-groups --group-names audivia-server --query 'SecurityGroups[0].GroupId' --output text)
aws ec2 authorize-security-group-ingress --group-id "$SG" \
  --ip-permissions "IpProtocol=tcp,FromPort=1935,ToPort=1935,IpRanges=[{CidrIp=$IP,Description=OBS}]" >/dev/null 2>&1 ||
  aws ec2 describe-security-groups --group-ids "$SG" --query 'SecurityGroups[0].IpPermissions[].IpRanges[].CidrIp' --output text | grep -qwF "$IP"

# 5. 서버마다 켜요. 라이브 서버는 바로 올리고, 메인 서버는 3초 기다렸다가 빈 번호만 채워요.
FILES=$(tar cz live.py mpegts.py Dockerfile run.sh | base64 -w0)
deploy() { # 이름, 기다리는 시간
  local id cmd
  id=$(aws ec2 describe-instances --filters Name=tag:Name,Values="$1" Name=instance-state-name,Values=running \
    --query 'Reservations[0].Instances[0].InstanceId' --output text)
  [[ $id == i-* ]] || { echo "$1: 꺼져 있어서 건너뛰어요."; return 0; }
  jq -n --arg f "$FILES" --arg b "$BUCKET" --arg d "${DELAY:-20}" --arg ad "${AD_DELAY:-}" --arg w "$2" --arg a "${API-https://audivia.cloud/api/v1}" '{commands: ["set -eu", "export HOME=/root",
    "cloud-init status --wait >/dev/null || true", "mkdir -p /opt/audivia-live && cd /opt/audivia-live", "echo \($f) | base64 -d | tar xz",
    "export BUCKET=\($b) DELAY=\($d) AD_DELAY=\($ad) WAIT=\($w) API=\($a|@sh)",
    "export LIVE_PASS=$(aws ssm get-parameter --region ap-northeast-2 --name /audivia/live-pass --with-decryption --query Parameter.Value --output text)",
    "bash run.sh", "sleep 4", "docker ps --format \"{{.Names}} {{.Status}}\"", "docker logs live-up 2>&1 | tail -3"]}' >"/tmp/$1.json"
  cmd=$(aws ssm send-command --instance-ids "$id" --document-name AWS-RunShellScript --parameters "file:///tmp/$1.json" \
    --query Command.CommandId --output text)
  # 새 서버는 Docker부터 설치해서 aws ssm wait의 한도(100초)를 넘어요.
  while [[ $(aws ssm list-commands --command-id "$cmd" --query 'Commands[0].Status' --output text) =~ Pending|InProgress ]]; do sleep 3; done
  aws ssm get-command-invocation --command-id "$cmd" --instance-id "$id" \
    --query '[Status,StandardOutputContent,StandardErrorContent]' --output text | sed "s/^/$1: /"
}
deploy audivia-server 3 &
deploy audivia-live 0 &
wait
