"""python -m pytest test_down_alarm.py — AWS와 디스코드 없이 보내는 글만 확인해요."""

import json
import sys
from io import BytesIO
from types import SimpleNamespace

import down_alarm


def test_tells_down_and_up(monkeypatch):
    ssm = SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "https://hook.test"}})
    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(client=lambda _: ssm))
    sent = []
    monkeypatch.setattr(down_alarm, "urlopen", lambda request, timeout: sent.append(request) or BytesIO())
    for state in ("ALARM", "OK"):
        down_alarm.handler({"alarmData": {"state": {"value": state}}}, None)
    assert [json.loads(r.data)["content"] for r in sent] == [down_alarm.DOWN, down_alarm.UP]
    assert "urllib" not in sent[0].get_header("User-agent")
