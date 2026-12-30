#!/bin/bash
# 버튼으로 켠 라이브 서버 안에서 1분마다 꺼질 시각(OffAt 태그)을 봐요. boot.sh가 켜요.
# 평소에는 Lambda가 먼저 꺼요. Lambda가 고장 나도 요금이 계속 나가지 않게 5분 더 기다렸다가 스스로 꺼져요.
META=http://169.254.169.254/latest
off=$(($(date +%s) + 14400)) # 태그를 한 번도 읽지 못하면 4시간 뒤
while sleep 60; do
  key=$(curl -fsS -m 5 -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' $META/api/token)
  tag=$(curl -fsS -m 5 -H "X-aws-ec2-metadata-token: $key" $META/meta-data/tags/instance/OffAt)
  [[ $tag =~ ^[0-9]+$ ]] && off=$tag
  (($(date +%s) >= off + 300)) && shutdown -h now
done
