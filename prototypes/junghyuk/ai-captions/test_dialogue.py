"""dialogue.py를 가짜 답으로 시험한다. 구글에는 아무것도 보내지 않는다.

python test_dialogue.py
"""

import json
import sys

sys.dont_write_bytecode = True
import dialogue as D  # noqa: E402


def cue(start, end, text, **more):
    return {"startMs": start, "endMs": end, "text": text, "cueType": "dialogue", "speaker": None} | more


def word(start, stop, who="1-spk:0"):
    return {"startMs": start, "endMs": stop + 300, "stopMs": stop, "speaker": who}


# 짧게 주고받는 두 줄은 함께 보이고 둘 다 "- "가 붙는다
two = [cue(0, 1000, "뭐 하고 계세요?"), cue(1200, 2200, "안녕하세요.", turn=True)]
D.settle(two, [word(0, 900), word(1200, 1900)])
assert [(c["endMs"], c.get("turn")) for c in two] == [(1900, True), (2200, True)], two
# 한참 뒤에 말하면 묶지 않는다. 바뀐 줄에만 붙는다
two = [cue(0, 1000, "뭐 하고 계세요?"), cue(3000, 4000, "안녕하세요.", turn=True)]
D.settle(two, [word(0, 900), word(3000, 3900)])
assert two[0]["endMs"] == 1000 and "turn" not in two[0]
# 세 번째 줄이 나오면 첫 줄은 사라진다. 다만 1초는 보인다
three = [cue(0, 2000, "하나"), cue(1100, 2500, "둘"), cue(1500, 3000, "셋"), cue(1600, 3000, "넷")]
D.settle(three, [word(0, 1900), word(1100, 1400), word(1500, 1550), word(1600, 2500)])
assert [c["endMs"] for c in three][:2] == [1500, 2100], three
# 1초 안에 셋이 몰리면 세 번째 줄이 첫 줄이 사라질 때 나온다. 순서와 1초는 지킨다
rush = [cue(i * 100, i * 100 + 1000, "네") for i in range(5)]
D.spread(rush)
assert [(c["startMs"], c["endMs"]) for c in rush] == [(0, 1000), (100, 1100), (1000, 2000), (1100, 2100), (2000, 3000)], rush
# 늦춘 줄의 단어는 내보낼 때만 줄 안으로 맞춘다. 그 전에는 원래 시각으로 말한 사람을 찾는다. 앞 단어는 줄 밖, 뒤 단어는 줄의 시작에 걸쳤다
late = [cue(1000, 2000, "네 그래요", words=[{"text": "네", "startMs": 200, "endMs": 500}, {"text": "그래요", "startMs": 500, "endMs": 1300}])]
assert D.runs(late, [word(200, 400, "1-spk:7")])[0][0] == "1-spk:7"
D.within(late)
assert [(w["startMs"], w["endMs"]) for w in late[0]["words"]] == [(1000, 1001), (1000, 1300)], late
after = [cue(0, 1000, "가 나", words=[{"text": "가", "startMs": 100, "endMs": 1200}, {"text": "나", "startMs": 1200, "endMs": 1500}]), cue(2000, 3000, "단어 없음")]
D.within(after)
assert [(w["startMs"], w["endMs"]) for w in after[0]["words"]] == [(100, 1000), (999, 1000)] and "words" not in after[1], after
inside = [cue(0, 1000, "네", words=[{"text": "네", "startMs": 100, "endMs": 900}])]
D.within(inside)
assert inside[0]["words"] == [{"text": "네", "startMs": 100, "endMs": 900}]
# 두 줄짜리 자막은 다음 자막과 함께 두지 않는다. 20자를 읽을 1.43초까지만 다음 자막이 기다린다. 떨어지면 뒤 자막 때문에 붙인 "- "도 뗀다
wide_pair = lambda text: [cue(0, 1000, text), cue(1200, 2200, "안녕하세요.", turn=True)]  # noqa: E731
long = wide_pair("가" * 20)
D.settle(long, [word(0, 900), word(1200, 1900)])
assert long[0]["endMs"] == long[1]["startMs"] == 1429 and not long[0].get("turn"), long
short = wide_pair("가" * 13)
D.settle(short, [word(0, 900), word(1200, 1900)])
assert short[0]["turn"] and short[0]["endMs"] > 1200
assert "both" not in short[0]  # 안쪽에서만 쓰는 표시는 자막에 남기지 않는다
D.borrowed(D.runs(short, [word(0, 900), word(1200, 1900, "1-spk:1")]))
short[0]["speaker"] = "남자"  # 이름표가 붙어 두 줄이 됐다
D.spread(short)
assert short[0]["endMs"] == 1200 and "turn" not in short[0], short
# 이름표 때문에 두 줄을 넘으면 낱말 사이에서 나눈다
said = [{"text": "가" * 9, "startMs": i * 900, "endMs": i * 900 + 900} for i in range(3)]
parts = D.fold([cue(0, 2700, " ".join(["가" * 9] * 3), words=said, speaker="목소리", turn=True)])
assert [(c["startMs"], c["endMs"], c.get("speaker"), len(c["words"])) for c in parts] in ([(0, 900, "목소리", 1), (900, 2700, None, 2)], [(0, 1800, "목소리", 2), (1800, 2700, None, 1)]), parts
# 뒤가 비어 있으면 2초까지 남긴다. 말이 그치고 1.5초를 넘기지 않고, 나오는 때는 그대로다
def line(start, end, text="네", **more):
    return cue(start, end, text, words=[{"text": text, "startMs": start, "endMs": end}], **more)


