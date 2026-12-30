#!/bin/bash
# bash test-live-server.sh — on과 off가 디스코드 버튼의 서버를 건드리지 않는지 봐요. AWS를 쓰지 않아요. jmespath가 필요해요(boto3에 들어 있어요).
set -euo pipefail
cd "$(dirname "$0")"
T=$(mktemp -d); export T PYTHON=${PYTHON:-python3}; trap 'rm -rf "$T"' EXIT
aws() { # 서버 목록은 진짜 AWS처럼 상태와 --query로 골라요
  case "$1 $2" in
  "ec2 describe-instances") "$PYTHON" - "$(<"$T/servers")" "$@" <<'P' ;;
import sys, jmespath
servers, args = sys.argv[1], sys.argv[2:]
states = next(a for a in args if "instance-state-name" in a).split("Values=")[1].split(",")
rows = [s.split(":") for s in servers.split()]
tags = {"button": [{"Key": "Name"}, {"Key": "aws:ec2launchtemplate:id"}], "command": [{"Key": "Name"}]}
data = {"Reservations": [{"Instances": [{"InstanceId": i, "Tags": tags[i]}]} for i, state in rows if state in states]}
print("\t".join(jmespath.search(args[args.index("--query") + 1], data)))
P
  "ec2 terminate-instances") shift 3; while [[ $1 != --query ]]; do echo "지움 $1" >>"$T/log"; shift; done ;;
  "ec2 describe-security-groups") echo 켬 >>"$T/log"; exit 9 ;; # 서버를 만들러 갔어요. 여기까지만 봐요
  esac
}
export -f aws
check() { # 있는 서버, 명령, 일어나야 하는 일
  echo "$1" >"$T/servers"; : >"$T/log"
  bash live-server.sh $2 >/dev/null 2>&1 || true
  [[ $(<"$T/log") == "$3" ]] || { echo "실패: [$1] $2 → $(<"$T/log"), 기대: $3"; exit 1; }
}
check 'button:stopped' 'on 1.2.3.4' 켬
check 'button:running' 'on 1.2.3.4' ''
check 'command:running' 'on 1.2.3.4' ''
check 'button:stopped' off ''
check 'button:stopped command:running' off '지움 command'
check 'button:stopped command:running' delete-button '지움 button'
check 'button:running' delete-button ''
echo 통과
