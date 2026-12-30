#!/bin/bash
# bash test-delete.sh — 꺼져 있는 라이브 서버만 지우는지 봐요. AWS를 쓰지 않아요.
set -euo pipefail
cd "$(dirname "$0")"
export DIR; DIR=$(mktemp -d); trap 'rm -rf "$DIR"' EXIT
aws() {
  case "$2" in
  describe-instances) cat "$DIR/server" ;;
  terminate-instances) echo "$4" >>"$DIR/log" ;;
  esac
}
export -f aws
check() { # 있는 서버와 상태, 지워져야 하는 서버
  echo "$1" >"$DIR/server"; : >"$DIR/log"
  bash setup-button.sh delete-live >/dev/null || true
  [[ $(<"$DIR/log") == "$2" ]] || { echo "실패: [$1] → $(<"$DIR/log"), 기대: $2"; exit 1; }
}
check 'i-1 stopped' i-1
check 'i-1 running' ''
check 'i-1 stopping' ''
check None ''
echo 통과
