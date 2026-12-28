#!/bin/bash
# DB(RDS)를 만드는 명령이에요. 2026-12-22에 AWS CloudShell(서울)에서 한 번 실행했어요.
# 한 달에 약 $21가 들어요. 이미 있으면 첫 명령에서 멈춰요.
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2
TAGS='Key=Project,Value=audivia Key=Owner,Value=hyeseong'

VPC=$(aws ec2 describe-vpcs --filters Name=is-default,Values=true --query 'Vpcs[0].VpcId' --output text)
SUBNETS=$(aws ec2 describe-subnets --filters Name=vpc-id,Values="$VPC" --query 'Subnets[].SubnetId' --output text)

# DB에는 audivia-server 보안 그룹을 단 서버만 들어갈 수 있어요.
SERVER=$(aws ec2 create-security-group --group-name audivia-server --description "Audivia main server" \
  --vpc-id "$VPC" --query GroupId --output text)
DB=$(aws ec2 create-security-group --group-name audivia-db --description "Audivia DB, only from audivia-server" \
  --vpc-id "$VPC" --query GroupId --output text)
aws ec2 create-tags --resources "$SERVER" "$DB" --tags $TAGS
aws ec2 authorize-security-group-ingress --group-id "$DB" --protocol tcp --port 5432 --source-group "$SERVER"

aws rds create-db-subnet-group --db-subnet-group-name audivia --db-subnet-group-description "Audivia DB" \
  --subnet-ids $SUBNETS --tags $TAGS

# 비밀번호는 AWS가 만들어 Secrets Manager에 보관해요.
aws rds create-db-instance --db-instance-identifier audivia-db --db-name audivia \
  --engine postgres --engine-version 17.12 \
  --engine-lifecycle-support open-source-rds-extended-support-disabled \
  --db-instance-class db.t4g.micro --no-multi-az \
  --storage-type gp3 --allocated-storage 20 --max-allocated-storage 50 --storage-encrypted \
  --master-username audivia_admin --manage-master-user-password \
  --db-subnet-group-name audivia --vpc-security-group-ids "$DB" --no-publicly-accessible \
  --backup-retention-period 7 --preferred-backup-window 19:00-19:30 \
  --preferred-maintenance-window sun:19:30-sun:20:00 \
  --copy-tags-to-snapshot --deletion-protection --tags $TAGS
