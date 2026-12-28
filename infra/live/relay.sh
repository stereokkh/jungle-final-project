#!/bin/bash
# 송출 도우미. 스트리머 컴퓨터에서 켜면 OBS가 보낸 방송을 두 서버에 똑같이 보내요. Docker가 필요해요.
#   LIVE_PASS=<송출 비밀번호> bash relay.sh <라이브 서버 주소> <메인 서버 주소>
# OBS 설정: 서버 rtmp://127.0.0.1/live, 스트림 키 <방송 id>. 끄기: docker rm -f live-relay
set -euo pipefail
: "${LIVE_PASS:?송출 비밀번호가 필요해요}" "${2:?라이브 서버와 메인 서버 주소를 적어 주세요}"
docker rm -f live-relay >/dev/null 2>&1 || true
docker run -d --name live-relay --restart unless-stopped -p 127.0.0.1:1935:1935 ${NET:-} \
  -e MTX_RTSP=no -e MTX_HLS=no -e MTX_WEBRTC=no -e MTX_SRT=no -e MTX_MOQ=no \
  -e MTX_PATHDEFAULTS_FORWARD_0_DEST="rtmp://$1:1935/\$MTX_PATH?user=pub&pass=$LIVE_PASS" \
  -e MTX_PATHDEFAULTS_FORWARD_1_DEST="rtmp://$2:1935/\$MTX_PATH?user=pub&pass=$LIVE_PASS" \
  bluenviron/mediamtx:1.23.0-ffmpeg >/dev/null
