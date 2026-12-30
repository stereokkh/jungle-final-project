"""끊을 자리의 확률을 묻고 줄에 쓰는지 시험한다. 구글에는 아무것도 보내지 않는다. python test_line_odds.py"""

import sys

sys.dont_write_bytecode = True
import line_breaks as B
import line_odds as O
import transcribe as W

assert "numpy" not in sys.modules and "av" not in sys.modules  # 서버 램이 작다


def say(text, who="1", start=0):
    return [{"text": t, "startMs": start + i * 300, "endMs": start + i * 300 + 300, "stopMs": start + i * 300 + 300, "speaker": who} for i, t in enumerate(text.split())]


text = "우리 민아 야 오늘은 정말 맛있는 바다의 노래 쿠키 하나를 꺼내서 다 같이 먹어 볼까 하는 생각이 들었습니다."
words = say("짧은 말.") + say(text, "2", 1000)
(only,) = W.long_sentences(words)  # 짧은 말은 묻지 않는다
assert [t for t, _ in only][:3] == ["우리", "민아야", "오늘은"] and [i for _, i in only][:4] == [2, 3, 5, 6], only  # 한 낱말이 된 "민아야"만큼 번호가 밀리지 않는다
assert all(words[i]["text"] == t for t, i in only if t != "민아야")

sent, noted = [], []
want, broken = {"쿠키"}, False


def send(body, key, until):
    sent.append(body)
    if broken:
        return {"error": "HTTP 429"}
    said = {f"s{n}g{i}": w for n, line in enumerate(body["input"][0]["text"].split("\n\n")[1].split("\n")) for i, w in enumerate(line.split(": ", 1)[1].split()[2::2], 1)}  # 자리마다 그 뒤의 낱말
    return {"reply": {"answers": {k: {"noul": 0.95 if said[k] in want else 0.05} for k in body["questions"]}}}


O.Q.send, O.Q.note = send, lambda model, n: noted.append((model, n))
asks = O.gaps([t for t, _ in only])  # 붙는 말은 묻지 않는다
assert 0 < len(asks) < len(only) - 1 and O.gaps(["바다의", "노래", "쿠키"]) == [2]
got, bad = O.add(words, "k")
assert not bad and len(sent) == 1 and noted == [("gemini-decision-2", 1)]
assert sent[0]["input"][0]["type"] == "text" and len(sent[0]["input"]) == 1 and len(sent[0]["questions"]) == len(asks)  # 글만 보낸다
assert [w["text"] for w in got if w.get("split") == 0.95] == ["쿠키"] and sum("split" in w for w in got) == len(asks)
lines = [t for *_, t in W.to_lines(got)]
assert any(t.startswith("쿠키") for t in lines) and not any(t.startswith("쿠키") for *_, t in W.to_lines(words)), lines  # 규칙만으로는 여기서 끊지 않는다
assert "".join(lines).replace(" ", "") == "".join(w["text"] for w in words)
want = {"노래"}  # "바다의" 뒤는 붙는 말이라 확률이 높아도 끊지 않는다
assert not any(t.startswith("노래") for *_, t in W.to_lines(O.add(words, "k")[0]))

broken = True  # 답을 못 받으면 지금의 낱말 규칙과 같은 줄이 나온다
got, bad = O.add(words, "k")
assert bad == ["HTTP 429"] and got == words and W.to_lines(got) == W.to_lines(words)
assert O.add([], "k") == ([], []) and O.add(say("짧은 말."), "k")[1] == []

broken, sent[:] = False, []  # 말이 많은 영상: 요청마다 ASKS자리까지, 남은 1분 한도에 드는 만큼만 묻고 기다리지 않는다
many = [w for n in range(120) for w in say(text, str(n), n * 10000)]
got, bad = O.add(many, "k", 20000)
count = sum(len(b["questions"]) for b in sent)
assert all(len(b["questions"]) <= O.ASKS for b in sent) and O.Q.BUDGET - 20000 - O.ASKS * O.EACH < count * O.EACH <= O.Q.BUDGET - 20000, count
assert bad and "낱말 규칙" in bad[0] and sum("split" in w for w in got) == count
assert "split" not in str(O.add(many, "k", O.Q.BUDGET)[0])  # 남은 한도가 없으면 아무것도 묻지 않는다

assert B.place([(" 가나", 0, 1), (" 다라", 1, 2)], [None, 1.0]) == []  # 한 줄에 들어가면 확률이 높아도 끊지 않는다
print("모두 통과")
