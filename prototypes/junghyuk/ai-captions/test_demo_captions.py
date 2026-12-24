"""demo_captions.py를 가짜 답으로 시험한다. 구글에는 아무것도 보내지 않는다.

python test_demo_captions.py
"""

import io
import json
import sys
import tempfile
import wave
from contextlib import redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True
import demo_captions as D  # noqa: E402

G = D.W.G
assert G.DATA != G.CACHE.parent  # 채점에 쓰는 대사 파일과 다른 폴더
sent = []


def word(text, start, end, who):
    return {"type": "word_info", "text": text, "start_offset": start, "end_offset": end, "speaker": who}


def answer(body, key, read, **_):
    sent.append(body)
    if len(sent) == 2:
        raise G.GeminiError("HTTP 503")
    return {"reply": {"status": "completed", "steps": [{"content": [{"annotations": [word("야", "0.5s", "0.8s", "1"), word("가자", "0.9s", "1.3s", "1"), word("왜", "1.4s", "1.6s", "2")]}]}]}}


def effects(sound, key):
    calls.append(sound)
    if len(calls) == 3:
        raise ValueError("효과음이 멈춤")
    return {"rows": [{"startMs": 1000, "endMs": 2000, "text": "문 닫히는 소리"}], "errors": []}


calls = []
G.ask, D.Q.make = answer, effects
G.MAY_SEND = {"sampleVideo"}  # 지금은 모두 풀려 있다. 다시 막았을 때 막히는지 본다
with tempfile.TemporaryDirectory() as folder:
    G.DATA, G.KEY_FILE, out = Path(folder, "demo"), Path(folder, "k.env"), Path(folder, "out.json")
    G.KEY_FILE.write_text("GEMINI_API_KEY=abc", encoding="utf-8")
    drama, broken = Path(folder, "sampleVideo.wav"), Path(folder, "sampleVideo.mp4")
    with wave.open(str(drama), "wb") as f:
        f.setparams((1, 2, G.SR, 0, "NONE", ""))
        f.writeframes(bytes(G.SR * 2 * 20))
    broken.write_bytes(b"not a video")
    # 뉴스 영상은 영상번호를 드라마로 적어도 파일 이름으로 막는다
    jobs = [{"id": "sampleVideo", "video": "hiddenVideo.mp4", "out": str(out)}] + [{"id": "demo", "video": str(drama), "out": str(out)}] * 3 + [{"id": "demo", "video": str(broken), "out": str(out)}]
    sys.stdin, said = io.StringIO("".join(json.dumps(j) + "\n" for j in jobs)), io.StringIO()
    with redirect_stdout(said):
        D.serve()
    got = [line for line in said.getvalue().splitlines() if line.startswith("@@")]
    assert len(got) == 5 and len(sent) == 3, got  # 거절하거나 실패한 뒤에도 꺼지지 않고 다음 일을 받는다
    assert "보내지 않기로" in got[0] and got[1] == got[3] == "@@ok" and "HTTP 503" in got[2] and "소리를 꺼내지 못함" in got[4], got
    assert "효과음 일부 실패: 효과음이 멈춤" in said.getvalue()
    track = json.loads(out.read_text(encoding="utf-8"))  # 마지막 일은 효과음만 실패했다. 대사는 그대로 나온다
    assert len(calls) == 3 and not any(c.exists() for c in calls)  # 꺼낸 소리는 일이 끝나면 지운다. 보내지 않기로 한 영상은 효과음도 보내지 않는다
    with redirect_stdout(io.StringIO()):
        D.make(jobs[1])
    both = json.loads(out.read_text(encoding="utf-8"))["cues"]

assert track["videoId"] == "demo" and [(c["startMs"], c["endMs"], c["text"]) for c in track["cues"]] == [(500, 1400, "야 가자"), (1400, 2400, "왜")]
assert all(c["speaker"] is None and c["cueType"] == "dialogue" for c in track["cues"])  # 말한 사람 번호는 조각마다 달라서 아직 보여 주지 않는다
assert "faster_whisper" not in sys.modules
assert [(c["id"], c["cueType"], c["startMs"], c["text"]) for c in both] == [(1, "dialogue", 500, "야 가자"), (2, "sfx", 1000, "문 닫히는 소리"), (3, "dialogue", 1400, "왜")], both
assert {frozenset(c) for c in both} == {frozenset(both[0])}  # 효과음 줄에도 대사 줄과 같은 칸이 모두 있다
print("모두 통과")
