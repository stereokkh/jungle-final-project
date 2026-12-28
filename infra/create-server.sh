#!/bin/bash
# 메인 서버와 배포에 필요한 것을 만드는 명령이에요. AWS CloudShell에서 한 번만 실행해요.
# 한 달에 약 $39가 들어요(EC2 t4g.medium, 디스크 50GB, 고정 IP). 이미 있으면 첫 명령에서 멈춰요.
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
TAGS='Key=Project,Value=audivia Key=Owner,Value=hyeseong'
SPEC='{Key=Project,Value=audivia},{Key=Owner,Value=hyeseong},{Key=Name,Value=audivia-server}'
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=audivia-web-$(openssl rand -hex 4)

# 1. Docker 이미지 보관함. 최근 10개만 남겨요.
aws ecr create-repository --repository-name audivia-api --image-scanning-configuration scanOnPush=true --tags $TAGS >/dev/null
aws ecr put-lifecycle-policy --repository-name audivia-api --lifecycle-policy-text \
  '{"rules":[{"rulePriority":1,"selection":{"tagStatus":"any","countType":"imageCountMoreThan","countNumber":10},"action":{"type":"expire"}}]}' >/dev/null

# 2. 서버 역할: 원격 명령(SSM)과 이미지 받기만 할 수 있어요. SSH 문은 열지 않아요.
aws iam create-role --role-name audivia-server --tags $TAGS --assume-role-policy-document \
  '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
aws iam attach-role-policy --role-name audivia-server --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
aws iam attach-role-policy --role-name audivia-server --policy-arn arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryPullOnly
aws iam create-instance-profile --instance-profile-name audivia-server >/dev/null
aws iam add-role-to-instance-profile --instance-profile-name audivia-server --role-name audivia-server

# 3. 서버. DB와 같은 구역(2b)에 두고, 80번은 CloudFront에서만 들어올 수 있어요.
SG=$(aws ec2 describe-security-groups --group-names audivia-server --query 'SecurityGroups[0].GroupId' --output text)
CF=$(aws ec2 describe-managed-prefix-lists --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing \
  --query 'PrefixLists[0].PrefixListId' --output text)
aws ec2 authorize-security-group-ingress --group-id "$SG" \
  --ip-permissions "IpProtocol=tcp,FromPort=80,ToPort=80,PrefixListIds=[{PrefixListId=$CF,Description=CloudFront}]" >/dev/null
SUBNET=$(aws ec2 describe-subnets --filters Name=default-for-az,Values=true Name=availability-zone,Values=ap-northeast-2b \
  --query 'Subnets[0].SubnetId' --output text)
AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64 --query Parameter.Value --output text)
aws iam wait instance-profile-exists --instance-profile-name audivia-server
sleep 15 # 역할이 EC2까지 퍼지는 시간
# CpuCredits=standard: CPU를 많이 써도 추가 요금이 붙지 않아요. 대신 느려져요.
ID=$(aws ec2 run-instances --image-id "$AMI" --instance-type t4g.medium --subnet-id "$SUBNET" --security-group-ids "$SG" \
  --iam-instance-profile Name=audivia-server --credit-specification CpuCredits=standard \
  --metadata-options HttpTokens=required,HttpPutResponseHopLimit=2 --disable-api-termination \
  --block-device-mappings 'DeviceName=/dev/xvda,Ebs={VolumeSize=50,VolumeType=gp3,Encrypted=true}' \
  --user-data $'#!/bin/bash\ndnf install -y docker && systemctl enable --now docker' \
  --tag-specifications "ResourceType=instance,Tags=[$SPEC]" "ResourceType=volume,Tags=[$SPEC]" \
  --query 'Instances[0].InstanceId' --output text)
aws ec2 wait instance-running --instance-ids "$ID"
EIP=$(aws ec2 allocate-address --tag-specifications "ResourceType=elastic-ip,Tags=[$SPEC]" --query AllocationId --output text)
aws ec2 associate-address --instance-id "$ID" --allocation-id "$EIP" >/dev/null
HOST=$(aws ec2 describe-instances --instance-ids "$ID" --query 'Reservations[0].Instances[0].PublicDnsName' --output text)

# 4. 화면 파일 버킷과 CloudFront. /api/*는 서버로, 나머지는 버킷으로 가요.
aws s3api create-bucket --bucket "$BUCKET" --create-bucket-configuration LocationConstraint=$AWS_REGION >/dev/null
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-tagging --bucket "$BUCKET" --tagging 'TagSet=[{Key=Project,Value=audivia},{Key=Owner,Value=hyeseong}]'
OAC=$(aws cloudfront create-origin-access-control --origin-access-control-config \
  "Name=$BUCKET,SigningProtocol=sigv4,SigningBehavior=always,OriginAccessControlOriginType=s3" --query OriginAccessControl.Id --output text)
