#!/bin/bash
# bash test-watch.sh — 도커와 AWS 없이 watch-on-server.sh의 판단만 확인해요.
set -euo pipefail
cd "$(dirname "$0")"
T=$(mktemp -d); export T; trap 'rm -rf "$T"' EXIT
echo 0 >"$T/tick"; echo 2026-01-01T00:00:00Z >"$T/start"; : >"$T/log"
# 2~10번째 확인에서 응답이 없고, 12번째에도 한 번 응답이 없어요. 20, 22, 24번째에 프로그램이 꺼졌다 켜지기를 되풀이하고 31번째에 끝나요.
sleep() { local n=$(($(<"$T/tick") + 1)); echo $n >"$T/tick"; [[ ! $n =~ ^2[024]$ ]] || echo 2026-01-03T00:00:${n}Z >"$T/start"; [ $n -lt 31 ]; }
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
curl() { case "$*" in *🟢*hook) echo "up $(<"$T/tick")" >>"$T/log" ;; *everyone*hook) echo mention >>"$T/log" ;; *hook) echo alert >>"$T/log" ;; *) [[ ! $(<"$T/tick") =~ ^([2-9]|10|12)$ ]] ;; esac; }
export -f sleep docker timeout aws curl
bash watch-on-server.sh
# 멈춤은 맨션 한 번(회복 전 두 번은 생략). 여섯 번 이어서 응답한 18번째에 회복. 되풀이해서 꺼진 것은 글 한 번만, 29번째에 회복.
[ "$(paste -sd, "$T/log")" = "restart,mention,restart,restart,up 18,alert,up 29" ] && echo 통과