def left(*cues):
    D.linger(list(cues))
    return [(c["startMs"], c["endMs"], c.get("turn", False)) for c in cues]


assert left(line(0, 1000), line(9000, 9300)) == [(0, 2000, False), (9000, 10800, False)]
assert left(line(0, 1000, "가" * 16), line(9000, 10000)) == [(0, 2286, False), (9000, 11000, False)]  # 긴 줄은 더 오래
assert left(line(0, 3000), line(3000, 4000)) == [(0, 3000, False), (3000, 5000, False)]  # 이미 긴 줄은 그대로
assert left(line(0, 1000), line(1000, 2000), line(1500, 2500)) == [(0, 1500, False), (1000, 3000, False), (1500, 3500, False)]  # 세 번째 줄이 나오면 첫 줄은 사라진다
assert left(line(0, 1000, "가" * 20), line(1000, 2000)) == [(0, 1000, False), (1000, 3000, False)]  # 합쳐서 두 줄을 넘으면 함께 두지 않는다
assert left(line(0, 1000), line(1000, 2000, turn=True)) == [(0, 2000, True), (1000, 3000, True)]  # 다른 사람의 말과 함께 보이면 둘 다 "- "
assert left(line(0, 1000), line(1000, 2000), line(2500, 3500, turn=True)) == [(0, 2000, False), (1000, 3000, False), (2500, 4500, True)]  # 같은 사람이 이어 말한 줄에는 "- "를 붙이지 않는다. 딴 사람의 말로 읽힌다
assert [x[2] for x in left(line(0, 1000), line(1500, 2500), line(3000, 4000, turn=True))] == [False, False, True]  # 0.5초 쉬고 이어 말해도 앞줄이 2초까지 남아 붙어 보인다
assert left(line(0, 1000), line(6000, 7000), line(7500, 8500, turn=True)) == [(0, 2000, False), (6000, 8000, True), (7500, 9500, True)]  # 앞줄이 사라진 뒤에 나온 줄에는 붙인다
going = [cue(0, 1000, "가"), cue(1000, 2300, "나"), cue(2000, 3000, "다", turn=True)]
D.spread(going)
assert [c.get("turn", False) for c in going] == [False, False, True], going
assert left() == []
# 빠른 말은 읽을 만큼 더 두되, 말이 그치고 1초를 넘기지 않는다
fast = [cue(0, 1000, "가" * 28)]
D.settle(fast, [word(0, 900)])
assert fast[0]["endMs"] == 1900

# 가사: 음악은 크고 말은 없는데 글이 있다. 외마디 한 줄은 아니다
heard = {"music": [0.6] * 20, "sing": [0.05] * 20, "talk": [0.0] * 20}
pair = [cue(0, 2000, "가사 하나"), cue(3000, 5000, "가사 둘")]
assert D.songs(pair, heard, 500) == 2 and pair[0]["song"] and D.songs([cue(0, 2000, "어어어")], heard, 500) == 0
assert D.songs([cue(0, 2000, "말"), cue(3000, 5000, "말")], heard | {"talk": [0.5] * 20}, 500) == 0

