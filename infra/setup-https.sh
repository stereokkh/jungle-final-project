#!/bin/bash
# CloudFront와 메인 서버 사이를 HTTPS로 바꿔요. AWS CloudShell에서 실행해요. 추가 비용은 없어요.
#   bash setup-https.sh server   인증서와 443번을 준비해요. 지금 서비스는 바뀌지 않아요.
#   bash setup-https.sh switch   CloudFront를 443번으로 바꿔요. 응답이 없으면 스스로 되돌려요.
#   bash setup-https.sh close    잘 되는 것을 확인한 뒤 80번 문을 닫아요.
# 다시 실행해도 괜찮아요.
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
NAME=origin.audivia.cloud DIST=E30ZLUSHDV0KOB SITE=https://audivia.cloud

server() {
  local id ip vpc main sg cf zone cmd
  read -r id ip vpc < <(aws ec2 describe-instances --filters Name=tag:Name,Values=audivia-server Name=instance-state-name,Values=running \
    --query 'Reservations[0].Instances[0].[InstanceId,PublicIpAddress,VpcId]' --output text)
  [[ $id == i-* ]] || { echo "서버를 찾지 못했어요."; exit 1; }
  zone=$(aws route53 list-hosted-zones-by-name --dns-name audivia.cloud --query "HostedZones[?Name=='audivia.cloud.'].Id | [0]" --output text)
  zone=${zone#/hostedzone/}

  echo "1. $NAME 주소를 서버에 연결"
  aws route53 change-resource-record-sets --hosted-zone-id "$zone" --change-batch "{\"Changes\":[{\"Action\":\"UPSERT\",
\"ResourceRecordSet\":{\"Name\":\"$NAME\",\"Type\":\"A\",\"TTL\":300,\"ResourceRecords\":[{\"Value\":\"$ip\"}]}}]}" >/dev/null

  echo "2. 서버가 인증서 확인용 레코드 하나만 고칠 수 있게 허용"
  aws iam put-role-policy --role-name audivia-server --policy-name https-cert --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
{\"Effect\":\"Allow\",\"Action\":[\"route53:ListHostedZones\",\"route53:GetChange\"],\"Resource\":\"*\"},
{\"Effect\":\"Allow\",\"Action\":\"route53:ChangeResourceRecordSets\",\"Resource\":\"arn:aws:route53:::hostedzone/$zone\",
\"Condition\":{\"ForAllValues:StringEquals\":{\"route53:ChangeResourceRecordSetsNormalizedRecordNames\":[\"_acme-challenge.$NAME\"],
\"route53:ChangeResourceRecordSetsRecordTypes\":[\"TXT\"]}}}]}"

  echo "3. 443번을 CloudFront에만 열기"
  # CloudFront 목록은 규칙 55개로 계산돼요. 한 그룹의 한도가 60개라 80번이 있는 그룹에 더하지 못해서 따로 만들어요.
  sg=$(aws ec2 describe-security-groups --filters Name=group-name,Values=audivia-https Name=vpc-id,Values="$vpc" --query 'SecurityGroups[0].GroupId' --output text)
  if [[ $sg != sg-* ]]; then
    sg=$(aws ec2 create-security-group --group-name audivia-https --description "HTTPS from CloudFront" --vpc-id "$vpc" \
      --tag-specifications 'ResourceType=security-group,Tags=[{Key=Project,Value=audivia},{Key=Owner,Value=hyeseong}]' --query GroupId --output text)
    cf=$(aws ec2 describe-managed-prefix-lists --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing \
      --query 'PrefixLists[0].PrefixListId' --output text)
    aws ec2 authorize-security-group-ingress --group-id "$sg" \
      --ip-permissions "IpProtocol=tcp,FromPort=443,ToPort=443,PrefixListIds=[{PrefixListId=$cf,Description=CloudFront}]" >/dev/null
  fi
  main=$(aws ec2 describe-instances --instance-ids "$id" --query 'Reservations[0].Instances[0].SecurityGroups[].GroupId' --output text)
  # 이 명령은 그룹 목록 전체를 바꿔서, 있던 그룹도 함께 적어요.
  # shellcheck disable=SC2086
  [[ $main == *$sg* ]] || aws ec2 modify-instance-attribute --instance-id "$id" --groups $main "$sg"

  echo "4. 인증서를 받고 443번 켜기"
  sleep 15 # 권한이 퍼지는 시간
  jq -n --rawfile s "$(dirname "$0")/https-on-server.sh" --arg n "$NAME" \
    '{commands: (["#!/bin/bash", "export NAME=\($n)"] + ($s | split("\n")))}' >/tmp/https.json
  cmd=$(aws ssm send-command --instance-ids "$id" --document-name AWS-RunShellScript --comment "https" \
    --parameters file:///tmp/https.json --query Command.CommandId --output text)
  while [[ $(aws ssm list-commands --command-id "$cmd" --query 'Commands[0].Status' --output text) =~ Pending|InProgress ]]; do sleep 3; done
  aws ssm get-command-invocation --command-id "$cmd" --instance-id "$id" --query '[Status,StandardOutputContent,StandardErrorContent]' --output text
  [[ $(aws ssm get-command-invocation --command-id "$cmd" --instance-id "$id" --query Status --output text) == Success ]]
}

put_config() { # 설정 파일을 CloudFront에 넣고 다 퍼질 때까지 기다려요
  aws cloudfront update-distribution --id $DIST --distribution-config "file://$1" \
    --if-match "$(aws cloudfront get-distribution-config --id $DIST --query ETag --output text)" >/dev/null
  aws cloudfront wait distribution-deployed --id $DIST
}

healthy() { # 10번 모두 응답해야 해요
  for _ in $(seq 10); do curl -fsS -m 10 -o /dev/null "$SITE/api/v1/health" || return 1; done
}

switch() {
  local old
  old=~/cf-before-https-$(date +%m%d-%H%M%S).json
  aws cloudfront get-distribution-config --id $DIST --query DistributionConfig --output json >"$old"
  jq --arg n "$NAME" '(.Origins.Items[] | select(.Id == "api")) |= (.DomainName = $n
    | .CustomOriginConfig.OriginProtocolPolicy = "https-only"
    | .CustomOriginConfig.OriginSslProtocols = {Quantity: 1, Items: ["TLSv1.2"]})' "$old" >/tmp/cf-https.json
  echo "CloudFront를 바꾸는 중이에요. 바꾸기 전 설정: $old"
  put_config /tmp/cf-https.json
  if healthy; then echo "바꿨어요. $SITE 가 HTTPS로 서버와 통신해요."; return; fi
  echo "응답이 없어서 되돌려요."
  put_config "$old"
  healthy && echo "되돌렸어요."
  exit 1
}

close() {
  local policy cf
  policy=$(aws cloudfront get-distribution-config --id $DIST \
    --query "DistributionConfig.Origins.Items[?Id=='api'].CustomOriginConfig.OriginProtocolPolicy | [0]" --output text)
  [[ $policy == https-only ]] || { echo "CloudFront가 아직 80번을 써요. switch부터 해요."; exit 1; }
  healthy
  cf=$(aws ec2 describe-managed-prefix-lists --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing \
    --query 'PrefixLists[0].PrefixListId' --output text)
  aws ec2 revoke-security-group-ingress --group-name audivia-server \
    --ip-permissions "IpProtocol=tcp,FromPort=80,ToPort=80,PrefixListIds=[{PrefixListId=$cf}]" >/dev/null
  healthy && echo "80번을 닫았어요."
}

case ${1:-} in
  server | switch | close) "$1" ;;
  *) sed -n '2,6p' "$0"; exit 1 ;;
esac
