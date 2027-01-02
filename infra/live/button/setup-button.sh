#!/bin/bash
# 디스코드에 라이브 서버 켜기·끄기 버튼을 만들어요. AWS CloudShell에서 실행해요. 버튼은 무료이고, 켠 서버의 요금만 나가요.
#   bash setup-button.sh install   설치해요. infra/live나 infra/status를 고친 뒤에는 다시 실행해야 새 서버에 들어가요.
#   bash setup-button.sh remove    버튼을 지워요. 라이브 서버는 남아서 디스크 요금이 나가요.
#   bash setup-button.sh delete-live  라이브 서버를 저장한 파일까지 지워요. 먼저 버튼으로 꺼요.
# 봇을 만드는 방법은 docs/AWS_SETUP.md에 있어요.
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
cd "$(dirname "$0")"
NAME=audivia-live-button
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT

call() { # Lambda에 일을 시키고 답을 받아요
  local failed
  failed=$(aws lambda invoke --function-name $NAME --cli-binary-format raw-in-base64-out --payload "$1" \
    --query FunctionError --output text "$T/out")
  [[ $failed == None ]] || { jq -r .errorMessage "$T/out" >&2; return 1; }
  jq -r . "$T/out"
}
settings() { # Lambda의 환경 변수를 바꾸고 적용될 때까지 기다려요
  jq -n --arg k "$KEY" --arg c "$CHANNEL" --arg s "$SUBNETS" \
    '{Variables: {PUBLIC_KEY: $k, CHANNEL: $c, SUBNETS: $s}}' >"$T/env.json"
  aws lambda update-function-configuration --function-name $NAME --environment "file://$T/env.json" >/dev/null
  aws lambda wait function-updated --function-name $NAME
}
find_live() { # 라이브 서버의 번호와 상태
  aws ec2 describe-instances --filters Name=tag:Name,Values=audivia-live Name=instance-type,Values=g4dn.xlarge \
    Name=instance-state-name,Values=pending,running,stopping,stopped --query 'Reservations[0].Instances[0].[InstanceId,State.Name]' --output text
}
template() { # 이름, 서버 종류, 이미지, 디스크 크기(GB)
  jq -n --arg t "$2" --arg i "resolve:ssm:$3" --argjson g "$4" --arg sg "$SG" --rawfile u "$T/boot" '{
    ImageId: $i, InstanceType: $t, IamInstanceProfile: {Name: "audivia-server"}, SecurityGroupIds: [$sg], UserData: $u,
    MetadataOptions: {HttpTokens: "required", HttpPutResponseHopLimit: 2, InstanceMetadataTags: "enabled"},
    InstanceInitiatedShutdownBehavior: "stop",
    BlockDeviceMappings: [{DeviceName: "/dev/xvda", Ebs: {VolumeSize: $g, VolumeType: "gp3", Encrypted: true, DeleteOnTermination: true}}]
  }' >"$T/$1.json"
  if aws ec2 describe-launch-templates --launch-template-names "$1" >/dev/null 2>&1; then
    local v
    v=$(aws ec2 create-launch-template-version --launch-template-name "$1" --launch-template-data "file://$T/$1.json" \
      --query LaunchTemplateVersion.VersionNumber --output text)
    aws ec2 modify-launch-template --launch-template-name "$1" --default-version "$v" >/dev/null
  else
    aws ec2 create-launch-template --launch-template-name "$1" --launch-template-data "file://$T/$1.json" \
      --tag-specifications 'ResourceType=launch-template,Tags=[{Key=Project,Value=audivia},{Key=Owner,Value=hyeseong}]' >/dev/null
  fi
}

