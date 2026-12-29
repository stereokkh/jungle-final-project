#!/bin/bash
# 서버 컴퓨터가 꺼지면 디스코드로 알리는 알람을 AWS에 만들어요. AWS CloudShell에서 실행해요. 한 달에 $0.10 이하예요.
#   bash setup-down.sh install   만들어요. 고친 뒤나 서버를 새로 만든 뒤 다시 실행해도 괜찮아요.
#   bash setup-down.sh test      서버는 그대로 두고 알람만 울려 봐요. 디스코드에 🔴와 🟢가 한 번씩 와요.
#   bash setup-down.sh remove    모두 지워요.
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
NAME=audivia-server-down

case ${1:-} in
install)
  ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
  ID=$(aws ec2 describe-instances --filters Name=tag:Name,Values=audivia-server Name=instance-state-name,Values=running \
    --query 'Reservations[0].Instances[0].InstanceId' --output text)
  [[ $ID == i-* ]] || { echo "켜져 있는 서버를 찾지 못했어요."; exit 1; }

  # 1. 역할: 웹후크 주소를 읽고 기록을 남기는 것만 할 수 있어요.
  if ! aws iam get-role --role-name $NAME >/dev/null 2>&1; then
    aws iam create-role --role-name $NAME --tags Key=Project,Value=audivia Key=Owner,Value=hyeseong --assume-role-policy-document \
      '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
    aws iam wait role-exists --role-name $NAME
    sleep 15 # 역할이 퍼지는 시간
  fi
  aws iam attach-role-policy --role-name $NAME --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  aws iam put-role-policy --role-name $NAME --policy-name webhook --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
{\"Effect\":\"Allow\",\"Action\":\"ssm:GetParameter\",\"Resource\":\"arn:aws:ssm:$AWS_REGION:$ACCOUNT:parameter/audivia/discord-webhook\"}]}"

  # 2. 디스코드로 보내는 Lambda
  rm -f /tmp/down.zip
  (cd "$(dirname "$0")" && python3 -m zipfile -c /tmp/down.zip down_alarm.py)
  if aws lambda get-function --function-name $NAME >/dev/null 2>&1; then
    aws lambda update-function-code --function-name $NAME --zip-file fileb:///tmp/down.zip >/dev/null
  else
    aws lambda create-function --function-name $NAME --runtime python3.13 --architectures arm64 --timeout 20 \
      --handler down_alarm.handler --role "arn:aws:iam::$ACCOUNT:role/$NAME" --zip-file fileb:///tmp/down.zip \
      --tags Project=audivia,Owner=hyeseong >/dev/null
  fi
  aws lambda wait function-updated-v2 --function-name $NAME
  FN=arn:aws:lambda:$AWS_REGION:$ACCOUNT:function:$NAME
  aws lambda remove-permission --function-name $NAME --statement-id alarm >/dev/null 2>&1 || true
  aws lambda add-permission --function-name $NAME --statement-id alarm --action lambda:InvokeFunction \
    --principal lambda.alarms.cloudwatch.amazonaws.com --source-account "$ACCOUNT" \
    --source-arn "arn:aws:cloudwatch:$AWS_REGION:$ACCOUNT:alarm:$NAME" >/dev/null

  # 3. 알람. AWS가 1분마다 서버를 확인한 값(무료)을 봐요. 꺼진 서버는 값이 없어서, 값이 없는 것도 고장으로 봐요.
  aws cloudwatch put-metric-alarm --alarm-name $NAME --namespace AWS/EC2 --metric-name StatusCheckFailed \
    --dimensions "Name=InstanceId,Value=$ID" --statistic Maximum --period 60 --evaluation-periods 2 \
    --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data breaching \
    --alarm-actions "$FN" --ok-actions "$FN" --tags Key=Project,Value=audivia Key=Owner,Value=hyeseong
  echo "만들었어요. 처음 만들었으면 몇 분 안에 디스코드에 🟢가 한 번 와요."
  ;;
test)
  aws cloudwatch set-alarm-state --alarm-name $NAME --state-value ALARM --state-reason "test"
  echo "디스코드에 🔴가 오고, 몇 분 안에 🟢가 와야 해요."
  ;;
remove)
  set +e # 설치하다 멈춰서 일부만 있어도 나머지를 지워요
  aws cloudwatch delete-alarms --alarm-names $NAME
  aws lambda delete-function --function-name $NAME
  aws logs delete-log-group --log-group-name /aws/lambda/$NAME 2>/dev/null || true
  aws iam delete-role-policy --role-name $NAME --policy-name webhook
  aws iam detach-role-policy --role-name $NAME --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  aws iam delete-role --role-name $NAME
  if aws iam get-role --role-name $NAME >/dev/null 2>&1; then echo "다 지우지 못했어요. 위의 오류를 봐요."; exit 1; fi
  echo "지웠어요."
  ;;
*) sed -n 3,5p "$0"; exit 1 ;;
esac
