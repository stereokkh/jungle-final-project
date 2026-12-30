#!/bin/bash
# bash test-say.sh — 켠 사람에게 맞는 DM이 가는지 봐요. AWS와 디스코드를 쓰지 않아요.
set -euo pipefail
cd "$(dirname "$0")"
T=$(mktemp -d); export T; trap 'rm -rf "$T"' EXIT
aws() { echo secret; }
curl() {
  [[ $* != *secret* ]] || echo '토큰이 보여요' >>"$T/log"
  case "$*" in
  *api/token*) echo key ;;
  *StartedBy*) echo 7 ;;
  *instance-type*) echo "$TYPE" ;;
  *users/@me*) grep -q 'Bot secret' && [[ $* == *'"recipient_id":"7"'* ]] && echo '{"type":1,"recipients":[{"id":"7"}],"id":"55"}' ;;
  *channels/55/messages*) grep -o '{.*}' <<<"$*" >>"$T/log" ;;
  esac
}
export -f aws curl
TYPE=t3.small bash say.sh '준비됐어요'
TYPE=g4dn.xlarge bash say.sh '준비됐어요'
diff "$T/log" - <<'L'
{"content":"<@7> 일반 서버: 준비됐어요","allowed_mentions":{"users":["7"]}}
{"content":"<@7> GPU 서버: 준비됐어요","allowed_mentions":{"users":["7"]}}
L
echo 통과