case ${1:-} in
install)
  ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
  HERE=$AWS_REGION:$ACCOUNT
  OLD=$(aws lambda get-function-configuration --function-name $NAME --query Environment.Variables --output json 2>/dev/null || echo '{}')
  CHANNEL=$(jq -r '.CHANNEL // ""' <<<"$OLD") KEY=$(jq -r '.PUBLIC_KEY // ""' <<<"$OLD")
  if [[ -z $CHANNEL ]]; then
    if ! aws ssm get-parameter --name /audivia/discord-bot >/dev/null 2>&1; then
      read -rsp "디스코드 봇 토큰을 붙여 넣고 Enter (화면에 보이지 않아요): " BOT && echo
      [[ $BOT =~ ^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$ ]] || { echo "봇 토큰이 아니에요."; exit 1; }
      aws ssm put-parameter --name /audivia/discord-bot --type SecureString --value "$BOT" >/dev/null
    fi
    read -rp "버튼을 띄울 채널 ID: " CHANNEL
    [[ $CHANNEL =~ ^[0-9]{17,20}$ ]] || { echo "채널 ID가 아니에요."; exit 1; }
  fi

  # 1. 버튼이 켤 서버의 모양. 준비하는 스크립트와 파일을 함께 넣어서, 켜지면 스스로 방송을 받아요.
  BUCKET=$(aws s3api list-buckets --query "Buckets[?starts_with(Name,'audivia-media-')].Name | [0]" --output text)
  [[ $BUCKET == audivia-media-* ]] || { echo "영상 버킷을 찾지 못했어요."; exit 1; }
  SG=$(aws ec2 describe-security-groups --group-names audivia-server --query 'SecurityGroups[0].GroupId' --output text)
  SUBNETS=''
  for ZONE in 2b 2a 2c; do # DB와 메인 서버가 있는 2b부터 켜요
    SUBNETS+=,$(aws ec2 describe-subnets --filters Name=default-for-az,Values=true Name=availability-zone,Values=ap-northeast-$ZONE \
      --query 'Subnets[0].SubnetId' --output text)
  done
  SUBNETS=${SUBNETS#,}
  mkdir -p "$T"/pack/{live,status/src}
  cp ../{live.py,mpegts.py,Dockerfile,run.sh} "$T/pack/live/"
  cp ../../status/{agent.py,Dockerfile} "$T/pack/status/"
  cp ../../../backend/src/{config,db}.py "$T/pack/status/src/"
  cp off.sh say.sh "$T/pack/"
  FILES=$(tar cz -C "$T/pack" live status off.sh say.sh | base64 -w0)
  BOOT=$(<boot.sh) BOOT=${BOOT/@FILES@/$FILES}
  gzip -9 <<<"${BOOT/@BUCKET@/$BUCKET}" >"$T/boot.gz"
  (($(wc -c <"$T/boot.gz") <= 16384)) || { echo "서버에 넣을 파일이 AWS 한도(16KB)를 넘었어요."; exit 1; }
  base64 -w0 <"$T/boot.gz" >"$T/boot"
  template audivia-live-gpu g4dn.xlarge \
    /aws/service/deeplearning/ami/x86_64/base-oss-nvidia-driver-gpu-amazon-linux-2023/latest/ami-id 100

  # 이미 만든 라이브 서버에도 새 파일을 넣어요. AWS는 꺼져 있을 때만 바꿀 수 있게 해요.
  read -r LIVE STATE < <(find_live)
  if [[ $STATE == stopped ]]; then
    aws ec2 modify-instance-attribute --instance-id "$LIVE" --attribute userData --value "file://$T/boot"
  elif [[ $LIVE == i-* ]]; then
    echo "라이브 서버가 켜져 있어서 새 파일을 넣지 못했어요. 끈 뒤에 install을 다시 실행해 주세요."
  fi

  # 2. 권한. 위의 모양으로만 만들 수 있고, 메인 서버와 라이브 서버를 켜고 멈출 수만 있어요. 지울 수는 없어요.
  aws logs create-log-group --log-group-name /aws/lambda/$NAME 2>/dev/null || true
  aws logs put-retention-policy --log-group-name /aws/lambda/$NAME --retention-in-days 14
  new=
  aws iam get-role --role-name $NAME >/dev/null 2>&1 || { new=1; aws iam create-role --role-name $NAME \
    --tags Key=Project,Value=audivia Key=Owner,Value=hyeseong --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{
    "Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null; }
  LT=$(aws ec2 describe-launch-templates --launch-template-names audivia-live-gpu \
    --query 'LaunchTemplates[].LaunchTemplateId' --output json | jq -c --arg p "arn:aws:ec2:$HERE:launch-template/" 'map($p + .)')
  jq -n --argjson lt "$LT" --arg ec2 "arn:aws:ec2:$HERE" --arg here "$HERE" --arg account "$ACCOUNT" --arg name $NAME \
    --arg region "$AWS_REGION" '{Version: "2012-10-17", Statement: [
    {Effect: "Allow", Action: "ec2:RunInstances", Resource: "\($ec2):instance/*",
      Condition: {ArnEquals: {"ec2:LaunchTemplate": $lt}, StringEquals: {"ec2:InstanceType": "g4dn.xlarge"}}},
    {Effect: "Allow", Action: "ec2:RunInstances", Condition: {ArnEquals: {"ec2:LaunchTemplate": $lt}}, Resource:
      ($lt + ["arn:aws:ec2:\($region)::image/*"] + (["subnet", "security-group", "volume", "network-interface"] | map("\($ec2):\(.)/*")))},
    {Effect: "Allow", Action: "ec2:CreateTags", Resource: ["\($ec2):instance/*", "\($ec2):volume/*"],
      Condition: {StringEquals: {"ec2:CreateAction": "RunInstances"}}},
    {Effect: "Allow", Action: "ec2:CreateTags", Resource: "\($ec2):instance/*",
      Condition: {StringEquals: {"aws:ResourceTag/Name": "audivia-live"}}},
    {Effect: "Allow", Action: ["ec2:StartInstances", "ec2:StopInstances"], Resource: "\($ec2):instance/*",
      Condition: {StringEquals: {"aws:ResourceTag/Name": ["audivia-server", "audivia-live"]}}},
    {Effect: "Allow", Action: "ec2:DescribeInstances", Resource: "*"},
    {Effect: "Allow", Action: "iam:PassRole", Resource: "arn:aws:iam::\($account):role/audivia-server",
      Condition: {StringEquals: {"iam:PassedToService": "ec2.amazonaws.com"}}},
    {Effect: "Allow", Action: "ssm:GetParameters", Resource: "arn:aws:ssm:\($region)::parameter/aws/service/*"},
    {Effect: "Allow", Action: "ssm:GetParameter", Resource: ["discord-bot", "discord-status"] | map("arn:aws:ssm:\($here):parameter/audivia/\(.)")},
    {Effect: "Allow", Action: "lambda:InvokeFunction", Resource: "arn:aws:lambda:\($here):function:\($name)"},
    {Effect: "Allow", Action: ["logs:CreateLogStream", "logs:PutLogEvents"], Resource: "arn:aws:logs:\($here):log-group:/aws/lambda/\($name):*"}
  ]}' >"$T/policy.json"
  aws iam put-role-policy --role-name $NAME --policy-name button --policy-document "file://$T/policy.json"

  # 3. 버튼을 받는 Lambda
  python3 -m zipfile -c "$T/button.zip" index.mjs
  if aws lambda get-function --function-name $NAME >/dev/null 2>&1; then
    aws lambda update-function-code --function-name $NAME --zip-file "fileb://$T/button.zip" >/dev/null
  else
    [[ ! $new ]] || sleep 12 # 새 역할은 바로 쓸 수 없어요
    aws lambda create-function --function-name $NAME --runtime nodejs24.x --architectures arm64 --memory-size 512 --timeout 50 \
      --handler index.handler --role "arn:aws:iam::$ACCOUNT:role/$NAME" --zip-file "fileb://$T/button.zip" \
      --tags Project=audivia,Owner=hyeseong >/dev/null
    # 켜다가 실패했을 때 AWS가 저절로 또 켜지 않게 해요
    aws lambda put-function-event-invoke-config --function-name $NAME --maximum-retry-attempts 0 >/dev/null
  fi
  aws lambda wait function-updated --function-name $NAME
  settings
  KEY=$(call '{"setup":"key"}')
  [[ $KEY =~ ^[0-9a-f]{64}$ ]] || { echo "디스코드 봇의 공개키를 받지 못했어요."; exit 1; }
  settings

  # 4. 디스코드가 부를 주소. 누구나 부를 수 있지만, 디스코드의 서명이 없으면 거절해요.
  URL=$(aws lambda get-function-url-config --function-name $NAME --query FunctionUrl --output text 2>/dev/null ||
    aws lambda create-function-url-config --function-name $NAME --auth-type NONE --query FunctionUrl --output text)
  aws lambda add-permission --function-name $NAME --statement-id url --action lambda:InvokeFunctionUrl \
    --principal '*' --function-url-auth-type NONE >/dev/null 2>&1 || true
  aws lambda add-permission --function-name $NAME --statement-id url-invoke --action lambda:InvokeFunction \
    --principal '*' --invoked-via-function-url >/dev/null 2>&1 || true
  sleep 5
  call "$(jq -nc --arg u "$URL" '{setup: $u}')" >/dev/null
  # 현황을 봇의 웹후크로 보내게 바꿔요. 상태 기록기가 1분 안에 새 현황을 띄우고, 거기에 버튼이 붙어요.
  HOOK=$(call '{"setup":"webhook"}')
  if [[ $HOOK == https://* ]]; then
    aws ssm put-parameter --name /audivia/discord-status --type SecureString --overwrite --value "$HOOK" >/dev/null
    echo "새 현황 메시지가 나오면, 버튼이 없는 옛 현황 메시지는 지워 주세요."
  fi

  # 5. 1분마다 물어볼 때인지, 꺼질 때인지 봐요
  RULE=$(aws events put-rule --name $NAME --schedule-expression 'rate(1 minute)' --query RuleArn --output text)
  aws lambda add-permission --function-name $NAME --statement-id every-minute --action lambda:InvokeFunction \
    --principal events.amazonaws.com --source-arn "$RULE" >/dev/null 2>&1 || true
  aws events put-targets --rule $NAME --targets "Id=1,Arn=arn:aws:lambda:$HERE:function:$NAME" >/dev/null
  echo "설치했어요. 2분 안에 디스코드 현황 메시지 아래에 버튼이 나와요."
  ;;
remove)
  set +e # 설치하다 멈춰서 일부만 있어도 나머지를 지워요
  aws events remove-targets --rule $NAME --ids 1 >/dev/null
  aws events delete-rule --name $NAME
  aws lambda delete-function-url-config --function-name $NAME
  aws lambda delete-function --function-name $NAME
  aws iam delete-role-policy --role-name $NAME --policy-name button
  aws iam delete-role --role-name $NAME
  aws logs delete-log-group --log-group-name /aws/lambda/$NAME
  aws ssm delete-parameter --name /audivia/discord-bot
  aws ec2 delete-launch-template --launch-template-name audivia-live-gpu >/dev/null
  echo "지웠어요. 현황 메시지는 계속 나와요. 남은 버튼은 그 메시지를 지우면 1분 안에 버튼 없이 다시 떠요."
  ;;
delete-live)
  read -r LIVE STATE < <(find_live)
  [[ $LIVE == i-* ]] || { echo "라이브 서버가 없어요."; exit 0; }
  [[ $STATE == stopped ]] || { echo "라이브 서버가 켜져 있거나 꺼지는 중이에요. 디스코드에서 끄고, 다 꺼진 뒤에 다시 실행해 주세요."; exit 1; }
  aws ec2 terminate-instances --instance-ids "$LIVE" >/dev/null
  aws ec2 wait instance-terminated --instance-ids "$LIVE"
  echo "지웠어요. 디스크도 함께 없어져요. 버튼으로 켜면 새로 만들어요."
  ;;
*) sed -n 3,5p "$(basename "$0")"; exit 1 ;;
esac
