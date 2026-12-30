#!/bin/bash
# 서버 안에서 계속 돌면서 api를 5초마다 확인해요. setup-watch.sh가 설치해요.
# 3번 연달아 응답이 없으면 다시 켜고, 디스코드로 알려요. 기록은 서버에서 journalctl -u audivia-watch 로 봐요.
# 프로그램이 꺼지는 것은 도커가 바로 다시 켜요. 여기서는 그것도 알아채서 알려요.
URL=http://localhost/api/v1/health
fails=0 down='' quiet=0 last_id='' last_start=''

say() {
  echo "$1"
  local hook name
  # 웹후크 주소는 비밀값이라 출력하지 않아요. 알림용 주소가 없으면 현황 채널로 보내요.
  for name in discord-webhook discord-status; do
    hook=$(timeout 10 aws ssm get-parameter --region ap-northeast-2 --name /audivia/$name --with-decryption \
      --query Parameter.Value --output text 2>/dev/null) && break
  done
  [[ $hook ]] || return 0
  curl -fsS -m 5 -o /dev/null -H 'Content-Type: application/json' -d "{\"content\":\"$1\"}" "$hook" 2>/dev/null ||
    echo "디스코드로 보내지 못했어요."
}

alert() { # 맨션은 5분에 한 번만 해요. 그 안에는 회복했다가 또 죽었을 때만 맨션 없이 글을 보내요
  local who=''
  if ((SECONDS >= quiet)); then who='@everyone ' quiet=$((SECONDS + 300))
  elif [[ $down ]]; then echo "$1 (알림 생략)"; return; fi
  down=1
  say "$who$1"
}

while sleep 5; do
  # 배포 중에는 잠깐 api가 없어요. 그때는 건드리지 않아요.
  info=$(timeout 10 docker inspect -f '{{.Id}} {{.State.StartedAt}}' api 2>/dev/null) || { fails=0; continue; }
  read -r id start <<<"$info"
  if [[ $id == "$last_id" && $start != "$last_start" ]]; then alert "🔴 API 서버가 꺼져서 다시 켜졌어요. 응답을 확인하고 있어요."; fi
  last_id=$id last_start=$start

  if curl -fsS -m 5 -o /dev/null "$URL" 2>/dev/null; then
    fails=0
    if [[ $down ]]; then say "🟢 API 서버가 다시 응답해요."; down=''; fi
    continue
  fi
  # 막 켜진 서버는 준비할 시간을 줘요. 배포(run-on-server.sh)가 기다리는 30초보다 길어야 해요.
  (($(date +%s) - $(date -d "$start" +%s) < 40)) && [[ $(docker inspect -f '{{.State.Running}}' api 2>/dev/null) == true ]] && continue
  fails=$((fails + 1))
  ((fails < 3)) && continue
  fails=0
  echo "응답이 없어서 다시 켜요."
  timeout 60 docker restart -t 5 api >/dev/null || echo "다시 켜지 못했어요."
  last_start=$(docker inspect -f '{{.State.StartedAt}}' api 2>/dev/null)
  alert "🔴 API 서버가 응답하지 않아서 다시 켰어요. 응답을 확인하고 있어요."
done
