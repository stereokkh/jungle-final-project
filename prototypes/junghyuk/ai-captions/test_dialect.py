"""dialect.py 시험. 구글에 보내지 않는다."""

import json
import sys
import tempfile
import wave
from pathlib import Path

sys.dont_write_bytecode = True
import dialect as T

G = T.G


def say(text: str, at: int = 0, step: int = 500, who: str = "1-spk:0") -> list[dict]:
    return [{"text": t, "startMs": at + i * step, "endMs": at + (i + 1) * step, "speaker": who} for i, t in enumerate(text.split())]


# 사투리 가려내기: 서로 다른 말이 둘 이상이고, 단어 수에 견줘 드물지 않아야 한다
assert T.local(say("니가 이겼노? 피아노 부산이고? 의사이고 노")) == ["니가", "이겼노", "부산이고"]
assert T.is_local(say("니가 이겼노? 그래")) and not T.is_local(say("니가 니가 그래")) and not T.is_local(say("오늘 날씨가 좋습니다"))
assert not T.is_local(say("니가 이겼노? " + "그래 " * 400)) and not T.is_local([])

# 새 글에 처음 글의 시각과 말한 사람을 붙인다
old = say("나한테 왜 그러는", 1000) + say("몰라 정말", 4000, who="1-spk:1")
new = T.place(old, "내한테 왜 그러는데 몰라 정말".split())
assert [w["text"] for w in new] == "내한테 왜 그러는데 몰라 정말".split() and [w["startMs"] for w in new][1:] == [1500, 2000, 4000, 4500], new
assert [w["speaker"] for w in new] == ["1-spk:0"] * 3 + ["1-spk:1"] * 2 and all(a["endMs"] == b["startMs"] for a, b in zip(new, new[1:]))
more = T.place(old, "나한테 왜 그러는 응 어 몰라 정말".split())  # 더 들은 말은 앞뒤 사이에 놓고, 시각은 늘 커진다
assert [w["startMs"] for w in more] == sorted({w["startMs"] for w in more}) and 2000 < more[3]["startMs"] < more[4]["startMs"] < 4000, more
assert T.place(old, "전혀 다른 이야기를 지어냈다".split()) is None and T.place([], ["말"]) is None and T.place(old, []) is None

# 긴 영상은 가장 길게 쉰 자리에서 나눈다
long = say("가 " * 200, 0, 500) + say("나 " * 200, 110_000, 500)
assert [len(r) for r in T.split(long)] == [200, 200] and T.split([]) == [] and T.split(old) == [old]
assert all(r[-1]["startMs"] - r[0]["startMs"] <= T.PIECE_SEC * 1000 for r in T.split(say("가 " * 2000, 0, 500)))

with tempfile.TemporaryDirectory() as folder:
    video, path, said = (Path(folder, n) for n in ("v.wav", "track.json", "said.json"))
    with wave.open(str(video), "wb") as f:
        f.setparams((1, 2, G.SR, 0, "NONE", ""))
        f.writeframes(bytes(G.SR * 2 * 8))
    G.read_key = lambda: "키"
    G.DATA.mkdir(parents=True, exist_ok=True)  # CI에는 아직 없다
    words = say("너는 왜 이겼노? 니가 봐라 나한테 그래", 1000)
    sfx = {"id": 1, "startMs": 500, "endMs": 1500, "cueType": "sfx", "text": "[문소리]"}
    asked, sys.argv = [], ["dialect.py", str(video), str(path), str(said)]

    def run(words: list[dict], answer) -> tuple[dict, list[dict]]:
        said.write_text(json.dumps(words), encoding="utf-8")
        path.write_text(json.dumps(T.D.talk("v_1", words) | {"cues": [sfx]}), encoding="utf-8")
        G.ask = lambda body, key, read, **_: asked.append(body) or {"reply": answer()}
        T.main()
        return json.loads(path.read_text(encoding="utf-8")), json.loads(said.read_text(encoding="utf-8"))

    reply = lambda text: {"steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps({"lines": [{"at": 1, "text": text}]})}]}]}  # noqa: E731
    track, kept = run(words, lambda: reply("니는 왜 이겼노? 니가 봐라 내한테 그래"))
    talk = [c for c in track["cues"] if c["cueType"] == "dialogue"]
    assert "니는 왜 이겼노? 니가 봐라 내한테 그래" == " ".join(c["text"] for c in talk).rstrip(".") == " ".join(w["text"] for w in kept).rstrip(".") and all("stopMs" in w for w in kept), track
    assert track["cues"][0]["text"] == "[문소리]" and [c["id"] for c in track["cues"]] == list(range(1, len(track["cues"]) + 1)) and all(c["words"] for c in talk) and len(asked) == 1

    assert T.read({"steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps({"lines": [{"at": 1, "text": "밥은 묵었나"}, {"at": 2, "text": "아직 안 묵었다?"}, {"at": 3, "text": "..."}]})}]}]}) == ["밥은", "묵었나.", "아직", "안", "묵었다?"]
    before = {"cues": [sfx]}
    track, kept = run(words, lambda: reply("전혀 다른 이야기를 지어냈다"))  # 지어낸 글이면 그대로 둔다
    assert track["cues"] == before["cues"] and kept == words and len(asked) == 2
    run(say("오늘 날씨가 좋습니다"), lambda: 1 / 0)  # 사투리가 아니면 보내지 않는다
    run(say("니가 이겼노? 그래 " * 400, 0, 600), lambda: 1 / 0)  # 너무 길어도 보내지 않는다
    assert len(asked) == 2

    def broken():
        raise G.GeminiError("하루 한도")

    track, kept = run(words, broken)  # 답을 못 받아도 처음 자막은 그대로다
    assert track["cues"] == before["cues"] and kept == words and len(asked) == 3
print("모두 통과")
