#!/bin/bash
# 서버가 DB를 쓸 수 있게 연결하는 명령이에요. AWS CloudShell(서울)에서 저장소를 받은 뒤 실행해요.
# 추가 비용은 없어요. 다시 실행하면 앱 비밀번호가 바뀌니, 끝나면 배포(Run workflow)를 한 번 해요.
#   git clone https://github.com/stereokkh/jungle-final-project && cd jungle-final-project && bash infra/connect-db.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_PAGER="" AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2
TMP=/audivia/db-setup-tmp

# 1. 앱이 쓸 DB 주소를 만들어 Parameter Store에 암호화해서 보관해요.
#    관리자 비밀번호는 AWS가 주기적으로 바꿔서, 앱은 따로 만든 계정(audivia_app)을 써요.
db() { aws rds describe-db-instances --db-instance-identifier audivia-db --query "DBInstances[0].$1" --output text; }
HOST=$(db Endpoint.Address)
ADMIN_PW=$(aws secretsmanager get-secret-value --secret-id "$(db MasterUserSecret.SecretArn)" --query SecretString --output text | jq -r .password)
APP_PW=$(openssl rand -hex 24)
put() { aws ssm put-parameter --name "$1" --type SecureString --overwrite --value "$2" >/dev/null; }
trap 'aws ssm delete-parameter --name $TMP 2>/dev/null || true' EXIT
put "$TMP" "$HOST"$'\n'"$ADMIN_PW"$'\n'"$APP_PW"
put /audivia/database-url "postgresql://audivia_app:$APP_PW@$HOST:5432/audivia?sslmode=require"
# 관리자 비용 화면(/admin.html)의 비밀번호. 이미 있으면 그대로 둬요.
[ -n "$(aws ssm describe-parameters --parameter-filters Key=Name,Values=/audivia/admin-password --query 'Parameters[].Name' --output text)" ] \
  || put /audivia/admin-password "$(openssl rand -hex 24)"

# 2. DB는 서버에서만 들어갈 수 있어서, 서버에게 SQL을 실행하게 해요. 비밀번호는 명령에 적지 않아요.
RUN='set -euo pipefail
V=$(aws ssm get-parameter --region ap-northeast-2 --name '$TMP' --with-decryption --query Parameter.Value --output text)
{ read -r PGHOST; read -r PGPASSWORD; read -r APP_PW; } <<<"$V"
export PGHOST PGPASSWORD APP_PW PGUSER=audivia_admin PGDATABASE=audivia PGSSLMODE=require
echo "$SQL" | base64 -d | docker run --rm -i -e PGPASSWORD -e APP_PW -e PGHOST -e PGUSER -e PGDATABASE -e PGSSLMODE \
  postgres:17 psql -qAt -v ON_ERROR_STOP=1 --single-transaction'
# 다른 표가 users와 videos를 가리켜서 두 표를 먼저 만들어요. 두 번 실행돼도 괜찮아요.
M=backend/src/modules
SQL=$(cat $M/users/schema.sql $M/videos/schema.sql $M/*/schema.sql infra/connect-db.sql | base64 -w0)
ID=$(aws ec2 describe-instances --filters Name=tag:Name,Values=audivia-server Name=instance-state-name,Values=running \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
PARAMS=$(jq -n --arg s "$SQL" --arg r "$RUN" '{commands: (["#!/bin/bash", "SQL=\($s)"] + ($r | split("\n")))}')
CMD=$(aws ssm send-command --instance-ids "$ID" --document-name AWS-RunShellScript --comment "connect db" \
  --parameters "$PARAMS" --query Command.CommandId --output text)
OK=1
aws ssm wait command-executed --command-id "$CMD" --instance-id "$ID" || OK=0
aws ssm get-command-invocation --command-id "$CMD" --instance-id "$ID" --query '[Status,StandardOutputContent,StandardErrorContent]' --output text
[ "$OK" = 1 ]
