"""sure_sfx.py 시험. 구글에 보내지 않는다."""

import contextlib
import io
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
assert S.add({"cues": [line(6100, 7000, "문소리")]}, heat(cry=(150, 200, 0.5), door=(152, 175, 0.1)), rule) == []  # 다른 효과음과 거의 같은 때에 시작
rows = S.fresh([], S.sounds(heat(laugh=(50, 80, 0.5), cry=(52, 80, 0.6))))
assert [r["group"] for r in rows] == ["cry"]  # 함께 들리면 기준을 더 크게 넘은 것
slow = heat(laugh=(50, 80, 0.5))  # 작게 시작해 커지는 웃음. 기준의 절반(0.2)을 넘는 1.6초까지 되짚고, 그보다 작은 앞은 넣지 않는다
slow[40:50, S.GROUPS.index("laugh")], slow[20:40, S.GROUPS.index("laugh")] = 0.25, 0.1
assert [r["startMs"] for r in S.sounds(slow)] == [1600]
late = {"cues": [line(1900, 3200, "웃음소리"), line(9000, 9900, "문소리")]}
assert S.pull(late["cues"], slow) == 1 and [(c["startMs"], c["endMs"]) for c in late["cues"]] == [(1600, 3200), (9000, 9900)]
tight = [line(900, 1800, "문소리"), line(1900, 3200, "웃음소리")]  # 앞 효과음이 끝나기 전으로는 당기지 않는다
assert S.pull(tight, slow) == 1 and tight[1]["startMs"] == 1800
gone = heat(scream=(50, 70, 0.3))  # 비명은 2~2.8초인데 자막은 끝난 뒤에 떴다. 떠 있는 시간은 그대로 두고 소리가 난 때로 옮긴다
after = [line(3200, 4200, "비명")]
assert S.pull(after, gone) == 1 and (after[0]["startMs"], after[0]["endMs"]) == (2000, 3000)
owned = [line(1900, 2900, "비명"), line(3200, 4200, "비명")]  # 앞줄이 이미 그 소리를 적었으면 뒤의 줄은 그대로 둔다
S.pull(owned, gone)
assert owned[1]["startMs"] == 3200
soon = [line(500, 3500, "비명")]  # 소리보다 1.5초 먼저 뜬 줄은 소리가 시작하는 때로 늦춘다. 0.5초까지는 그대로 둔다
assert S.pull(soon, gone) == 1 and (soon[0]["startMs"], soon[0]["endMs"]) == (2000, 3500)
assert S.pull([line(1600, 3500, "비명")], gone) == 0
assert S.unheard([line(3000, 4000, "문소리"), line(3000, 4000, "숨소리"), line(2000, 3000, "비명")], gone) == [line(3000, 4000, "숨소리"), line(2000, 3000, "비명")]  # 못 들은 줄은 빼고, 이 모델로 정하지 않는 숨소리는 남긴다
said = [line(8000, 11_800, "가", "dialogue") | {"words": [{"text": "가", "startMs": 8000, "endMs": 9800}]}, line(10_400, 11_000, "나", "dialogue"), line(14_000, 15_000, "다", "dialogue")]
breaths = [line(10_000, 11_000, "숨소리"), line(12_000, 13_000, "숨소리"), line(13_500, 14_500, "숨소리"), line(10_000, 11_000, "거친 숨소리")]  # 말하는 사이의 숨만 뺀다. 말이 멎은 곳, 말하기 바로 앞, 거친 숨은 남긴다
assert S.talking(said + breaths) == said + breaths[1:]
assert S.heard(line(1900, 3500, "비명"), gone) == [[2000, 2800]] and S.heard(line(2400, 2600, "비명"), gone) == [[2400, 2600]]
far = [line(4600, 5600, "비명")]  # 1.5초보다 먼 소리는 이 줄의 것으로 보지 않는다
assert S.pull(far, gone) == 0
assert S.pull([line(3200, 4200, "노크 소리")], gone[:, :8]) == 0  # 노크 점수가 없는 옛 모델
long = heat(clap=(25, 500, 0.08))  # 1~20초에 이어지는 박수. 자막 두 줄은 한 줄이 되고, 환호가 나오면 거기서 바뀐다
got = S.hold([line(1000, 3000, "박수 소리"), line(4000, 5000, "문소리"), line(9000, 11_000, "박수 소리"), line(15_000, 16_000, "환호 소리"), line(40_000, 41_000, "박수 소리")], long)
assert [(c["startMs"], c["endMs"], c["text"]) for c in got] == [(1000, 15_000, "박수 소리"), (4000, 5000, "문소리"), (15_000, 20_000, "환호 소리"), (40_000, 41_000, "박수 소리")], got
crowd = lambda: [line(10_000, 95_000, "환호 소리") | {"heard": [[10_000, 12_000], [13_000, 20_000], [30_000, 95_000]]}, line(10_000, 95_000, "박수 소리"), line(1000, 3000, "환호 소리"), line(10_000, 95_000, "환호 소리", "dialogue")]  # noqa: E731
short = S.brief(crowd(), "스포츠")  # 스포츠의 환호만 4초로 줄인다. 박수, 짧은 환호, 대사, 다른 분류는 그대로다
assert [c["endMs"] for c in short] == [14_000, 95_000, 3000, 95_000] and short[0]["heard"] == [[10_000, 12_000], [13_000, 14_000]], short
assert S.brief(crowd(), "예능") == S.brief(crowd(), None) == crowd()
loud = heat(scream=(50, 80, 0.06), clap=(300, 320, 0.04))  # 구글이 낸 줄을 이 모델이 0.05도 못 들었으면 뺀다. 대사와 점수가 없는 자리(20초 뒤)는 그대로 둔다
kept = [line(2000, 3000, "비명"), line(3500, 4000, "비명"), line(5000, 6000, "비명"), line(12_000, 13_000, "환호 소리"), line(5000, 6000, "문소리"), line(5000, 6000, "비명", "dialogue"), line(30_000, 31_000, "박수 소리")]
assert S.unheard(kept, loud) == [kept[0], kept[1], *kept[5:]]
gone = {"cues": [line(5000, 6000, "비명"), line(9000, 9900, "숨소리")]}
S.add(gone, heat(), rule)
assert [(c["id"], c["text"]) for c in gone["cues"]] == [(1, "숨소리")]
assert S.fresh([line(2000, 6000, S.Q.DOOR) | {"group": S.KNOWN[S.Q.DOOR]}], S.sounds(heat(door=(100, 130, 0.5)))) == []  # 구글이 낸 "문소리"와 겹치면 더하지 않는다
weak = {"cues": [line(22_000, 23_000, "문소리")]}  # 약하게 들은 줄에만 확인 표시를 붙이고, 지우지 않는다. 원래 있던 줄에는 붙이지 않는다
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
        noise = np.random.default_rng(0).standard_normal(S.G.SR * 7) * (np.arange(S.G.SR * 7) % 6000 < 500) * 9000  # 0.4초마다 나는 짧은 소리
        (Path(d) / "a.pcm").write_bytes(noise.clip(-32768, 32767).astype("<i2").tobytes())
        light, S.LIGHT = S.listen(Path(d) / "a.pcm"), Path(d, "없음")
        assert 0 < np.abs(light - S.listen(Path(d) / "a.pcm")).max() < 0.05 and light.max() > 0.1  # 가볍게 바꾼 모델도 거의 같은 점수를 낸다


