#!/bin/bash
# 버튼으로 켠 라이브 서버가 켜질 때마다 스스로 준비해요. setup-button.sh가 파일과 버킷 이름을 채워 넣어요.
set -euo pipefail
export HOME=/root AWS_DEFAULT_REGION=ap-northeast-2
mkdir -p /opt/audivia && cd /opt/audivia
base64 -d <<<'@FILES@' | tar xz
# AWS는 이 스크립트를 처음 한 번만 실행해요. 껐다 켤 때도 최신 것을 받아 다시 실행하게 해 둬요.
cat >/var/lib/cloud/scripts/per-boot/audivia.sh <<'B'
#!/bin/bash
META=http://169.254.169.254/latest
key=$(curl -fsS --retry 5 -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' $META/api/token)
curl -fsS --retry 5 -H "X-aws-ec2-metadata-token: $key" $META/user-data | gunzip >/run/audivia-boot.sh && bash /run/audivia-boot.sh
B
chmod +x /var/lib/cloud/scripts/per-boot/audivia.sh
# 꺼지는 장치를 가장 먼저 켜요. 뒤에서 실패해도 요금이 계속 나가지 않아요.
printf '[Service]\nExecStart=/bin/bash /opt/audivia/off.sh\nRestart=always\n[Install]\nWantedBy=multi-user.target\n' \
  >/etc/systemd/system/audivia-off.service
systemctl daemon-reload && systemctl enable audivia-off && systemctl restart audivia-off
trap 'bash say.sh "⚠️ 방송 준비에 실패했어요. 끄고 다시 켜 주세요." || true' ERR
command -v docker || dnf install -y docker
systemctl enable --now docker
LIVE_PASS=$(aws ssm get-parameter --name /audivia/live-pass --with-decryption --query Parameter.Value --output text)
export LIVE_PASS BUCKET=@BUCKET@ DELAY=20 WAIT=0
bash live/run.sh
docker build -q -t audivia-status status
docker rm -f status >/dev/null 2>&1 || true
docker run -d --name status --restart unless-stopped --network host --memory 250m -v live-rec:/rec:ro \
  -e SERVER=live --log-opt max-size=1m audivia-status
# 방송을 받을 수 있게 되면 켠 사람에게 알려요
timeout 90 bash -c 'until docker logs live-up 2>&1 | grep -q 준비됨 && ss -ltn | grep -q :1935; do sleep 2; done'
bash say.sh '✅ 방송을 받을 준비가 됐습니다. 이제 방송을 시작해도 돼요.' || true
