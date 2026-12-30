#!/bin/bash
# bash test-off.sh — 서버가 정한 시각에 스스로 꺼지는지 봐요. 서버를 켜지 않아요.
set -euo pipefail
cd "$(dirname "$0")"
T=$(mktemp -d); export T; trap 'rm -rf "$T"' EXIT
sleep() { echo $(($(<"$T/now") + 300)) >"$T/now"; } # 빨리 끝나게 1분 대신 5분씩 넘겨요
date() { cat "$T/now"; }
curl() { case "$*" in *PUT*) echo key ;; *) [[ -s $T/tag ]] && cat "$T/tag" ;; esac; }
shutdown() { cat "$T/now" >"$T/off"; kill $$; }
export -f sleep date curl shutdown
check() { # 태그, 꺼져야 하는 시각
  echo 0 >"$T/now"; echo "$1" >"$T/tag"; bash off.sh 2>/dev/null || true
  [[ $(<"$T/off") == "$2" ]] || { echo "실패: $(<"$T/off"), 기대: $2"; exit 1; }
}
check 12000 12300 # Lambda가 끌 시각보다 5분 뒤
check '' 14700    # 태그를 읽지 못하면 4시간 뒤
echo 통과