# 노크는 문소리와 두 번 내지 않고, 구글이 문소리로 적은 노크는 이름을 고친다. 노크 칸이 없는 옛 모델 파일도 된다
p = np.zeros((500, len(S.GROUPS)))
p[100:130, col("knock")], p[100:130, col("door")] = 0.6, 0.6
assert [r["text"] for r in S.sounds(p)] == ["노크 소리"] and [r["text"] for r in S.sounds(p[:, :8])] == [S.TEXT["door"]]
t = {"cues": [{"cueType": "sfx", "startMs": 4000, "endMs": 5200, "text": "문 닫히는 소리"}]}
S.add(t, p, S.Q.rule_of(None))
assert [c["text"] for c in t["cues"]] == ["노크 소리"], t
# 새로 넣은 사건은 바로 내고, 배경 소리는 다른 효과음이 가까이 없을 때만 4초까지 낸다. 칸이 없는 옛 모델 파일에서는 아무것도 하지 않는다
t = {"cues": []}
assert [(r["text"], r["startMs"], r["endMs"]) for r in S.add(t, heat(horn=(100, 130, 0.6), flow=(0, 500, 0.5)), rule)] == [("경적 소리", 4000, 5200)], t
water = {"cues": []}
assert [(r["text"], r["startMs"], r["endMs"]) for r in S.add(water, heat(flow=(0, 500, 0.5)), rule)] == [("물소리", 0, 4000)], water
assert S.add({"cues": [line(12000, 13000, "문 여는 소리")]}, heat(flow=(0, 500, 0.5), door=(290, 330, 0.1)), rule) == []
assert S.sounds(heat(horn=(100, 130, 0.6), flow=(0, 500, 0.5))[:, :9]) == []
wet = [{"group": "flow", "startMs": a, "endMs": a + 9000} for a in (0, 30000, 90000)]
assert [r["startMs"] for r in S.scene([], wet)] == [0, 90000]
# 짧은 물소리는 다른 효과음이 가까이 있어도 낸다. 긴 물, 끊겨 난 긴 물, 비, 불은 그대로 뺀다
flow = lambda a, b, **k: {"group": "flow", "startMs": a, "endMs": b} | k
other = [line(14000, 15000, "웃음소리")]
assert [(r["startMs"], r["endMs"]) for r in S.scene(other, [flow(10000, 13000)])] == [(10000, 13000)]
assert S.scene(other, [flow(10000, 18000, last=40000)]) == S.scene(other, [flow(10000, 13000, rain=True)]) == S.scene(other, [flow(10000, 13000) | {"group": "fire"}]) == []
assert S.scene(other, [flow(1000, 9000), flow(12000, 20000)]) == [] and S.scene(other, [flow(14100, 17000)]) == []
assert len(S.scene(other, [flow(1000, 3000), flow(30000, 32000)])) == 1  # 같은 소리는 여전히 1분에 한 번
assert S.scene([line(40000, 44000, "물소리")], [flow(46000, 49000)]) == [] and len(S.scene([line(40000, 44000, "물소리")], [flow(110000, 113000)])) == 1  # 앞 단계가 적은 것도 센다
assert S.sounds(heat(rain=(0, 500, 0.9), wave=(0, 500, 0.9), toll=(0, 500, 0.9))) == []  # 잘못 듣는 일이 많아 쓰지 않는 칸
assert S.sounds(heat(**{"break": (100, 110, 0.5)}))[0]["endMs"] == 4000 + S.SHARD
# 미리 들어 둔 점수가 있으면 다시 듣지 않고, 만든 자막은 같다
with tempfile.TemporaryDirectory() as folder:
    sound, out, tracks = Path(folder, "a.pcm"), Path(folder, "t.json"), []
    sound.write_bytes(bytes(640000))
    S.MODEL, S.MEL, keep = sound, sound, (S.MODEL, S.MEL, S.listen, sys.argv)
    sys.argv = ["", str(sound), str(out), "드라마"]
    for early in (False, True):
        S.listen = lambda _: heat(laugh=(50, 80, 0.6), music=(200, 400, 0.8))
        if early:
            S.hear(sound)
            S.listen = None  # 부르면 멈춘다
        out.write_text('{"cues": []}', encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            S.main()
        tracks.append(out.read_text(encoding="utf-8") + out.with_name("t.json.tunes").read_text(encoding="utf-8"))
    assert tracks[0] == tracks[1] and "웃음소리" in tracks[0] and [p.name for p in Path(folder).glob("*heat*")] == ["a.heat.npy"]
    S.MODEL, S.MEL, S.listen, sys.argv = keep
# 게임에서는 장난으로 우는 시늉이 흐느낌으로 들려서 더 뚜렷할 때만 낸다. 다른 분류와 다른 소리는 그대로다
mixed = heat(cry=(50, 80, 0.34), laugh=(200, 230, 0.6))
assert [[r["text"] for r in S.add({"cues": []}, x, S.Q.rule_of(c))] for c, x in (("드라마", mixed), ("게임", mixed), ("게임", heat(cry=(50, 80, 0.6))))] == [["흐느끼는 소리", "웃음소리"], ["웃음소리"], ["흐느끼는 소리"]]
print("통과")
