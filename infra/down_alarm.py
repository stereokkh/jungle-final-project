"""서버 컴퓨터가 꺼지거나 돌아오면 디스코드로 알려요. AWS Lambda에서 돌아요.

CloudWatch 알람이 상태가 바뀔 때만 불러서, 꺼질 때 한 번, 돌아올 때 한 번 알려요. 설치: setup-down.sh
"""

import json
from urllib.request import Request, urlopen

DOWN = "🔴 서버 컴퓨터가 꺼졌거나 멈췄어요. AWS 콘솔의 EC2에서 audivia-server를 확인해요."
UP = "🟢 서버 컴퓨터가 켜져 있어요."


def handler(event, context):
    import boto3

    ssm = boto3.client("ssm")
    hook = ssm.get_parameter(Name="/audivia/discord-webhook", WithDecryption=True)["Parameter"]["Value"]
    text = DOWN if event["alarmData"]["state"]["value"] == "ALARM" else UP
    # 기본 이름(Python-urllib)은 디스코드가 막아요.
    headers = {"Content-Type": "application/json", "User-Agent": "DiscordBot (down-alarm, 1.0)"}
    # 실패하면 오류가 나고, Lambda가 두 번 더 해 봐요.
    urlopen(Request(hook, json.dumps({"content": text}).encode(), headers), timeout=10).close()
