# 처음 한 번만 실행해요 (Windows).
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
#
# 하는 일
#  1. 팀 Git 규칙 검사(.githooks)를 켜요
#  2. git pull 할 때 헷갈리지 않게 기본 방식을 정해요
#  3. 이름·이메일이 설정돼 있는지 확인해요

$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)

git config core.hooksPath .githooks
git config pull.rebase false
git config core.autocrlf true

Write-Host ""
Write-Host "✅ Git 규칙 검사를 켰어요. 이제 규칙에 안 맞는 커밋·push는 바로 알려줘요."

$name  = git config user.name
$email = git config user.email
if (-not $name -or -not $email) {
    Write-Host ""
    Write-Host "⚠️  Git 이름·이메일이 아직 없어요. 아래 두 줄을 본인 정보로 바꿔서 실행해 주세요."
    Write-Host '     git config --global user.name "홍길동"'
    Write-Host '     git config --global user.email "GitHub에 등록한 이메일"'
} else {
    Write-Host "✅ Git 사용자: $name <$email>"
}

Write-Host ""
Write-Host "다음: docs\GIT_GUIDE.md 의 '2. 작업 하나 하는 순서'를 따라 해요."
