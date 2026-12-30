#!/bin/bash
# 서버 밖에서 1분마다 사이트를 확인하는 Lambda(check.py)를 설치해요. AWS CloudShell에서 실행해요. 무료 사용량 안이에요.
#   bash setup-outside.sh install   설치하고 켜요. 고친 뒤 다시 실행해도 괜찮아요.
#   bash setup-outside.sh test      디스코드에 맨션이 붙은 시험 알림을 보내요.
#   bash setup-outside.sh remove    끄고 지워요.
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
export MSYS_NO_PATHCONV=1 # 윈도우 Git Bash에서도 돌아가게
cd "$(dirname "$0")"
NAME=audivia-outside

case ${1:-} in
install)
  ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
  SSM=arn:aws:ssm:$AWS_REGION:$ACCOUNT:parameter/audivia
  LOG=arn:aws:logs:$AWS_REGION:$ACCOUNT:log-group:/aws/lambda/$NAME
  aws ssm put-parameter --name /audivia/outside-state --type String --overwrite --value up >/dev/null
  aws logs create-log-group --log-group-name /aws/lambda/$NAME 2>/dev/null || true
  aws logs put-retention-policy --log-group-name /aws/lambda/$NAME --retention-in-days 14
  # 웹후크 주소를 읽고, 마지막 상태를 적는 것만 할 수 있어요
  new=
  aws iam get-role --role-name $NAME >/dev/null 2>&1 || { new=1; aws iam create-role --role-name $NAME \
    --tags Key=Project,Value=audivia Key=Owner,Value=hyeseong --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{
    "Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null; }
  aws iam put-role-policy --role-name $NAME --policy-name outside --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
{\"Effect\":\"Allow\",\"Action\":\"ssm:GetParameters\",\"Resource\":[\"$SSM/discord-webhook\",\"$SSM/discord-status\",\"$SSM/outside-state\"]},
{\"Effect\":\"Allow\",\"Action\":\"ssm:PutParameter\",\"Resource\":\"$SSM/outside-state\"},
{\"Effect\":\"Allow\",\"Action\":[\"logs:CreateLogStream\",\"logs:PutLogEvents\"],\"Resource\":\"$LOG:*\"}]}"
  python3 -m zipfile -c outside.zip check.py
  trap 'rm -f outside.zip' EXIT
  if aws lambda get-function --function-name $NAME >/dev/null 2>&1; then
    aws lambda update-function-code --function-name $NAME --zip-file fileb://outside.zip >/dev/null
  else
    [[ ! $new ]] || sleep 12 # 새 역할은 바로 쓸 수 없어요
    aws lambda create-function --function-name $NAME --runtime python3.13 --architectures arm64 --memory-size 128 \
      --timeout 55 --handler check.handler --role "arn:aws:iam::$ACCOUNT:role/$NAME" --zip-file fileb://outside.zip \
      --tags Project=audivia,Owner=hyeseong >/dev/null
  fi
  aws lambda wait function-updated --function-name $NAME
  # 실패하면 1분 뒤에 다시 부르니, AWS가 따로 다시 부르지 않게 해요
  aws lambda put-function-event-invoke-config --function-name $NAME --maximum-retry-attempts 0 >/dev/null
  RULE=$(aws events put-rule --name $NAME --schedule-expression 'rate(1 minute)' --query RuleArn --output text)
  aws lambda add-permission --function-name $NAME --statement-id every-minute --action lambda:InvokeFunction \
    --principal events.amazonaws.com --source-arn "$RULE" >/dev/null 2>&1 || true
  aws events put-targets --rule $NAME --targets "Id=1,Arn=arn:aws:lambda:$AWS_REGION:$ACCOUNT:function:$NAME" >/dev/null
  echo "켰어요. 시험 알림: bash setup-outside.sh test"
  ;;
test)
  aws lambda invoke --function-name $NAME --cli-binary-format raw-in-base64-out --payload '{"test":true}' /dev/stdout
  ;;
remove)
  aws events remove-targets --rule $NAME --ids 1 >/dev/null
  aws events delete-rule --name $NAME
  aws lambda delete-function --function-name $NAME
  aws iam delete-role-policy --role-name $NAME --policy-name outside
  aws iam delete-role --role-name $NAME
  aws logs delete-log-group --log-group-name /aws/lambda/$NAME
  aws ssm delete-parameter --name /audivia/outside-state
  ;;
*) sed -n 3,5p "$0"; exit 1 ;;
esac
