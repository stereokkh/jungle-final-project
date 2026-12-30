# 방송 서버 두 개(받기, 올리기)를 켜요. 서버 안에서 실행해요. 필요한 값: BUCKET, LIVE_PASS, DELAY, WAIT(라이브 서버 0, 메인 서버 3). 해설용 재생목록의 버퍼가 다르면 AD_DELAY
# 송출 키는 우리 API가 확인해요. API=""로 비우면 비밀번호 하나(LIVE_PASS)로 시험해요. 이때는 송출 이름이 그대로 방송 id예요.
set -euo pipefail
MTX=bluenviron/mediamtx:1.23.0-ffmpeg
export API=${API-https://audivia.cloud/api/v1}
docker build -q -t audivia-live "$(dirname "$0")" >/dev/null
docker rm -f live-in live-up >/dev/null 2>&1 || true
docker volume create live-rec >/dev/null
# 송출 키나 비밀번호가 있어야 보낼 수 있고, 여기서 바로 보는 것은 막아요. 시청은 CloudFront로만 해요.
# 기록에 송출 키가 남지 않게 warn부터 적어요.
# 1s: 1초가 지난 뒤 첫 키프레임에서 잘라요. OBS 키프레임이 2초라 조각은 2초예요. 2s로 두면 4초가 될 때가 있어요.
docker run -d --name live-in --restart unless-stopped --memory 400m -p 1935:1935 -v live-rec:/rec ${NET:-} \
  --log-opt max-size=10m --log-opt max-file=3 \
  -e MTX_RTSP=no -e MTX_HLS=no -e MTX_WEBRTC=no -e MTX_SRT=no -e MTX_MOQ=no \
  -e MTX_LOGLEVEL=warn -e MTX_AUTHMETHOD="$([[ $API ]] && echo http || echo internal)" -e MTX_AUTHHTTPADDRESS="$API/live-hooks/auth" \
  -e MTX_AUTHINTERNALUSERS_0_USER=pub -e MTX_AUTHINTERNALUSERS_0_PASS="$LIVE_PASS" \
  -e MTX_AUTHINTERNALUSERS_0_PERMISSIONS_0_ACTION=publish \
  -e MTX_AUTHINTERNALUSERS_0_PERMISSIONS_1_ACTION=publish -e MTX_AUTHINTERNALUSERS_0_PERMISSIONS_2_ACTION=publish \
  -e MTX_PATHDEFAULTS_RECORD=yes -e MTX_PATHDEFAULTS_RECORDFORMAT=mpegts \
  -e MTX_PATHDEFAULTS_RECORDPATH='/rec/%path/%s-%f' -e MTX_PATHDEFAULTS_RECORDPARTDURATION=1s \
  -e MTX_PATHDEFAULTS_RECORDSEGMENTDURATION=1s -e MTX_PATHDEFAULTS_RECORDDELETEAFTER=1h \
  -e MTX_PATHDEFAULTS_RUNONAVAILABLE='sh -c "echo start $MTX_PATH >> /rec/events"' \
  -e MTX_PATHDEFAULTS_RUNONRECORDSEGMENTCOMPLETE='sh -c "echo seg $MTX_PATH $MTX_SEGMENT_PATH $MTX_SEGMENT_DURATION >> /rec/events"' \
  "$MTX" >/dev/null
docker run -d --name live-up --restart unless-stopped --memory 300m -v live-rec:/rec ${NET:-} \
  --log-opt max-size=10m --log-opt max-file=3 \
  -e BUCKET -e DELAY -e AD_DELAY -e WAIT -e API -e AWS_DEFAULT_REGION=ap-northeast-2 ${S3_TEST:-} audivia-live >/dev/null
