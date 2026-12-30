#!/bin/bash
# bash test-watch.sh — 도커와 AWS 없이 watch-on-server.sh의 판단만 확인해요.
set -euo pipefail
cd "$(dirname "$0")"
T=$(mktemp -d); export T; trap 'rm -rf "$T"' EXIT
echo 0 >"$T/tick"; echo 2026-01-01T00:00:00Z >"$T/start"; : >"$T/log"
# 2~10번째 확인에서 응답이 없고, 13번째에 프로그램이 꺼졌다 켜져요. 15번째에 끝나요.
sleep() { local n=$(($(<"$T/tick") + 1)); echo $n >"$T/tick"; [ $n != 13 ] || echo 2026-01-03T00:00:00Z >"$T/start"; [ $n -lt 15 ]; }
docker() {
  case "$*" in
  restart*) echo restart >>"$T/log"; echo 2026-01-02T00:00:00Z >"$T/start" ;;
  *Running*) echo true ;;
  *.Id*) echo "id $(<"$T/start")" ;;
  *) cat "$T/start" ;;
  esac
}
timeout() { shift; "$@"; }
aws() { echo hook; }
curl() { case "$*" in *everyone*hook) echo mention >>"$T/log" ;; *hook) echo alert >>"$T/log" ;; *) [[ ! $(<"$T/tick") =~ ^([2-9]|10)$ ]] ;; esac; }
export -f sleep docker timeout aws curl
bash watch-on-server.sh
# 다시 켜기 세 번, 맨션 한 번(멈춤. 회복 전 두 번은 생략), 글 세 번(회복, 5분 안에 또 꺼짐, 회복)
[ "$(sort "$T/log" | uniq -c | xargs)" = "3 alert 1 mention 3 restart" ] && echo 통과
