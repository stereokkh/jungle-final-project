"""live_ear.py 시험. 방송도 S3도 없이 본다. 소리 모델 대신 정해 둔 점수를 주는 가짜를 쓴다."""

import io
import json
import sys
import types

sys.dont_write_bytecode = True
import numpy as np  # noqa: E402


class ClientError(Exception):
    def __init__(self, response, *_) -> None:
        self.response = response


try:
    import botocore.exceptions  # noqa: F401
except ImportError:  # 자막 시험 환경에는 boto3가 없다
    sys.modules["botocore"], sys.modules["botocore.exceptions"] = types.ModuleType("botocore"), types.SimpleNamespace(ClientError=ClientError)
else:
    ClientError = botocore.exceptions.ClientError

import live_ear as L  # noqa: E402

col = L.S.GROUPS.index
SR = L.SR


class Fake:
    """부른 차례대로 5초씩의 점수를 준다. 예: laugh=(50, 80, 0.6) → 2.0~3.2초의 웃음이 0.6"""

    def __init__(self, seconds: int = 300, **spans) -> None:
        self.p, self.n = np.zeros((seconds * 25, len(L.S.GROUPS)), "float32"), 0
        for group, all_ in spans.items():
            for a, b, x in all_ if isinstance(all_, list) else [all_]:
                self.p[a:b, col(group)] = x

    def run(self, _, __):
        at = self.n * 125
        self.n += 1
        return [np.concatenate([np.zeros((62, self.p.shape[1])), self.p[at : at + 125], np.zeros((63, self.p.shape[1]))])[None].astype("float32")]


