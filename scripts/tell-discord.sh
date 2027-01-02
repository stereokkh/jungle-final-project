#!/bin/sh
# 디스코드로 글을 보내요. DISCORD_WEBHOOK이 없으면 보내지 않고 넘어가요.
#   sh scripts/tell-discord.sh "보낼 글"
if [ -z "$DISCORD_WEBHOOK" ]; then
  echo "DISCORD_WEBHOOK이 없어서 디스코드에는 보내지 않았어요."
  exit 0
fi
jq -n --arg t "$1" '{content: $t, allowed_mentions: {parse: []}}' |
  curl -fsS -m 10 -o /dev/null -H 'Content-Type: application/json' -d @- "$DISCORD_WEBHOOK" 2>/dev/null ||
  echo "디스코드로 보내지 못했어요."
