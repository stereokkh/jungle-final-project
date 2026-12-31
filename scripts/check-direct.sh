#!/bin/sh
# dev에 PR 없이 바로 올려도 되는 커밋인지 검사해요.
#   sh scripts/check-direct.sh 처음커밋 끝커밋
# 올리기 전에는 .githooks/pre-push가, 올린 뒤에는 dev-watch.yml이 불러요.

base=$1
head=$2
END=1799139600   # 2027-01-05 18:00 (한국 시각). 이 뒤에는 모두 PR로 올려요
MAX=200          # 커밋 하나에 바뀐 줄 수. 문서는 세지 않아요
GONE=5           # 커밋 하나에서 지우거나 옮길 수 있는 파일 수

# PR로 올려야 하는 파일
must='^(docs/(interfaces|api)/|docs/GIT_GUIDE\.md$|AGENTS\.md$|CLAUDE\.md$|\.git|\.claude/|scripts/|infra/)'
must="$must"'|^backend/src/([^/]+$|modules/(users|admin)/)'
must="$must"'|^frontend/([^/]+$|src/([^/]+$|(data|app|a11y|styles|features/player)/))'
must="$must"'|(^|/)(router\.py|requirements[^/]*\.txt|package(-lock)?\.json|Dockerfile[^/]*|docker-compose[^/]*|\.env[^/]*)$|\.sql$'

fail=0
no() { echo "   ❌ $1"; fail=1; }

if [ "$(date +%s)" -ge "$END" ]; then
  no "바로 올리는 기간이 끝났어요 (2027-01-05 18시)."
fi

commits=$(git rev-list --reverse "$base..$head") || exit 1
for c in $commits; do
  subject=$(git log -1 --format=%s "$c")
  echo "   $(git log -1 --format=%h "$c") $subject"

  if [ "$(git rev-list --no-walk --parents "$c" | wc -w)" -gt 2 ]; then
    no "합친 커밋(merge)은 올릴 수 없어요. git pull --rebase origin dev 로 다시 정리해요."
    continue
  fi

  # 되돌리는 커밋은 파일과 크기를 보지 않아요. dev가 깨졌을 때 빨리 고쳐야 해요
  if git log -1 --format=%b "$c" | grep -q '^This reverts commit [0-9a-f]'; then continue; fi

  printf '%s\n' "$subject" | grep -qE '^(feat|fix|refactor|docs|chore|test|style): .+ \(#[0-9]+\)$' ||
    no "메시지가 '종류: 한 일 (#이슈번호)' 형식이 아니에요."

  files=$(git -c core.quotePath=false diff-tree -r --root --no-commit-id --name-only --no-renames "$c")
  bad=$(printf '%s\n' "$files" | grep -E "$must")
  if [ -n "$bad" ]; then
    no "PR로 올려야 하는 파일이 있어요:"
    printf '%s\n' "$bad" | head -10 | sed 's/^/        /'
  fi

  lines=$(git diff-tree -r --root --no-commit-id --numstat --no-renames "$c" -- . ':(exclude)docs' ':(exclude,glob)**/*.md' |
    awk '{ n += $1 + $2 } END { print n + 0 }')
  [ "$lines" -le "$MAX" ] || no "${lines}줄이 바뀌었어요. ${MAX}줄을 넘으면 PR로 올려요."

  gone=$(git diff-tree -r --root --no-commit-id --name-only --no-renames --diff-filter=D "$c" | wc -l)
  [ "$gone" -le "$GONE" ] || no "파일 ${gone}개를 지우거나 옮겼어요. ${GONE}개를 넘으면 PR로 올려요."
done

exit $fail