# shortcut: CloudFront와 서버 사이는 HTTP예요. 로그인을 넣기 전에 도메인을 달고 HTTPS로 바꿔요.
# 정책 ID는 AWS가 정한 값이에요: CachingOptimized, SecurityHeadersPolicy, CachingDisabled, AllViewerExceptHostHeader
cat > /tmp/cf.json <<J
{"CallerReference":"$BUCKET","Comment":"Audivia web + API","Enabled":true,"DefaultRootObject":"index.html","PriceClass":"PriceClass_200","HttpVersion":"http2and3",
"Origins":{"Quantity":2,"Items":[
{"Id":"web","DomainName":"$BUCKET.s3.$AWS_REGION.amazonaws.com","OriginAccessControlId":"$OAC","S3OriginConfig":{"OriginAccessIdentity":""}},
{"Id":"api","DomainName":"$HOST","CustomOriginConfig":{"HTTPPort":80,"HTTPSPort":443,"OriginProtocolPolicy":"http-only"}}]},
"DefaultCacheBehavior":{"TargetOriginId":"web","ViewerProtocolPolicy":"redirect-to-https","Compress":true,
"CachePolicyId":"658327ea-f89d-4fab-a63d-7e88639e58f6","ResponseHeadersPolicyId":"67f7725c-6f97-4210-82d7-5512b31e9d03"},
"CacheBehaviors":{"Quantity":1,"Items":[{"PathPattern":"/api/*","TargetOriginId":"api","ViewerProtocolPolicy":"redirect-to-https","Compress":true,
"AllowedMethods":{"Quantity":7,"Items":["GET","HEAD","OPTIONS","PUT","POST","PATCH","DELETE"],"CachedMethods":{"Quantity":2,"Items":["GET","HEAD"]}},
"CachePolicyId":"4135ea2d-6df8-44a3-9df3-4b5a84be39ad","OriginRequestPolicyId":"b689b0a8-53d0-40ab-baf2-68738e2966ac"}]}}
J
aws cloudfront create-distribution-with-tags --distribution-config-with-tags \
  "{\"DistributionConfig\":$(cat /tmp/cf.json),\"Tags\":{\"Items\":[{\"Key\":\"Project\",\"Value\":\"audivia\"},{\"Key\":\"Owner\",\"Value\":\"hyeseong\"}]}}" \
  --query 'Distribution.[Id,DomainName]' --output text > /tmp/dist.txt
read -r DIST SITE < /tmp/dist.txt
aws s3api put-bucket-policy --bucket "$BUCKET" --policy "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",
\"Principal\":{\"Service\":\"cloudfront.amazonaws.com\"},\"Action\":\"s3:GetObject\",\"Resource\":\"arn:aws:s3:::$BUCKET/*\",
\"Condition\":{\"StringEquals\":{\"AWS:SourceArn\":\"arn:aws:cloudfront::$ACCOUNT:distribution/$DIST\"}}}]}"

# 5. GitHub 배포 역할. 이 저장소의 production 환경(main)에서만, 아래 일만 할 수 있어요.
# 저장소가 이름 뒤에 번호가 붙는 형식을 써요. 확인: gh api repos/<저장소>/actions/oidc/customization/sub
SUB='repo:stereokkh@94059524/jungle-final-project@1502737903:environment:production'
aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com --client-id-list sts.amazonaws.com --tags $TAGS >/dev/null
aws iam create-role --role-name audivia-deploy --tags $TAGS --assume-role-policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",
\"Principal\":{\"Federated\":\"arn:aws:iam::$ACCOUNT:oidc-provider/token.actions.githubusercontent.com\"},\"Action\":\"sts:AssumeRoleWithWebIdentity\",
\"Condition\":{\"StringEquals\":{\"token.actions.githubusercontent.com:aud\":\"sts.amazonaws.com\",\"token.actions.githubusercontent.com:sub\":\"$SUB\"}}}]}" >/dev/null
aws iam put-role-policy --role-name audivia-deploy --policy-name deploy --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
{\"Effect\":\"Allow\",\"Action\":[\"ecr:GetAuthorizationToken\",\"ec2:DescribeInstances\",\"ssm:GetCommandInvocation\"],\"Resource\":\"*\"},
{\"Effect\":\"Allow\",\"Action\":[\"ecr:BatchCheckLayerAvailability\",\"ecr:InitiateLayerUpload\",\"ecr:UploadLayerPart\",\"ecr:CompleteLayerUpload\",\"ecr:PutImage\",\"ecr:BatchGetImage\",\"ecr:DescribeRepositories\"],\"Resource\":\"arn:aws:ecr:$AWS_REGION:$ACCOUNT:repository/audivia-api\"},
{\"Effect\":\"Allow\",\"Action\":\"ssm:SendCommand\",\"Resource\":[\"arn:aws:ec2:$AWS_REGION:$ACCOUNT:instance/$ID\",\"arn:aws:ssm:$AWS_REGION::document/AWS-RunShellScript\"]},
{\"Effect\":\"Allow\",\"Action\":\"s3:ListBucket\",\"Resource\":\"arn:aws:s3:::$BUCKET\"},
{\"Effect\":\"Allow\",\"Action\":[\"s3:PutObject\",\"s3:DeleteObject\"],\"Resource\":\"arn:aws:s3:::$BUCKET/*\"}]}"

echo "서버 $ID / 버킷 $BUCKET / 배포 $DIST / 주소 https://$SITE"
