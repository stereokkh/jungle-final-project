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
assert T.local(say("니가 이겼노? 피아노 국밥이고? 의사이고 노")) == ["니가", "이겼노", "국밥이고"]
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

    assert T.read({"steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps({"lines": [{"at": 1, "text": "열쇠 찾았다"}, {"at": 2, "text": "벌써 자나?"}, {"at": 3, "text": "..."}]})}]}]}) == ["열쇠", "찾았다.", "벌써", "자나?"]
    tilde = T.read({"steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps({"lines": [{"at": 1, "text": "우산 챙겼제~"}, {"at": 2, "text": "창문 닫았나…"}, {"at": 3, "text": "아까 닫았다"}]})}]}]})
    assert [t for *_, t in T.W.to_lines([w | {"stopMs": w["endMs"]} for w in say(" ".join(tilde), 1000, 300)])] == ["우산 챙겼제~.", "창문 닫았나….", "아까 닫았다."]

    long_pcm = Path(folder, "long.pcm")
    long_pcm.write_bytes(bytes(G.SR * 2 * 155))
    two_runs = say("니가 이겼노? 맞제 단디 " + "그래 " * 293, 0, 500) + say("창문 닫았나 아까 닫았다", 149_700, 500)
    pieces_expected = T.split(two_runs)
    assert len(pieces_expected) == 2 and pieces_expected[1][0]["startMs"] == 149_700
    clips_seen = []
    said.write_text(json.dumps(two_runs), encoding="utf-8")
    path.write_text(json.dumps(T.D.talk("v_2", two_runs)), encoding="utf-8")
    sys.argv = ["dialect.py", str(long_pcm), str(path), str(said)]
    G.ask = lambda body, key, read, **_: clips_seen.append(body["input"][1]["data"]) or {"reply": reply("전혀 다른 이야기를 지어냈다")}
    T.main()
    assert len(clips_seen) == 2 and clips_seen[0].end <= pieces_expected[1][0]["startMs"] * G.SR // 1000 < clips_seen[1].end, [(c.start, c.end) for c in clips_seen]
    sys.argv = ["dialect.py", str(video), str(path), str(said)]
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
