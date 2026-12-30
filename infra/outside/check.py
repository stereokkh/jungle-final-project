"""서버 밖에서 1분마다 사이트를 확인하고, 응답이 없으면 디스코드로 알려요.

AWS Lambda에서 돌아서, 메인 서버가 통째로 꺼져도 알 수 있어요.
setup-outside.sh가 설치해요.
"""

import json
import time
from urllib.request import Request, urlopen

import boto3

URL = "https://audivia.cloud/api/v1/health"
# 앞의 것이 없으면 뒤의 것(현황 채널)으로 보내요
HOOKS = ["/audivia/discord-webhook", "/audivia/discord-status"]
STATE = "/audivia/outside-state"  # 마지막으로 알린 상태: up 또는 down
DOWN = "@everyone 🔴 사이트가 응답하지 않아요. 메인 서버를 확인해 주세요."
UP = "🟢 사이트가 다시 응답해요."
TEST = "@everyone 🧪 시험 알림이에요. 서버는 정상이에요."

ssm = boto3.client("ssm", region_name="ap-northeast-2")


def alive() -> bool:
    try:
        with urlopen(URL, timeout=8) as reply:
            return reply.status == 200
    except OSError as error:
        print("응답 없음:", type(error).__name__, getattr(error, "code", ""))
        return False


def down() -> bool:
    """3번 연달아 응답이 없을 때만 참. 배포할 때 잠깐 끊기는 것은 알리지 않아요."""
    for wait in (0, 10, 10):
        time.sleep(wait)
        if alive():
            return False
    return True


def send(hook: str, text: str) -> None:
    body = json.dumps({"content": text, "allowed_mentions": {"parse": ["everyone"]}})
    # User-Agent가 없으면 디스코드가 막아요
    headers = {"Content-Type": "application/json", "User-Agent": "audivia"}
    # wait=true면 디스코드가 메시지를 정말 올린 뒤에 답해요
    request = Request(hook + "?wait=true", body.encode(), headers)
    with urlopen(request, timeout=5) as reply:
        print("보냄. 맨션:", json.load(reply)["mention_everyone"])


def handler(event, _context=None) -> str:
    found = ssm.get_parameters(Names=[*HOOKS, STATE], WithDecryption=True)["Parameters"]
    values = {p["Name"]: p["Value"] for p in found}
    hook = next(values[name] for name in HOOKS if name in values)
    if event.get("test"):
        send(hook, TEST)
        return "시험 알림을 보냄"
    # 이미 알렸으면 한 번만 봐요
    now = "down" if (down() if values[STATE] == "up" else not alive()) else "up"
    if now != values[STATE]:
        send(hook, DOWN if now == "down" else UP)
        # 보낸 뒤에 적어요. 보내지 못했으면 1분 뒤에 다시 보내요.
        ssm.put_parameter(Name=STATE, Value=now, Overwrite=True)
    return now
