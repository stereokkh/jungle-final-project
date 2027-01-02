"""live_lines.py 시험. 구글에 보내지 않는다. 구글 대신 정해 둔 말을 주는 가짜를 쓴다."""

import sys
import time

sys.dont_write_bytecode = True
import live_lines as L  # noqa: E402

START, END = "ACTIVITY_START", "ACTIVITY_END"


def act(talk, kind, at, base=0.0):
    talk.hear(0, base, {"voiceActivity": {"type": kind, "audioOffset": f"{at}s"}})


def say(talk, now, text, final=True):
    talk.given = round(now * L.RATE)
    talk.show({"at": 999, "text": text, "final": final})  # at은 도착한 때라 쓰지 않는다


said = lambda talk: [(c["text"], c["startMs"], c["endMs"]) for c in talk.cues(0)]  # noqa: E731

# 글이 도착한 때(5초)가 아니라 말한 때(2~4초)에 놓는다. 끝은 0.8초 더 띄운다
talk = L.Talk()
act(talk, START, 2.0)
say(talk, 5.0, "안녕하세요 여러분.")
act(talk, END, 4.0)
assert said(talk) == [("안녕하세요 여러분.", 2000, 4800)], said(talk)
(c,) = talk.cues(0)
assert c["cueType"] == "dialogue" and c["id"] > L.FIRST and talk.fresh is False

# 새 연결의 때는 그 연결이 시작한 때부터 센다. 앞줄은 뒷줄이 시작하면 내려간다. 짧은 말의 끝은 줄 나누기(transcribe.py)가 0.1초 당긴다
act(talk, START, 0.5, base=4.0)
say(talk, 7.0, "반갑습니다.")
act(talk, END, 2.0, base=4.0)
assert said(talk) == [("안녕하세요 여러분.", 2000, 4500), ("반갑습니다.", 4500, 6700)], said(talk)

# 낱말마다 말한 때가 함께 오면(AWS) 그때에 놓는다. 글자 수로 펴면 둘째 줄이 3초가 아니라 1.8초에 뜬다
told = lambda words, final=True: {"serverContent": {"inputTranscription" if final else "interimInputTranscription": {"text": " ".join(t for t, *_ in words), "words": words}}}  # noqa: E731
talk, words = L.Talk(), [("반갑습니다.", 0.0, 0.8), ("오늘은", 3.0, 3.4), ("비가", 3.4, 3.7), ("와요.", 3.7, 4.1)]
act(talk, START, 10.0)
talk.hear(0, 10.0, told(words))
say(talk, 15.0, "반갑습니다. 오늘은 비가 와요.")
act(talk, END, 14.1)
assert [(t, a) for t, a, _ in said(talk)] == [("반갑습니다.", 10000), ("오늘은 비가 와요.", 13000)], said(talk)
assert [w["startMs"] for w in L.timed("비가 와요.", words, 3)] == [3400, 3700] and L.timed("눈이 와요.", words, 3) == [] and L.timed("네", [], 3) == [] and L.timed("...", words, 3) == []
again = [("네.", 1.0, 1.2), ("좋아.", 2.0, 2.4), ("네.", 5.0, 5.2)]
assert L.timed("네.", again, 0.9)[0]["startMs"] == 1000 and L.timed("네.", again, 4.0)[0]["startMs"] == 5000  # 되풀이한 말은 가까운 쪽

# 같은 말이 낱말의 때 없이 다시 오면 앞말의 때를 쓰지 않는다
talk = L.Talk()
talk.hear(0, 0.0, told([("네.", 1.0, 1.5)]))
talk.hear(0, 0.0, {"serverContent": {"inputTranscription": {"text": "네.", "words": []}}})
assert talk.said == []

# 짧은 말의 임시 글은 놓지 않는다. 5초 넘게 이어지면 임시 글을 놓고, 확정 글이 오면 같은 번호로 바꾼다
talk = L.Talk()
act(talk, START, 1.0)
say(talk, 3.0, "오늘은 날씨가", final=False)
assert talk.rows == []
say(talk, 7.0, "오늘은 날씨가 아주 말고 좋아서", final=False)
before = [r["id"] for r in talk.rows]
say(talk, 8.0, "오늘은 날씨가 아주 맑고 좋아서")
assert before and [r["id"] for r in talk.rows][: len(before)] == before and "맑고" in "".join(r["text"] for r in talk.rows)
assert talk.sure == len(talk.rows)

# 두 시간을 들어도 2분치만 남고, 번호가 겹치지 않는다
talk = L.Talk()
for k in range(1000):
    act(talk, START, k * 7.0)
    say(talk, k * 7.0 + 3, "안녕하세요 여러분.")
    act(talk, END, k * 7.0 + 2)
    rows = talk.cues(k * 7000 + 3000)
    assert len({c["id"] for c in rows}) == len(rows) <= 20 and all(c["startMs"] < c["endMs"] for c in rows)
assert len(talk.rows) <= 20


# 소리는 넣은 그대로 구글에 간다. 구글이 멈춰도 넣는 쪽은 기다리지 않는다
def fake(blocks, show, hear):
    got.append(b"".join(blocks))
    raise OSError("끊김")


got: list[bytes] = []
L.live_talk.run, real = fake, L.live_talk.run
talk = L.Talk().start()
sound = bytes(range(256)) * 50
talk.feed(sound)
talk.close()
until = time.monotonic() + 5
while talk.on and time.monotonic() < until:
    time.sleep(0.01)
assert not talk.on and got == [sound] and talk.given == len(sound)
talk.feed(sound)  # 멈춘 뒤에는 쌓지 않는다
assert talk.box.empty()

# 많이 밀리면 앞의 소리를 조용한 소리로 바꾼다. 길이는 그대로라 때가 어긋나지 않는다
talk = L.Talk()
talk.feed(b"\x01" * (L.MOST + 10) * L.RATE)
talk.close()
L.time.sleep, sleep = lambda _: None, L.time.sleep
out = b"".join(talk._blocks())
L.time.sleep, L.live_talk.run = sleep, real
assert len(out) == (L.MOST + 10) * L.RATE and out.count(b"\x01") == 5 * L.RATE

print("live_lines 시험 통과")
