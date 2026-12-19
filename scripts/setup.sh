#!/bin/sh
# 처음 한 번만 실행해요 (Mac / Linux).
#   sh scripts/setup.sh
#
# 하는 일
#  1. 팀 Git 규칙 검사(.githooks)를 켜요
#  2. git pull 할 때 헷갈리지 않게 기본 방식을 정해요
#  3. 이름·이메일이 설정돼 있는지 확인해요

set -e
cd "$(dirname "$0")/.."

git config core.hooksPath .githooks
git config pull.rebase false
git config core.autocrlf input
chmod +x .githooks/* 2>/dev/null || true

echo ""
echo "✅ Git 규칙 검사를 켰어요. 이제 규칙에 안 맞는 커밋·push는 바로 알려줘요."

name=$(git config user.name || true)
email=$(git config user.email || true)
if [ -z "$name" ] || [ -z "$email" ]; then
  echo ""
  echo "⚠️  Git 이름·이메일이 아직 없어요. 아래 두 줄을 본인 정보로 바꿔서 실행해 주세요."
  echo '     git config --global user.name "홍길동"'
  echo '     git config --global user.email "GitHub에 등록한 이메일"'
else
  echo "✅ Git 사용자: $name <$email>"
fi

echo ""
echo "다음: docs/GIT_GUIDE.md 의 '2. 작업 하나 하는 순서'를 따라 해요."
