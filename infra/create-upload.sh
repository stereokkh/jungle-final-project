#!/bin/bash
# 영상 올리기와 변환에 필요한 AWS 권한을 만들어요. AWS CloudShell(서울)에서 실행해요. 다시 실행해도 돼요.
# 이 명령은 돈이 들지 않아요. 영상을 변환할 때만 1분에 약 $0.05가 들어요(convert.py의 한도를 봐요).
set -euo pipefail
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
# 저장소가 공개라서 버킷 이름은 적지 않고 찾아요. 서버는 Parameter Store에서 읽어요.
BUCKET=$(aws s3api list-buckets --query "Buckets[?starts_with(Name,'audivia-media-')].Name" --output text)
[[ $BUCKET =~ ^audivia-media-[0-9a-f]+$ ]] || { echo "영상 버킷을 하나로 정하지 못했어요: $BUCKET"; exit 1; }
aws ssm put-parameter --name /audivia/media-bucket --type String --overwrite --value "$BUCKET" >/dev/null
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
ROLE=arn:aws:iam::$ACCOUNT:role/audivia-convert

# 1. MediaConvert가 쓰는 역할. 올린 파일을 읽고, 올린 영상(v_로 시작)의 폴더에만 써요.
aws iam get-role --role-name audivia-convert >/dev/null 2>&1 || aws iam create-role --role-name audivia-convert \
  --tags Key=Project,Value=audivia Key=Owner,Value=hyeseong --assume-role-policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{
  \"Effect\":\"Allow\",\"Principal\":{\"Service\":\"mediaconvert.amazonaws.com\"},\"Action\":\"sts:AssumeRole\",
  \"Condition\":{\"StringEquals\":{\"aws:SourceAccount\":\"$ACCOUNT\"}}}]}" >/dev/null
aws iam put-role-policy --role-name audivia-convert --policy-name files --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
{\"Effect\":\"Allow\",\"Action\":\"s3:GetObject\",\"Resource\":\"arn:aws:s3:::$BUCKET/raw/upload/*\"},
{\"Effect\":\"Allow\",\"Action\":\"s3:PutObject\",\"Resource\":\"arn:aws:s3:::$BUCKET/hls/v_*\"}]}"

# 2. 메인 서버가 올리기 주소를 만들고, 변환을 시키고, 다시보기를 저장하고, 지운 영상과 탈퇴한 사람의 파일을 지울 수 있게 해요.
aws iam put-role-policy --role-name audivia-server --policy-name upload --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
{\"Effect\":\"Allow\",\"Action\":[\"s3:PutObject\",\"s3:GetObject\"],\"Resource\":\"arn:aws:s3:::$BUCKET/raw/upload/*\"},
{\"Effect\":\"Allow\",\"Action\":\"s3:PutObject\",\"Resource\":\"arn:aws:s3:::$BUCKET/hls/v_*\"},
{\"Effect\":\"Allow\",\"Action\":\"s3:DeleteObject\",\"Resource\":[\"arn:aws:s3:::$BUCKET/raw/upload/*\",\"arn:aws:s3:::$BUCKET/hls/v_*\",\"arn:aws:s3:::$BUCKET/hls/live/l_*\"]},
{\"Effect\":\"Allow\",\"Action\":\"cloudfront:CreateInvalidation\",\"Resource\":\"arn:aws:cloudfront::$ACCOUNT:distribution/E2FTJKDOJ7K4EZ\"},
{\"Effect\":\"Allow\",\"Action\":\"s3:ListBucket\",\"Resource\":\"arn:aws:s3:::$BUCKET\",\"Condition\":{\"StringLike\":{\"s3:prefix\":[\"hls/v_*\",\"hls/live/l_*\"]}}},
{\"Effect\":\"Allow\",\"Action\":[\"mediaconvert:Probe\",\"mediaconvert:CreateJob\",\"mediaconvert:GetJob\",\"mediaconvert:TagResource\"],\"Resource\":\"*\"},
{\"Effect\":\"Allow\",\"Action\":\"iam:PassRole\",\"Resource\":\"$ROLE\",\"Condition\":{\"StringEquals\":{\"iam:PassedToService\":\"mediaconvert.amazonaws.com\"}}}]}"

# 3. 우리 화면에서만 브라우저로 파일을 바로 올릴 수 있게 해요.
aws s3api put-bucket-cors --bucket "$BUCKET" --cors-configuration '{"CORSRules":[{"AllowedMethods":["POST"],"AllowedHeaders":["*"],"MaxAgeSeconds":3000,
"AllowedOrigins":["https://audivia.cloud","https://www.audivia.cloud","https://d37m1dgm6lpvrj.cloudfront.net","http://localhost:5173"]}]}'
echo "끝났어요."
