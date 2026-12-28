"""sure_sfx.py 시험. 구글에 보내지 않는다."""

import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
import numpy as np  # noqa: E402

import sure_sfx as S  # noqa: E402

col = S.GROUPS.index


def heat(**spans) -> np.ndarray:
    """20초짜리 점수표. 예: laugh=(50, 80, 0.6) → 50~79번 칸(2.0~3.2초)의 웃음이 0.6"""
    p = np.zeros((500, len(S.GROUPS)))
    for group, (a, b, x) in spans.items():
        p[a:b, col(group)] = x
    return p


# 기준을 넘은 칸만 소리로 본다. 짧게 튄 것은 버리고, 잠깐 끊긴 것은 잇는다
(one,) = S.sounds(heat(laugh=(50, 80, 0.6), scream=(200, 260, 0.09)))
assert (one["group"], one["startMs"], one["endMs"]) == ("laugh", 2000, 3200), one
assert S.sounds(heat(laugh=(50, 57, 0.9))) == []
p = heat(cry=(50, 80, 0.5))
p[60:70, col("cry")] = 0
assert len(S.sounds(p)) == 1
assert S.sounds(heat(body=(0, 400, 0.9))) == []  # 숨소리는 내지 않는다
assert S.sounds(heat(clap=(0, 50, 0.5), cheer=(0, 50, 0.5)))[0]["text"] == "환호 소리" and S.sounds(heat(clap=(0, 50, 0.5), cheer=(0, 50, 0.2)))[0]["text"] == "박수 소리"

# 더하기: 이미 있는 줄은 그대로 두고, 겹치지 않는 것만 넣고, 번호를 다시 매긴다
line = lambda a, b, text, kind="sfx": {"id": 9, "startMs": a, "endMs": b, "text": text, "cueType": kind}  # noqa: E731
rule = S.Q.rule_of(None)
track = {"cues": [line(2100, 3000, "웃음소리"), line(8000, 9000, "안녕", "dialogue")]}
assert S.add(track, heat(laugh=(50, 80, 0.6)), rule) == [] and len(track["cues"]) == 2
(cry,) = S.add(track, heat(laugh=(50, 80, 0.6), cry=(150, 200, 0.5)), rule)
assert [c["text"] for c in track["cues"]] == ["웃음소리", "흐느끼는 소리", "안녕"] and [c["id"] for c in track["cues"]] == [1, 2, 3]
assert track["cues"][1]["important"] and "group" not in track["cues"][1] and track["cues"][0]["endMs"] == 3000
assert S.add({"cues": [line(6100, 7000, "문소리")]}, heat(cry=(150, 200, 0.5)), rule) == []  # 다른 효과음과 거의 같은 때에 시작
rows = S.fresh([], S.sounds(heat(laugh=(50, 80, 0.5), cry=(52, 80, 0.6))))
assert [r["group"] for r in rows] == ["cry"]  # 함께 들리면 기준을 더 크게 넘은 것
slow = heat(laugh=(50, 80, 0.5))  # 작게 시작해 커지는 웃음. 기준의 절반(0.2)을 넘는 1.6초까지 되짚고, 그보다 작은 앞은 넣지 않는다
slow[40:50, S.GROUPS.index("laugh")], slow[20:40, S.GROUPS.index("laugh")] = 0.25, 0.1
assert [r["startMs"] for r in S.sounds(slow)] == [1600]
late = {"cues": [line(1900, 3200, "웃음소리"), line(9000, 9900, "문소리")]}
assert S.pull(late["cues"], slow) == 1 and [(c["startMs"], c["endMs"]) for c in late["cues"]] == [(1600, 3200), (9000, 9900)]
tight = [line(900, 1800, "문소리"), line(1900, 3200, "웃음소리")]  # 앞 효과음이 끝나기 전으로는 당기지 않는다
assert S.pull(tight, slow) == 1 and tight[1]["startMs"] == 1800
long = heat(clap=(25, 500, 0.08))  # 1~20초에 이어지는 박수. 자막 두 줄은 한 줄이 되고, 환호가 나오면 거기서 바뀐다
got = S.hold([line(1000, 3000, "박수 소리"), line(4000, 5000, "문소리"), line(9000, 11_000, "박수 소리"), line(15_000, 16_000, "환호 소리"), line(40_000, 41_000, "박수 소리")], long)
assert [(c["startMs"], c["endMs"], c["text"]) for c in got] == [(1000, 15_000, "박수 소리"), (4000, 5000, "문소리"), (15_000, 20_000, "환호 소리"), (40_000, 41_000, "박수 소리")], got
weak = {"cues": [line(20_000, 21_000, "문소리")]}  # 약하게 들은 줄에만 확인 표시를 붙이고, 지우지 않는다. 원래 있던 줄에는 붙이지 않는다
S.add(weak, heat(laugh=(50, 80, 0.59), cry=(150, 200, 0.23)), rule)
assert [(c["text"], c.get("unsure")) for c in weak["cues"]] == [("웃음소리", True), ("흐느끼는 소리", None), ("문소리", None)], weak
game = {"cues": []}
S.add(game, heat(scream=(50, 90, 0.5)), S.Q.rule_of("게임"))
assert "important" not in game["cues"][0]  # 게임의 비명은 알림 카드를 띄우지 않는다

with tempfile.TemporaryDirectory() as d:
    out, before = Path(d) / "a.json", '{"cues": []}'
    out.write_text(before, encoding="utf-8")
    run = lambda *more, **env: subprocess.run([sys.executable, "-X", "utf8", "-B", Path(__file__).with_name("sure_sfx.py"), Path(d) / "a.pcm", out, *more], capture_output=True, encoding="utf-8", env=S.os.environ | env)  # noqa: E731
    skip = run("", CAPTION_MODEL=d)
    assert skip.returncode == 0 and "건너뜀" in skip.stdout and out.read_text(encoding="utf-8") == before, skip  # 모델이 없는 서버에서도 자막은 그대로다
    assert run("요리").returncode == 0 and out.read_text(encoding="utf-8") == before
    if S.MODEL.exists():
        import json

        (Path(d) / "a.pcm").write_bytes(b"\0" * S.G.SR * 2 * 7)
        quiet = run("")
        assert quiet.returncode == 0 and json.loads(out.read_text(encoding="utf-8"))["cues"] == [], quiet.stderr[-500:]
        assert S.listen(Path(d) / "a.pcm").shape == (176, len(S.GROUPS))

print("통과")
