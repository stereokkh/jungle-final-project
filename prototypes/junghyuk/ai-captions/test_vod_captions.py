"""vod_captions.py를 가짜 답으로 시험한다. 구글에는 아무것도 보내지 않는다.

python test_vod_captions.py
"""

import json
import sys
import tempfile
import wave
from pathlib import Path

sys.dont_write_bytecode = True
import vod_captions as V  # noqa: E402

D, N, Q, G = V.D, V.N, V.Q, V.G


def row(start, group, text, show=True):
    return {"startMs": start, "endMs": start + 500, "group": group, "text": text, "show": show, "cueType": "sfx"}


door, glass, bell = row(5000, "door", "철문이 열린다"), row(5000, "break", "유리 깨지는 소리"), row(9000, "bell", "띵 하는 종소리")
laugh = row(2000, "laugh", "크게 웃는 소리")
# 여러 벌에서 같은 소리는 한 줄이 되고 시각은 가운데값이다. 이름 없는 줄과 숨긴 줄(작거나 얌넷이 못 들음)은 빠진다
got = V.gather([[door, row(5000, "none", "효과음")], [row(5400, "door", "문소리"), glass], [row(5300, "door", "문"), bell | {"show": False}]])
assert [(r["startMs"], r["endMs"], r["text"]) for r in got] == [(5000, 5500, "유리 깨지는 소리"), (5300, 5800, "철문이 열린다")]
assert V.gather([[door], [row(9000, "door", "문")]]) == [door, row(9000, "door", "문")]  # 1초 넘게 떨어진 같은 소리는 두 줄이다

# 숨소리 앞의 꾸미는 말은 하나만 남긴다. 하나뿐이면 감정 말도 두고, 숨소리가 아닌 줄은 건드리지 않는다
words = {"겁에 질려 길게 내쉬는 숨소리": "길게 내쉬는 숨소리", "떨리며 내쉬는 거친 숨소리": "내쉬는 거친 숨소리", "긴장해서 떨리는 숨소리": "떨리는 숨소리", "가쁘고 떨리는 숨소리": "떨리는 숨소리",
         "긴장한 듯 내쉬는 숨소리": "내쉬는 숨소리", "놀라 헉 하고 숨 들이켜는 소리": "놀라 숨 들이켜는 소리", "답답한 듯 한숨 쉬는 소리": "답답한 듯 한숨 쉬는 소리", "숨을 들이켜는 소리": "숨을 들이켜는 소리", "겁에 질려 길게 지르는 비명": "겁에 질려 길게 지르는 비명"}
assert [r["text"] for r in V.gather([[row(i * 9000, "body", w) for i, w in enumerate(words)]])] == list(words.values())

# 콕 집어 묻는 자리: 시작 5초의 소리를 4.7~6.5초, 4.5~6.0초, 3.5~7.0초에서 듣고, 0.15초 옮겨 한 번 더 듣는다. 소리 파일(10초)을 넘지 않는다
clips, said = [], {}
Q._clip = lambda sound, a, b: clips.append((a, b)) or {"type": "audio", "data": "", "mime_type": "audio/mp3"}
Q.note = lambda model, times: None


def answer(body, key, until):
    """그 묶음의 소리가 난다고 할 확률이 said다. 숫자 여럿이면 차례로 쓴다"""
    kind = next(iter(body["questions"]))
    if kind == "from":  # 장면에서 난 소리인지
        return {"error": "HTTP 429"} if said[kind] is None else {"reply": {"answers": {kind: {"probabilities": {"real": said[kind]}}}}}
    p = said[kind].pop(0) if isinstance(said[kind], list) else said[kind]
    return {"error": "HTTP 503"} if p is None else {"reply": {"answers": {k: {"noul": p if k == kind else 0.0} for k in body["questions"]}}}


slept, replies, takes, heard = [], [], [], [{}]
V.time.sleep, Q.rest, N.read_key = slept.append, lambda: 70, lambda: "abc"
Q.send = answer


def name_all(sound, places, speech, key, model, take):
    takes.append(take)
    return {"rows": [dict(laugh), door | {"group": "steps", "text": "발소리"}], "batches": [{"error": e} if e else {} for e in replies[take].pop(0)]}


