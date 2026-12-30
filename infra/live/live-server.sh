#!/bin/bash
# 라이브 서버를 켜고 지우는 명령이에요. AWS CloudShell에서 실행해요.
#   bash live-server.sh on <송출할 컴퓨터의 IP>    만들고 방송 받기까지 켜요. 1시간에 약 $0.03이에요.
#   bash live-server.sh off                        on으로 켠 서버를 지워요. 남는 요금은 없어요.
#   bash live-server.sh delete-button              디스코드 버튼의 GPU 서버를 저장한 파일까지 지워요. 먼저 버튼으로 꺼요.
# GPU가 필요하면 앞에 TYPE=g4dn.xlarge를 붙여요. 1시간에 약 $0.66이에요.
# on으로 켠 서버는 지우는 것을 잊어도 켠 지 4시간이 지나면 스스로 지워져요.
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
# 버튼은 시작 템플릿으로 서버를 만들어서 AWS가 이 태그를 붙여요. on으로 켠 서버에는 없어요.
BUTTON="Tags[?Key=='aws:ec2launchtemplate:id']"
find_live() { # 고르는 조건, 상태
  aws ec2 describe-instances --filters Name=tag:Name,Values=audivia-live Name=instance-state-name,Values="$2" \
    --query "Reservations[].Instances[] | [?$1].InstanceId" --output text
}

if [[ ${1:-} == off || ${1:-} == delete-button ]]; then
  if [[ $1 == off ]]; then
    IDS=$(find_live "!($BUTTON)" pending,running,stopping,stopped)
    [[ -n $IDS ]] || { echo "on으로 켠 라이브 서버가 없어요. 버튼으로 켠 서버는 디스코드에서 꺼요."; exit 0; }
  else
    IDS=$(find_live "$BUTTON" stopped)
    [[ -n $IDS ]] || { echo "꺼져 있는 버튼 서버가 없어요. 켜져 있으면 디스코드에서 끄고, 다 꺼진 뒤에 다시 실행해 주세요."; exit 1; }
  fi
  aws ec2 terminate-instances --instance-ids $IDS --query 'TerminatingInstances[].CurrentState.Name' --output text
  aws ec2 wait instance-terminated --instance-ids $IDS
  echo "지웠어요. 디스크와 IP도 함께 없어져요."
  exit 0
fi
[[ ${1:-} == on && -n ${2:-} ]] || { sed -n 2,7p "$0"; exit 1; }
[[ -z $(find_live "!($BUTTON)" pending,running,stopping,stopped) ]] || { echo "라이브 서버가 이미 있어요."; exit 1; }
# 꺼 둔 버튼 서버는 괜찮아요. GPU 자리가 없을 때 싼 서버를 대신 켤 수 있어야 해요.
[[ -z $(find_live "$BUTTON" pending,running) ]] || { echo "디스코드 버튼으로 켠 라이브 서버가 이미 켜져 있어요."; exit 1; }

TYPE=${TYPE:-t3.small}
if [[ $TYPE == t3.* ]]; then
  IMAGE=/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 GB=8
  MORE=(--credit-specification CpuCredits=standard)
else # NVIDIA 드라이버가 들어 있는 AWS 이미지예요. 디스크는 이미지 크기(75GB)보다 작을 수 없어요.
  IMAGE=/aws/service/deeplearning/ami/x86_64/base-oss-nvidia-driver-gpu-amazon-linux-2023/latest/ami-id GB=75 MORE=()
fi
# shortcut: 메인 서버의 역할과 보안 그룹을 같이 써요. 라이브 서버에만 줄 권한이 생기면 나눠요.
SG=$(aws ec2 describe-security-groups --group-names audivia-server --query 'SecurityGroups[0].GroupId' --output text)
AMI=$(aws ssm get-parameter --name $IMAGE --query Parameter.Value --output text)
SPEC='{Key=Project,Value=audivia},{Key=Owner,Value=hyeseong},{Key=Name,Value=audivia-live}'
# 서버가 꺼지면 지워지게(terminate) 하고, 켜질 때마다 4시간 뒤 꺼지도록 예약해요.
cat >/tmp/live-boot.sh <<'B'
#!/bin/bash
OFF=/var/lib/cloud/scripts/per-boot/off.sh
printf '#!/bin/bash\nshutdown -h +240\n' >$OFF && chmod +x $OFF && $OFF
command -v docker || dnf install -y docker
systemctl enable --now docker
B
# DB와 메인 서버가 있는 2b부터 켜요. 그 구역에 남은 서버가 없으면 다른 구역에서 켜요.
for ZONE in 2b 2a 2c; do
  SUBNET=$(aws ec2 describe-subnets --filters Name=default-for-az,Values=true Name=availability-zone,Values=ap-northeast-$ZONE \
    --query 'Subnets[0].SubnetId' --output text)
  ID=$(aws ec2 run-instances --image-id "$AMI" --instance-type "$TYPE" --subnet-id "$SUBNET" --security-group-ids "$SG" \
    --iam-instance-profile Name=audivia-server "${MORE[@]}" \
    --metadata-options HttpTokens=required,HttpPutResponseHopLimit=2 --instance-initiated-shutdown-behavior terminate \
    --block-device-mappings "DeviceName=/dev/xvda,Ebs={VolumeSize=$GB,VolumeType=gp3,Encrypted=true,DeleteOnTermination=true}" \
    --user-data file:///tmp/live-boot.sh \
    --tag-specifications "ResourceType=instance,Tags=[$SPEC]" "ResourceType=volume,Tags=[$SPEC]" \
    --query 'Instances[0].InstanceId' --output text) && break
done
[[ $ID == i-* ]] || { echo "라이브 서버를 켜지 못했어요. 방송은 메인 서버 혼자 받을 수 있어요."; exit 1; }
echo "켰어요: $TYPE, ap-northeast-$ZONE. 방송 받기를 올리고 있어요."
aws ec2 wait instance-running --instance-ids "$ID"
until [[ $(aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$ID" \
  --query 'InstanceInformationList[0].PingStatus' --output text) == Online ]]; do sleep 3; done
bash "$(dirname "$0")/setup-live.sh" "$2"
echo "라이브 서버 주소: $(aws ec2 describe-instances --instance-ids "$ID" --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)"
# 현황 화면과 디스코드에 라이브 서버가 보이게 해요. 실패해도 방송은 돼요.
bash "$(dirname "$0")/../status/setup-status.sh" install || echo "상태 기록기를 켜지 못했어요."
