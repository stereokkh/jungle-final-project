#!/bin/bash
# bash test-watch-db.sh — 도커와 AWS 없이 watch-on-server.sh의 DB 확인만 봐요. API는 계속 응답해요.
set -euo pipefail
cd "$(dirname "$0")"
T=$(mktemp -d); export T; trap 'rm -rf "$T"' EXIT
echo 0 >"$T/tick"; echo 0 >"$T/db"; : >"$T/log"
sleep() { local n=$(($(<"$T/tick") + 1)); echo $n >"$T/tick"; [ $n -lt 67 ]; }
docker() {
  case "$*" in
  restart*) echo restart >>"$T/log" ;;
  exec*) local n=$(($(<"$T/db") + 1)); echo $n >"$T/db"; [[ ! " 1 3 4 5 6 8 9 10 " == *" $n "* ]] ;;
  *) echo "id 2026-01-01T00:00:00Z" ;;
  esac
}
timeout() { shift; "$@"; }
aws() { echo hook; }
curl() { case "$*" in *🔴*DB*hook) echo down >>"$T/log" ;; *🟢*DB*hook) echo up >>"$T/log" ;; *hook) echo other >>"$T/log" ;; esac; }
export -f sleep docker timeout aws curl
bash watch-on-server.sh
# 한 번 끊긴 것(1)은 알리지 않고, 길게 끊긴 것(3~6)은 한 번만 알려요. 5분 안에 또 끊긴 것(8~10)은 알리지 않아요. API는 다시 켜지 않아요.
[ "$(paste -sd, "$T/log")" = "down,up" ] && echo 통과