N.name_all = name_all
N.listen = lambda sound: heard[0]
with tempfile.TemporaryDirectory() as folder:
    G.DATA, sound = Path(folder), Path(folder, "demo-drama.pcm")
    sound.write_bytes(bytes(G.SR * 2 * 10))
    said["door"] = 0.9
    assert V.confirm(sound, [door], "abc") == [door] and slept == [70]
    assert sorted(clips) == sorted([(4700, 6500), (4500, 6000), (3500, 7000), (4850, 6650), (4650, 6000), (3650, 7000)])
    clips.clear()
    assert V.confirm(sound, [row(9500, "door", "문")], "abc") and max(b for _, b in clips) == 10000
    said["door"], said["break"] = [0.9, 0.6] * 3, [0.9, 0.55] * 3  # 평균 0.75는 내고 0.725는 내지 않는다
    assert V.confirm(sound, [door, glass], "abc") == [door]
    said["door"] = [0.9, None] * 3  # 절반은 답이 없어도 있는 답으로 정한다. 그보다 적으면 멈춘다. 답이 없는 것을 "안 난다"로 읽으면 맞는 자막이 조용히 사라진다
    assert V.confirm(sound, [door], "abc") == [door]
    said["door"] = [0.9, None, None, None, 0.9, None]
    try:
        V.confirm(sound, [door], "abc")
        raise AssertionError("답이 모자란데 자막을 정했다")
    except SystemExit as e:
        assert "답하지 않은" in str(e)
    said["door"] = 0.9
    Path(folder, "demo-drama.transcribe.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\n안녕\n", encoding="utf-8")
    Path(folder, "demo-drama.transcribe.json").write_text("[]", encoding="utf-8")

    said.clear(), said.update(laugh=0.9)  # 내지 않을 소리(발소리)는 확인도 묻지 않는다. 물으면 여기서 멈춘다
    def make(slow, yam={}):  # noqa: B006
        """slow는 느린 모델이 들은 벌마다의 답이다. 벌마다 요청 셋의 오류를 다시 물을 때까지 차례로 적는다"""
        slept.clear(), takes.clear()
        replies[:], heard[0] = slow, yam
        try:
            return [r["text"] for r in V.make(sound)["rows"]]
        except SystemExit as e:
            return str(e)

    ok, day = ["", "", ""], ["HTTP 429: limit: 20 requests per day"]
    every = [0, V.APART, 2 * V.APART, 70]  # 느린 모델은 65초씩 띄워 묻고, 빠른 모델은 확인하기 전에 1분 한도를 기다린다
    assert make([[ok], [ok], [ok]]) == ["크게 웃는 소리"] and sorted(slept) == sorted(every) and sorted(takes) == [0, 1, 2]
    assert make([[ok], [ok], [ok]], None) == ["크게 웃는 소리"]  # 얌넷이 멈춰도 자막은 나온다
    assert make([[ok], [ok], [ok]], {"laugh": [0.0] * 40}) == []  # 얌넷이 전혀 못 들은 줄은 낸 적 없는 것으로 친다
    assert make([[["HTTP 503", "", ""], ok], [ok], [ok]]) == ["크게 웃는 소리"] and sorted(slept) == sorted([*every, V.REST])
    assert make([[ok], [day], [["TimeoutError"]] * 3]) == ["크게 웃는 소리"]  # 한 벌이라도 온전하면 그것으로 만든다
    assert "빠진 부분만" in make([[["TimeoutError"]] * 3 for _ in range(3)])
    assert "오후 5시" in make([[day, ok], [day, ok], [day, ok]]) and all(len(r) == 1 for r in replies)  # 하루치를 다 썼으면 더 보내지 않는다

    # 끊을 자리의 확률은 느린 모델을 기다리는 동안 단어 파일에 더한다. 실패해도 자막은 나온다
    path, real_add = Path(folder, "demo-drama.transcribe.json"), V.O.add
    V.O.add = lambda words, key, *_: ([{"split": 0.9}], [])
    assert make([[ok], [ok], [ok]]) == ["크게 웃는 소리"] and json.loads(path.read_text(encoding="utf-8")) == [{"split": 0.9}]
    path.write_text("[]", encoding="utf-8")
    V.O.add = lambda words, key, *_: 1 / 0
    assert make([[ok], [ok], [ok]]) == ["크게 웃는 소리"] and path.read_text(encoding="utf-8") == "[]"
    V.O.add = real_add

    # 쿵 소리는 한 번 더 묻는다. 묻기 전에 1분 한도를 또 기다리고, 답이 없으면 조용히 빼지 않고 멈춘다
    keep = V.gather
    V.gather = lambda takes: [door, row(8000, "bang", "쿵 소리")]
    said.update(door=0.9, bang=0.9)
    for real, want in ((0.8, ["철문이 열린다", "쿵 소리"]), (0.5, ["철문이 열린다"])):
        said["from"] = real
        assert make([[ok], [ok], [ok]]) == want and sorted(slept) == sorted([*every, 70])
    said["from"] = None
    assert "답하지 않은" in make([[ok], [ok], [ok]])
    V.gather = keep

    # 빠른 방법: 11분마다 나눠 묻고, 답이 빠지면 한도가 빈 뒤 그 부분만 한 번 더 묻는다. 얌넷은 한 번만 듣는다
    asked, plan = [], []

    def quick(sound, key, slots, yam, category=None):
        asked.append((len(slots), yam))
        errors = plan.pop(0)
        return {"rows": [row(slots[0][0], "laugh", f"{len(asked)}")], "errors": errors, "asked": 2 if len(errors) != 1 or "day" not in errors[0] else 1, "yam": {"laugh": []}, "tokens": {Q.SHARP: 100 * len(asked)}}

    keep, Q.cut, Q.make, V.G.loudness = (Q.cut, Q.make, V.G.loudness), lambda loud: [(0, 2000), (2000, 4000), (V.PART, V.PART + 2000)], quick, lambda sound: []
    slept.clear(), plan.extend([["HTTP 503"], [], []])
    got = V.swift(sound, "abc")
    assert [r["text"] for r in got["rows"]] == ["2", "3"] and not got["errors"] and got["spent"] == 300 and len(slept) == 3
    assert asked == [(2, None), (2, {"laugh": []}), (1, {"laugh": []})]
    asked.clear(), plan.extend([["a"], ["a", "b"], []])  # 두 번 다 빠지면 덜 빠진 쪽을 쓰고 까닭을 남긴다
    got = V.swift(sound, "abc")
    assert [r["text"] for r in got["rows"]] == ["1", "3"] and got["errors"] == ["a"]
    plan.extend([["a", "b"], ["a", "b"]])
    try:
        V.swift(sound, "abc")
        raise AssertionError("하나도 못 들었는데 효과음이 없다고 했다")
    except SystemExit as e:
        assert "효과음을 듣지 못했습니다" in str(e)
    asked.clear(), plan.extend([[]])  # 먹방이면 뒷부분을 묻지 않는다
    meal, Q.meal = Q.meal, lambda yam: True
    assert not V.swift(sound, "abc")["errors"] and len(asked) == 1
    Q.meal = meal
    asked.clear(), plan.extend([[], []])  # 라이브가 켜져 있으면 90초씩만 묻는다. 라이브가 쓸 한도를 남기기 위함이다
    air, Q.on_air, Q.cut = Q.on_air, lambda: True, lambda loud: [(5000, 7000), (94_000, 96_000), (95_000, 97_000)]
    V.swift(sound, "abc")
    assert [n for n, _ in asked] == [2, 1]
    Q.on_air = air
    asked.clear(), plan.extend([["HTTP 429: requests per day"]] )  # 하루 한도면 다시 묻지 않는다
    try:
        V.swift(sound, "abc")
        raise AssertionError("하루 한도인데 자막을 만들었다")
    except G.Stop as e:
        assert len(asked) == 1 and e.code == "ai_daily_limit" and not e.again
    Q.cut = lambda loud: []  # 소리가 없는 영상
    before = len(asked)
    assert V.swift(sound, "abc", "요리") == {"rows": [], "errors": [], "spent": 0} and len(asked) == before  # 요리는 묻지 않는다
    assert V.swift(sound, "abc") == {"rows": [], "errors": [], "spent": 0, "meal": False}
    Q.cut, Q.make, V.G.loudness = keep

    # 버튼에서 부를 때(빠른 방법): 효과음을 못 만들었으면 대사만 내지 않는다. 만들었으면 남은 한도를 알려 주고 끊을 자리를 묻는다
    try:
        V.finish(path, {"errors": ["못 들음"]})
        raise AssertionError("효과음 없이 대사만 냈다")
    except SystemExit as e:
        assert str(e) == "못 들음"
    told = []
    V.O.add = lambda words, key, spent: told.append(spent) or (words, [])
    V.finish(path, {"rows": [], "spent": 300})
    assert told == [300 + V.SPARE]
    V.O.add = real_add

    # 자막 버튼에서 부를 때(느린 방법): 대사를 먼저 만들고, 효과음이 실패하면 자막 파일도 만들지 않는다
    order, out, wav = [], Path(folder, "out.json"), Path(folder, "demo-drama.wav")
    with wave.open(str(wav), "wb") as f:
        f.setparams((1, 2, G.SR, 0, "NONE", ""))
        f.writeframes(bytes(G.SR * 2 * 3))

    def slow(sound):
        order.append("효과음")
        raise SystemExit("답이 모자람")

    D.W.main, D.SLOW = lambda sound: order.append("대사"), slow
    try:
        D.make({"id": "demo", "video": str(wav), "out": str(out)})
        raise AssertionError("효과음 없이 자막을 냈다")
    except SystemExit as e:
        assert str(e) == "답이 모자람" and order == ["대사", "효과음"] and not out.exists()
print("모두 통과")
