#!/bin/bash
# bash test-watch.sh — 도커와 AWS 없이 watch-on-server.sh의 판단만 확인해요.
set -euo pipefail
cd "$(dirname "$0")"
T=$(mktemp -d); export T; trap 'rm -rf "$T"' EXIT
sleep() { local n=$(($(<"$T/tick") + 1)); echo $n >"$T/tick"; [[ $n != "$CRASH" ]] || echo 2026-01-03T00:00:00Z >"$T/start"; [ $n -lt "$END" ]; }
docker() {
  case "$*" in
  restart*) echo restart >>"$T/log"; echo 2026-01-02T00:00:00Z >"$T/start" ;;
  exec*) local n; n=$(($(<"$T/db") + 1)); echo $n >"$T/db"; [[ ! " $DB_BAD " == *" $n "* ]] ;;
  *Running*) echo true ;;
  *.Id*) echo "id $(<"$T/start")" ;;
  *) cat "$T/start" ;;
  esac
}
timeout() { shift; "$@"; }
aws() { echo hook; }
curl() { case "$*" in *hook) [[ $* =~ (🔴|🟢)\ (API 서버가 DB|API|DB) ]] && echo "${BASH_REMATCH[0]}" >>"$T/log" ;; *) [[ ! " $API_BAD " == *" $(<"$T/tick") "* ]] ;; esac; }
export -f sleep docker timeout aws curl
export END CRASH API_BAD DB_BAD
check() { # 기대하는 기록(순서대로)
  echo 0 >"$T/tick"; echo 0 >"$T/db"; echo 2026-01-01T00:00:00Z >"$T/start"; : >"$T/log"
  bash watch-on-server.sh
  [ "$(paste -sd, "$T/log")" = "$1" ] || { echo "실패: $(paste -sd, "$T/log")"; exit 1; }
}
# 2~4번째 확인에서 응답이 없고, 7번째에 프로그램이 꺼졌다 켜져요. 5분 안에 또 꺼진 것은 알리지 않아요.
END=9 CRASH=7 API_BAD='2 3 4' DB_BAD='' check 'restart,🔴 API,🟢 API'
# DB: 한 번 끊긴 것(1)은 알리지 않고, 길게 끊긴 것(3~6)은 한 번만 알려요. 5분 안에 또 끊긴 것(8~10)은 알리지 않아요. API는 다시 켜지 않아요.
END=67 CRASH='' API_BAD='' DB_BAD='1 3 4 5 6 8 9 10' check '🔴 API 서버가 DB,🟢 DB'
echo 통과