# 가사 사이에 낀 빠른 줄은 말로 들려도 가사다. 그 사이에 음악이 끊기면 아니다
three = lambda: [cue(0, 2000, "가사"), cue(2500, 4500, "빠른 가사"), cue(5000, 7000, "가사")]  # noqa: E731
talk = {"talk": [0.0] * 5 + [0.5] * 4 + [0.0] * 11}
assert D.songs(three(), heard | talk, 500) == 3
assert D.songs(three(), heard | talk | {"music": [0.6] * 5 + [0.0] * 4 + [0.6] * 11}, 500) == 2
mixed = [cue(i * 4000, i * 4000 + 3000, "말") for i in range(6)]  # 배경음악이 깔린 말: 여섯 줄 중 두 줄만 노래로 들린다
bed = {"music": [0.8] * 60, "sing": [0.05 if i // 8 in (1, 4) else 0.0 for i in range(60)], "talk": [0.01] * 60}
assert D.songs(mixed, bed, 500) == 0 and not any("song" in c for c in mixed)
tail = [cue(i * 4000, i * 4000 + 3000, "말") for i in range(9)]  # 노래 세 줄 뒤에 음악만 이어지고 말을 한다: 두 줄까지만 넓힌다
assert D.songs(tail, {"music": [0.8] * 80, "sing": [0.3 if i < 24 else 0.0 for i in range(80)], "talk": [0.01] * 80}, 500) <= 5

# 화면 밖 사람: 보이지 않을 때만, 이어지는 같은 이름표는 한 번만
back = lambda see, voice, p=0.95: {"see": {"noul": see}, "voice": {"probabilities": {voice: p, "many": 1 - p}}}  # noqa: E731
cues = [cue(i * 2000, i * 2000 + 1500, f"말 {i}") for i in range(6)]
said = [word(i * 2000, i * 2000 + 1000, who) for i, who in enumerate(("1-a", "1-b", "1-a", "1-c", "1-c", "2-a"))]
groups = D.runs(cues, said)
assert [(w, len(r)) for w, r in groups] == [("1-a", 1), ("1-b", 1), ("1-a", 1), ("1-c", 2), ("2-a", 1)]
assert D.name_voices(groups, [back(0.1, "woman"), back(0.9, "man"), back(0.1, "woman"), back(0.05, "woman"), None]) == 2
assert [c["speaker"] for c in cues] == ["여자", None, "여자", None, None, None]
assert D.name_voices([("1-a", [cue(0, 1000, "말")])], [back(0.1, "man", 0.55)]) == 1  # 어느 목소리인지 모르면 "목소리"
row = cue(0, 1000, "말")
D.name_voices([("1-a", [row])], [back(0.1, "man", 0.55)])
assert row["speaker"] == "목소리" and D.looks([cue(0, 1000, "말")]) == [200, 900]

# 조각이 바뀌는 자리에서 같은 목소리가 바로 이어지면 앞사람이 계속 말하는 것이다. 화면이 바뀌어도 다시 붙이지 않는다
two = [("1-a", [cue(0, 1000, "말")]), ("2-a", [cue(1500, 2500, "말")]), ("3-a", [cue(9000, 9900, "말")])]
assert D.name_voices(two, [back(0.9, "man"), back(0.05, "man"), back(0.05, "man")]) == 1 and [r[0]["speaker"] for _, r in two] == [None, None, "남자"]

# 한 번호에 남자와 여자가 섞였으면 남녀를 적지 않는다
mix = [("1-a", [cue(i * 5000, i * 5000 + 900, "말")]) for i in range(3)]
assert D.name_voices(mix, [back(0.9, "man", 0.95), back(0.9, "man", 0.95), back(0.1, "woman", 0.83)]) == 1 and mix[2][1][0]["speaker"] == "목소리"

# 짧은 "네"는 화면 속 사람의 말로 잘못 보기 쉽다. 같은 사람의 다른 답이 화면 밖이면 따라간다(steady)
short = lambda: [("1-a", [cue(i * 9000, i * 9000 + 900, "네")]) for i in range(3)] + [("1-b", [cue(5000 + i * 9000, 5900 + i * 9000, "말")]) for i in range(1)]  # noqa: E731
answers = [back(0.1, "woman"), back(0.6, "woman"), back(0.05, "woman"), back(0.9, "man")]
rows = short()
D.name_voices(rows, answers)
assert rows[1][1][0].get("speaker") is None and rows[0][1][0]["speaker"] == "여자"  # 앞에서 붙였으니 되풀이하지 않는다
mixed = [rows[0], rows[3], rows[1], rows[2]]
for _, r in mixed:
    r[0].pop("speaker", None)
order = [answers[0], answers[3], answers[1], answers[2]]
assert D.name_voices(mixed, order) == 2 and mixed[2][1][0]["speaker"] == "여자"
for _, r in mixed:
    r[0].pop("speaker", None)
D.ON.discard("steady")
assert D.name_voices(mixed, order) == 2 and "speaker" not in mixed[2][1][0] and mixed[3][1][0]["speaker"] == "여자"
D.ON.add("steady")

# 말한 사람을 끝까지 잇기: 조각이 달라도 늘 화면 밖이던 사람의 짧은 "네"는 화면 밖이고, 조각이 바뀔 때 사람도 바뀌면 "- "다
far = [("1-a", [cue(0, 900, "네")]), ("1-b", [cue(1000, 3000, "말")]), ("2-a", [cue(9000, 9900, "네")]), ("2-b", [cue(10000, 12000, "말")]), ("3-a", [cue(20000, 20900, "네")])]
heard = [word(0, 500, "1-x"), word(1000, 2900, "1-y"), word(9000, 9500, "1-x"), word(10000, 11900, "1-y"), word(20000, 20500, "1-x")]
who = D.persons(far, heard)
assert who == ["1-x", "1-y", "1-x", "1-y", "1-x"] and D.persons(far[:1], []) == [None]
assert D.bridge(far, who) == 2 and [bool(r[0].get("turn")) for _, r in far] == [False, False, True, False, True]
said = [back(0.8, "woman"), back(0.9, "man"), back(0.1, "woman"), back(0.9, "man"), back(0.1, "woman")]
assert D.name_voices(far, said, who) == 3 and far[0][1][0]["speaker"] == "여자"
for _, r in far:
    r[0].pop("speaker", None)
assert D.name_voices(far, said) == 2 and "speaker" not in far[0][1][0]  # 잇지 못했으면 조각 안의 답만 본다

# 기계가 내는 안내는 "기계음"
row = [("1-a", [cue(0, 900, "말")])]
D.name_voices(row, [back(0.1, "machine", 0.8)])
assert row[0][1][0]["speaker"] == "기계음"

# 늦는 줄: 같은 사람의 짧은 대답은 묶고, 다른 사람의 말은 묶지 않는다
quick = lambda: [dict(cue(t, t + 300, x), words=[{"text": x, "startMs": t, "endMs": t + 300}]) for t, x in ((0, "네."), (700, "아,"), (1300, "예."))]  # noqa: E731
same = [word(t, t + 300, "1-a") for t in (0, 700, 1300)]
assert [c["text"] for c in D.ease(quick(), same)] == ["네. 아, 예."]
assert len(D.ease(quick(), [same[0], word(700, 1000, "1-b"), same[2]])) == 3 and len(D.ease(quick())) == 3

# 외국어: 묶어서 옮기고, 줄 수가 다르면 원래 글을 둔다
assert not D.foreign("LED 있죠.") and not D.foreign("좀 도와줄 my friend.") and D.foreign("네, they liked me") and D.foreign("Привет")
assert D.foreign("So if we carry") and D.foreign("ありがとう") and not D.foreign("VR 테스트라서 그런 겁니다") and not D.foreign("20 10") and not D.foreign("네.")
cues = [cue(0, 1000, "안녕"), cue(1000, 2000, "I think", words=[1]), cue(2000, 3000, "it is fine."), cue(3000, 4000, "네"), cue(4000, 5000, "Goodbye")]
assert [len(b) for b in D.blocks(cues)] == [2, 1]


def answer(*parts):
    got = {"sentences": [{"from": a, "to": b, "korean": t, "language": "영어"} for a, b, t in parts]}
    return {"steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps(got, ensure_ascii=False)}]}]}


def write(body, check, i):
    reply = [answer((1, 2, "저는 괜찮다고 생각해요.")), answer((1, 2, "잘 가요"))][i]
    check(reply)
    return reply


new, done, bad = D.translate(cues, write)  # 두 번째 답은 없는 줄 번호를 말해서 버린다
assert (done, len(bad)) == (2, 1) and [c["text"] for c in new] == ["안녕", "저는 괜찮다고 생각해요.", "네", "Goodbye"]
assert (new[1]["startMs"], new[1]["endMs"], new[1]["original"], new[1]["language"]) == (1000, 3000, "I think it is fine.", "영어")
assert "words" not in new[1] and "original" not in new[3] and cues[1]["text"] == "I think"
again, done, bad = D.translate(new, lambda body, check, i: answer((1, 1, "잘 가요")))  # 남은 묶음만 다시 묻는다
assert (done, bad) == (1, []) and [c["text"] for c in again] == ["안녕", "저는 괜찮다고 생각해요.", "네", "잘 가요"]
# 옮긴 글 다시 보기: 의심스러운 문장만 다시 쓰고, 나아졌을 때만 바꾼다
sure = lambda p: {k: {"noul": p} for k in D.DOUBTS}  # noqa: E731
judge = lambda bodies: [sure(0.9 if "틀림" in b["input"][0]["text"] else 0.1) for b in bodies]  # noqa: E731
asked = []


def fixer(body, check, i):
    asked.append(body["input"][0]["text"])
    got = {"fixes": [{"number": 2, "korean": "고침" if len(asked) > 1 else "또 틀림"}, {"number": 1, "korean": "묻지 않은 문장"}]}
    return {"steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps(got, ensure_ascii=False)}]}]}


rows = [("a", "맞음", 9), ("b", "틀림", 9), ("c", "맞음", 9)]
assert D.review(rows, fixer, judge) == ["맞음", "고침", "맞음"] and len(asked) == 2 and asked[0].count("의심: ") == 1
assert D.review(rows, fixer, lambda bodies: [None] * len(bodies)) == ["맞음", "틀림", "맞음"] and len(asked) == 2  # 답이 없으면 그대로 둔다

# 빠지거나 겹친 줄, 옮기지 않은 문장은 받지 않는다
for wrong in ([(1, 1, "가")], [(1, 2, "가"), (2, 3, "나")], [(2, 3, "가")], [(1, 3, "I think")]):
    try:
        D.read(answer(*wrong), 3)
    except D.G.GeminiError:
        continue
    raise AssertionError(wrong)
# 긴 문장은 원래 말하던 시간 안에서 나뉘고, 이름표와 "- "는 첫 자막에만 남는다
long = [cue(0, 4000, "I saw a cat", turn=True, speaker="남자"), cue(4000, 8000, "who had a hat.")]
new, _, _ = D.translate(long, lambda body, check, i: answer((1, 2, "저는 어느 날 길을 걷다가 모자를 쓰고 있는 한 고양이를 우연히 만났습니다.")))
assert len(new) > 1 and new[0]["startMs"] == 0 and new[-1]["endMs"] == 8000 and all(a["endMs"] == b["startMs"] for a, b in zip(new, new[1:])), new
assert new[0]["speaker"] == "남자" and new[0]["turn"] and not any("speaker" in c or "turn" in c for c in new[1:]) and all(D.wide(c["text"]) <= 32 for c in new)
# 한국어 줄에 남은 외국어 부분만 옮긴다
mixed = [{"startMs": 0, "endMs": 3000, "cueType": "dialogue", "text": "같이 가실 my helper.", "words": [{"text": t, "startMs": i * 500, "endMs": i * 500 + 400} for i, t in enumerate("같이 가실 my helper.".split())]},
         {"startMs": 4000, "endMs": 5000, "cueType": "dialogue", "text": "빈칸에 mydata를 적어 줘"}, {"startMs": 6000, "endMs": 7000, "cueType": "dialogue", "text": "So if we carry"}, {"startMs": 8000, "endMs": 9000, "cueType": "dialogue", "text": "밀가루 2kg 있죠."}]  # fmt: skip
assert [part for _, part in D.leftover(mixed)] == ["my helper.", "mydata를"]
back = lambda *a: {"status": "completed", "steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps({"parts": [{"number": i, "korean": k} for i, k in enumerate(a, 1)]})}]}]}  # noqa: E731
same = json.loads(json.dumps(mixed))
assert D.patch(same, lambda body, check, i: back("하나뿐"))[1] and same == mixed  # 답이 모자라면 하나도 바꾸지 않는다
assert D.patch(same, lambda body, check, i: back("제 도우미분", "mydata를")) == ([("my helper.", "제 도우미분.")], [])
assert same[0]["text"] == "같이 가실 제 도우미분." == " ".join(w["text"] for w in same[0]["words"]) and same[1:] == mixed[1:] and same[0]["words"][:2] == mixed[0]["words"][:2]
assert D.patch(mixed[2:], None) == ([], [])  # 섞인 말이 없으면 묻지 않는다
print("모두 통과")