def fed(seconds: int, category=None, **spans):
    ear = L.Ear(category, Fake(**spans))
    for _ in range(seconds // 2):
        ear.feed(np.zeros(2 * SR, "<i2").tobytes())
    return ear


# 가운데 5초씩 정한다. 앞뒤 2.5초를 더 들어야 하므로 8초를 넣으면 5초까지 정해진다
assert fed(6).heard == 0 and fed(8).heard == 5000 and fed(14).heard == 10000

# 줄의 때는 처음 받은 소리부터다. 대괄호와 움직임이 올린 영상의 줄과 같은 모양으로 붙는다
(c,) = fed(20, laugh=(50, 80, 0.6)).cues()
assert (c["startMs"], c["endMs"], c["text"], c["cueType"]) == (2000, 3200, "[웃음소리]", "sfx") and c["words"][0]["effect"] == "laugh", c

# 게임에서는 장난으로 우는 시늉이 흐느낌으로 들려서 더 뚜렷할 때만 낸다
assert [len(fed(20, kind, cry=(50, 80, x)).cues()) for kind, x in ((None, 0.34), ("게임", 0.34), ("게임", 0.6))] == [1, 0, 1]

# 들은 자리의 경계(5초)에 걸친 소리도 한 줄이고, 번호와 시작이 바뀌지 않는다
ear = L.Ear(None, Fake(cry=(100, 200, 0.6)))
first = []
for _ in range(10):
    ear.feed(np.zeros(2 * SR, "<i2").tobytes())
    first += [(c["id"], c["startMs"]) for c in ear.cues()]
assert set(first) == {(1, 4000)} and ear.cues()[0]["endMs"] == 8000, (set(first), ear.cues())

# 숨소리는 내지 않는다. 요리 방송에는 효과음을 내지 않는다
assert fed(20, body=(0, 200, 0.9)).cues() == []
assert fed(20, "요리", laugh=(50, 80, 0.6)).cues() == []

# 물과 비는 길어도 4초만, 1분에 한 번 띄운다. 이어진 물을 새 줄로 되풀이하지 않는다
said = lambda ear: [(c["text"], c["startMs"], c["endMs"]) for c in ear.cues()]  # noqa: E731
assert said(fed(60, wet=(50, 1400, 0.8))) == [("[물소리]", 2000, 6000)], said(fed(60, wet=(50, 1400, 0.8)))
assert said(fed(30, rain=(100, 400, 0.6))) == [("[빗소리]", 4000, 8000)]

# 약한 물은 5초 넘게 이어질 때만, 비와 물은 1분 안에 이어져도 둘 다 띄운다
assert said(fed(40, wet=(100, 400, 0.25))) == [("[물소리]", 4000, 8000)], said(fed(40, wet=(100, 400, 0.25)))
assert fed(40, wet=(100, 200, 0.25)).cues() == []
assert [t for t, *_ in said(fed(90, wet=(100, 200, 0.6), rain=(1000, 1400, 0.6)))] == ["[물소리]", "[빗소리]"]

# 울리다 쉬는 벨은 한 줄이다. 띵 점수가 함께 높은 "딩동"은 편집으로 넣은 소리라 내지 않는다
ring = [(50, 75, 0.5), (125, 150, 0.5), (200, 225, 0.5)]
assert said(fed(30, phone=ring)) == [("[벨 소리]", 2000, 9000)], said(fed(30, phone=ring))
assert fed(30, phone=ring, ding=ring).cues() == [] and fed(30, ding=ring).cues() == []
assert said(fed(20, alarm=(50, 60, 0.5)))[0][0] == "[삐 소리]"

# 약한 사이렌, 환호, 깨지는 소리는 올린 영상에서만 낸다
for name, weak, loud in (("siren", 0.12, 0.3), ("clap", 0.2, 0.5), ("break", 0.2, 0.5)):
    assert fed(20, **{name: (50, 150, weak)}).cues() == [] and len(fed(20, **{name: (50, 150, loud)}).cues()) == 1, name

# 스포츠의 환호는 길어도 4초만 띄우고, 이어지는 동안 새 줄로 되풀이하지 않는다. 다른 방송에서는 이어지는 동안 띄운다
long = {"clap": (50, 900, 0.6)}
assert [e - s for _, s, e in said(fed(60, "스포츠", **long))] == [4000] and [e - s for _, s, e in said(fed(60, **long))] == [34000]
assert len(said(fed(60, "스포츠", clap=[(50, 300, 0.6), (600, 900, 0.6)]))) == 2

# 약한 삐는 고르게 네 번 울려야 낸다. 뜨는 때는 아직 화면에서 지나가지 않은 울림이고 4초만 띄운다
beat = lambda *at: [(a, a + 10, 0.2) for a in at]  # noqa: E731
((t, b, e),) = said(fed(60, alarm=beat(100, 175, 250, 325, 400, 475)))
assert t == "[삐 소리]" and b in (4000, 7000, 10000, 13000) and e - b == 4000, (t, b, e)
assert fed(60, alarm=beat(100, 175, 250)).cues() == [] and fed(60, alarm=beat(100, 130, 250, 280)).cues() == []

# 음악은 막대로 이어지고 번호가 하나다. 멎으면 거기서 끝난다
(m,) = fed(60, music=(250, 1000, 0.8)).cues()
assert m["cueType"] == "bgm" and m["startMs"] == 10000 and m["endMs"] == 15000 and m["music"]["endMs"] == 40000, m
assert len(m["music"]["bars"]) == 300 * L.B.BARS

# 크게 시작해 말에 덮인 음악은 크게 들린 처음이 지나가 버린 뒤(2분)에도 이어진다
(m,) = fed(240, music=[(250, 500, 0.8), (500, 5000, 0.2)]).cues()
assert m["id"] == 1 and 199_000 <= m["music"]["endMs"] <= 200_000, m["music"]["endMs"]
assert fed(60, music=(250, 1400, 0.2)).cues() == []

# 잔잔하게 시작해 30초 뒤에 커진 음악도 이름이 나온다. 화면이 지나간 앞부분은 버리고, 바로 알아챈 음악의 시작은 그대로다
(m,) = fed(90, music=[(250, 1000, 0.2), (1000, 2000, 0.8)]).cues()
assert 30_000 <= m["startMs"] <= 40_000 and m["endMs"] == m["startMs"] + 5000 and m["music"]["endMs"] == 80_000, m

# 들은 데의 끝에 걸린 짧은 소리를 음악으로 늘려 보지 않는다. 뒤가 조용하면 한 번에 들었을 때도 음악이 아니다
weak = {"music": [(125, 155, 0.9), (240, 250, 0.9)]}
assert L.B.tunes(Fake(**weak).p[:, col("music")]) == [] and fed(14, **weak).cues() == [] and fed(60, **weak).cues() == []

# 오래 틀어 놓아도 쌓이지 않는다. 오래 이어진 음악은 남긴 데부터 보낸다
ear = fed(280, music=(0, 7000, 0.8), laugh=[(k, k + 30, 0.6) for k in range(0, 7000, 700)])
assert len(ear.score) * L.CELL <= L.KEEP and len(ear.loud) * L.B.STEP <= L.KEEP and len(ear.sound) < L.SPAN
rows = ear.cues()
assert all(c["endMs"] > ear.heard - L.KEEP and 0 <= c["startMs"] < c["endMs"] for c in rows) and len({c["id"] for c in rows}) == len(rows)


# 방송 하나: 조각을 차례로 받고, 빠진 번호는 같은 길이의 조용한 소리로 채운다
class S3:
    def __init__(self) -> None:
        self.saved: dict = {}

    def head_object(self, Bucket, Key):
        if Key not in self.saved:
            raise ClientError({"Error": {"Code": "403"}}, "HeadObject")
        return {"Metadata": self.saved[Key][1]}

    def get_object(self, Bucket, Key):
        if Key not in self.saved:  # 진짜 S3는 목록 권한이 없으면 HEAD에는 403, GET에는 AccessDenied라고 한다
            raise ClientError({"Error": {"Code": "AccessDenied"}}, "GetObject")
        return self.head_object(Bucket, Key) | {"Body": io.BytesIO(self.saved[Key][0])}

    def put_object(self, Bucket, Key, Body, **_):
        self.saved[Key] = (Body, {})


s3, at = S3(), "hls/live/a/"
show = L.Live(s3, "b", "a", L.Ear(None, Fake(laugh=(50, 80, 0.6))))
assert show.step() is False  # 아직 재생목록이 없다
s3.saved[at + "index.m3u8"] = (b"", {"last": "9"})
for n in (5, 6, 8, 9, 10, 11, 12):
    s3.saved[at + f"{n:06}.ts"] = (b"broken", {"duration": "2.0", "pts": "0"})  # 풀 수 없는 소리도 조용한 소리로 넘긴다
assert show.step() and show.step() and show.next == 7
assert show.step() is False  # 7번이 늦는 것인지 빠진 것인지 아직 모른다
show.last -= L.HOLE + 1
assert show.step() and show.next == 9 and show.parts == {5: 0, 6: 2000, 7: 4000, 8: 6000}, show.parts
got = json.loads(s3.saved[at + "captions.json"][0])
assert got["parts"]["7"] == 4000 and got["cues"][0]["text"] == "[웃음소리]" and got["talk"] is False
while show.step():
    pass
show.last -= L.HOLE + 1
assert show.step() is False  # 조각은 없지만 끝났다는 표시도 없다
s3.saved[at + "index.m3u8"] = (b"", {"last": "12", "ended": "1"})
assert show.step() is None


# 대사를 켜면 같은 파일에 함께 들어간다. 대사가 멈추면 효과음만 있는 방송으로 바뀐다
class Talk:
    on, fresh, given = True, True, b""

    def feed(self, pcm):
        self.given += pcm

    def cues(self, heard):
        return [{"id": 1_000_001, "startMs": 1000, "endMs": 1900, "cueType": "dialogue", "text": "안녕하세요."}]


s3, talk = S3(), Talk()
both = L.Live(s3, "b", "a", L.Ear(None, Fake(laugh=(50, 80, 0.6))), talk)
for n in range(5):
    both._hear(n, 2.0, bytes(4 * SR))
got = json.loads(s3.saved[at + "captions.json"][0])
assert got["talk"] is True and [c["text"] for c in got["cues"]] == ["안녕하세요.", "[웃음소리]"], got
assert len(talk.given) / 2 / SR * 1000 == both.at  # 효과음과 똑같은 소리를 받아 때가 맞는다
s3.saved.pop(at + "captions.json")
both.step = lambda: None  # 조각이 더 없이 방송이 끝나도 늦게 온 대사는 적는다
talk.close = lambda: None
both._run()
assert "안녕하세요." in s3.saved[at + "captions.json"][0].decode()
talk.on = False
both._hear(5, 2.0, bytes(4 * SR))
assert json.loads(s3.saved[at + "captions.json"][0])["talk"] is False

# 웃음소리마다 화면을 한 번만 보고, 찾은 자리는 단어에 붙는다. 15초 안에 또 웃으면 줄만 나온다
looked, place = [], {"text": "하하", "x": 0.3, "y": 0.4, "path": [[100, 0.3, 0.4]], "startMs": 2000}
L.F.of_parts = lambda parts, row, read: looked.append((row["startMs"], [round(at) for at, *_ in parts])) or place
s3 = S3()
look = L.Live(s3, "b", "a", L.Ear(None, Fake(laugh=[(50, 80, 0.6), (150, 180, 0.6), (450, 480, 0.6)])), None, "read")
s3.saved[at + "index.m3u8"] = (b"", {"last": "4"})
for n in range(12):
    s3.saved[at + f"{n:06}.ts"] = (b"broken", {"duration": "2.0", "pts": "0"})
while look.step():
    pass
assert [a for a, _ in looked] == [2000, 18000] and all(parts[0] <= a and parts[-1] >= a + 2000 for a, parts in looked), looked
got = [c["words"][0].get("fly") for c in json.loads(s3.saved[at + "captions.json"][0])["cues"]]
assert got == [place, None, place] and len(look.bodies) <= 9, (got, len(look.bodies))


# 화면을 보다가 무엇이 잘못돼도 줄은 나오고, 같은 조각을 다시 들어 때가 밀리지 않는다
for wrong in (IndexError, RuntimeError, StopIteration):
    L.F.of_parts = lambda *_, wrong=wrong: (_ for _ in ()).throw(wrong)  # IndexError는 화면이 없는 방송이다
    s3 = S3()
    look = L.Live(s3, "b", "a", L.Ear(None, Fake(laugh=(50, 80, 0.6))), None, "read")
    s3.saved[at + "index.m3u8"] = (b"", {"last": "4"})
    for n in range(8):
        s3.saved[at + f"{n:06}.ts"] = (b"broken", {"duration": "2.0", "pts": "0"})
    while look.step():
        pass
    (c,) = json.loads(s3.saved[at + "captions.json"][0])["cues"]
    assert (c["text"], c["startMs"], look.at) == ("[웃음소리]", 2000, 16000) and "fly" not in c["words"][0], (wrong, c)

print("live_ear 시험 통과")
