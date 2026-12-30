"""python test_check.py — AWS와 디스코드 없이 언제 알리는지만 확인해요."""

import sys
from types import SimpleNamespace

saved, sent = {"/audivia/discord-status": "hook", "/audivia/outside-state": "up"}, []
fake = SimpleNamespace(
    get_parameters=lambda Names, **_: {
        "Parameters": [{"Name": n, "Value": saved[n]} for n in Names if n in saved]
    },
    put_parameter=lambda Name, Value, **_: saved.update({Name: Value}),
)
sys.modules["boto3"] = SimpleNamespace(client=lambda *_, **__: fake)
import check  # noqa: E402

check.time.sleep = lambda _: None
check.send = lambda hook, text: sent.append(text)


def run(*replies):
    left = list(replies)
    check.alive = lambda: left.pop(0)
    check.handler({})
    assert not left, "확인한 횟수가 달라요"


run(True)
run(False, False, True)  # 배포할 때처럼 잠깐 끊긴 것은 알리지 않아요
assert sent == []
run(False, False, False)
run(False)  # 계속 꺼져 있어도 한 번만 알려요
assert sent == [check.DOWN]
run(True)
run(True)
assert sent == [check.DOWN, check.UP]


def broken(hook, text):
    raise OSError


check.send, works = broken, check.send
try:
    run(False, False, False)
except OSError:
    pass
check.send = works
run(False, False, False)  # 보내지 못한 알림은 다음에 다시 보내요
assert sent[2:] == [check.DOWN]
check.handler({"test": True})
assert sent[-1] == check.TEST
print("통과")
