"""라이브 효과음과 음악 자막. 방송 조각을 받아 소리 전용 모델(ATST-F)로 듣고, 조각 옆에 자막 파일을 쓴다. 효과음과 음악은 밖으로 보내지 않는다.

python live_ear.py             API의 방송 목록을 보며 방송마다 자막을 만든다 (환경 변수 API, MEDIA_BUCKET)
                               LIVE_TALK=on이면 대사도 만든다(live_lines.py). 이때는 방송 소리가 바깥 AI로 간다(서버에서는 Amazon Transcribe)
python live_ear.py <소리.pcm>   소리 파일을 방송처럼 넣어 나오는 줄을 본다

왜 늦지 않나: 라이브 서버(infra/live)는 조각을 바로 올리고 시청자에게는 20초 늦게 보여 준다. 그사이에 소리의 앞뒤를 모두 듣고 정한다.
10초씩 5초마다 듣고 가운데 5초의 점수만 쓰는 것도, 기준값도 올린 영상(sure_sfx.py)과 같다. 효과음은 소리가 난 뒤 보통 6초, 음악은 늦으면 16초에 정해진다(잔잔하게 시작한 음악은 커진 때부터 센다).
처음 보는 영상 두 묶음(31편, 36편)에서 중요한 소리를 74%와 89% 찾았고, 정답에 없는 줄은 9%와 14%다. 드라마만 보면 8개 중 3개, 4개 중 1개로 약하다(놓친 것은 대부분 문소리) (2026-12-30, 정답은 귀로 들은 것이 아님).
웃음소리는 조각의 화면도 본다. 웃는 얼굴이 하나면 그 위에 "하하"를 띄운다(laugh_spot.py). 화면도 밖으로 보내지 않는다.
파일의 모양은 docs/interfaces/sound-caption.md의 "라이브"에 있다.
"""

import io
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

import numpy as np

import laugh_spot as F
import music_bars as B
import quick_sfx as Q
import sure_sfx as S
import word_motion as M

SR, CELL = Q.G.SR, S.CELL
SPAN, STEP = S.SEG, S.HOP  # 한 번에 듣는 길이(10초)와 다음까지의 간격(5초)
EDGE = SPAN // 4  # 앞뒤에서 버리는 길이(2.5초)
PER = SR * CELL // 1000  # 점수 한 칸의 소리 길이
KEEP = 120_000  # 파일에 남기는 길이(ms). 화면은 약 30초 안을 보고, 잠깐 멈췄다 이어 보는 시간을 더했다
PAST = 60_000 // CELL  # 줄을 정할 때 돌아보는 칸 수
MOST = 3  # 함께 듣는 방송 수. 깃허브의 ARM 컴퓨터에서 10분 소리를 128초에 들어, 방송 하나가 CPU 한 개의 약 21%를 쓴다
LOOKS, SEEN = 15_000, 16_000  # 웃음소리의 화면은 이만큼(ms)에 한 번만 보고, 조각의 내용은 이만큼 남긴다. 한 번 볼 때 CPU 한 개로 1초쯤 걸린다
HOLE = 6  # 조각이 이만큼(초) 오지 않으면 다음 조각이 있는지 본다. live.py의 JOIN과 같다


# 올린 영상에서는 구글에 물어 가리는 소리를, 라이브는 점수만으로 낸다. 이미 본 영상 207편(836분)에서 고르고, 나온 줄을 화면과 소리 그림으로 하나씩 봤다 (2026-12-30)
# 맞음/모름/틀림: 벨 9/4/2, 삐 8/2/0, 물 9/3/1. 띵은 진짜가 0번, 편집으로 넣은 소리가 8~16번이라 내지 않는다. 편집으로 넣은 "딩동"은 전화 점수도 높지만 띵 점수가 함께 높다
# 비는 0.4에서 맞음 1, 틀림 1(맑은 숲의 바탕 잡음)이라 더 높였다
BELL, BEEP, WET, RAIN = 0.25, 0.3, 0.4, 0.45
STREAM, FLOWING = 0.2, 5000  # 계곡처럼 약하게 들려도 이만큼(ms) 이어지면 물이다(맞음 4, 모름 1). 비는 같은 방법이 5곳 중 3곳 틀려서 하지 않는다
# 구글이 다시 가려 주지 않으므로 이 셋은 더 크게 들릴 때만 낸다. 깨지는 소리는 0.3 아래 10줄을 다른 모델 세 개도 그렇게 듣지 않았다(0.2 이하). 사이렌 0.15 이상은 4곳 모두 맞고 아래 6곳은 0곳, 박수·환호 0.25 아래 14곳은 3곳만 맞았다 (2026-12-30)
LIVE = S.SURE | {"siren": 0.15, "clap": 0.25, "break": 0.3}
AMBIENT = S.SCENE | {"rain"}  # 이어지는 배경 소리. 비와 물은 다른 소리로 친다. 물소리를 띄우고 1분 안에 비가 와도 알린다
CHEER = 4000  # 스포츠에서는 환호와 박수를 이만큼(ms)까지만 띄운다. 농구 두 편에서 떠 있는 시간이 73%, 38%였다 (2026-12-30)
# 하나씩은 약한 삐도 고르게 되풀이되면 낸다. 이미 본 275편(1136분)에서 맞는 한 곳만 나왔다 (2026-12-30)
PULSE, TIMES, APART = 0.15, 4, (1000, 5000)  # 점수, 울린 횟수, 울림 사이의 시간(ms)
REST = 3000  # 벨은 울리다 쉬기를 되풀이한다. 이만큼(ms)까지 쉰 것은 한 줄로 잇는다
GONE = 13_000  # 음악을 이보다(ms) 늦게 알아챘으면 그때 시작한 것으로 적는다. 화면은 20초 늦게 나가고 파일을 받는 데 3초쯤 걸려서, 이보다 앞은 이미 지나갔다
RECENT = 10_000  # 물과 비는 이보다(ms) 먼저 시작했으면 새로 내지 않는다. 화면이 이미 지나갔다


def more(p) -> list[dict]:
    """점수 → 벨, 삐, 물, 비 소리의 줄. 모양은 sure_sfx.sounds와 같다. 예: 전화가 0.4이고 띵이 0.1인 칸 50~80 → 2.0~3.24초의 벨 소리"""
    col, rows = lambda g: p[:, S.GROUPS.index(g)], []
    bell = np.where(col("ding") >= col("phone") / 2, 0, col("phone"))
    for group, text, score, least, gap, long in (
        ("phone", "벨 소리", bell, BELL, REST // CELL, 5),
        ("alarm", "삐 소리", col("alarm"), BEEP, REST // CELL, 5),
        ("flow", "물소리", col("wet"), WET, S.GAP, S.LEAST),
        ("flow", "물소리", col("wet"), STREAM, S.GAP, FLOWING // CELL),
        ("rain", "빗소리", col("rain"), RAIN, S.GAP, S.LEAST),
    ):
        on = np.flatnonzero(score >= least)
        for r in np.split(on, np.flatnonzero(np.diff(on) > gap) + 1):
            if len(r) >= long:
                a, b = int(r[0]) * CELL, int(r[-1] + 1) * CELL
                rows.append({"group": group, "text": text, "startMs": a, "endMs": max(b, a + Q.LEAST), "sure": float(score[r].max()) / least})
    return rows + pulses(col("alarm"), col("music"))


def pulses(beep, music) -> list[dict]:
    """고르게 되풀이되는 짧은 삐 → 한 줄. 예: 0.2짜리 삐가 3초마다 네 번 → 9초 남짓한 줄 하나. at은 울린 때들이다"""
    on, rows, row = np.flatnonzero((beep >= PULSE) & (beep > music)), [], []
    each = [(int(r[0]) * CELL, int(r[-1] + 1) * CELL) for r in np.split(on, np.flatnonzero(np.diff(on) > 5) + 1) if 0 < len(r) <= 26]
    for x in [*each, None]:
        if row and (x is None or not APART[0] <= x[0] - row[-1][0] <= APART[1]):
            wait = np.diff([a for a, _ in row])
            if len(row) >= TIMES and wait.max() <= 2.5 * wait.min():
                rows.append({"group": "alarm", "text": "삐 소리", "startMs": row[0][0], "endMs": row[-1][1], "sure": 1.0, "most": S.GLANCE, "at": [a for a, _ in row]})
            row = []
        row.append(x)
    return rows


class Ear:
    """소리를 이어서 받아(16,000Hz, 한 갈래, 16비트) 자막 줄을 만든다. 때는 모두 처음 받은 소리부터의 ms다"""

    def __init__(self, category: str | None = None, model=None) -> None:
        z = np.load(S.MEL)
        self.model, self.bank, self.look = model or S.load(), z["fb"], z["win"]
        self.rule, self.sport = Q.rule_of(category), category == "스포츠"
        self.sound, self.base = np.zeros(EDGE, "float32"), -EDGE  # base는 sound의 첫 칸이 몇 번째 소리인지. 앞은 조용한 소리로 채운다
        self.score, self.first = np.zeros((0, len(S.GROUPS)), "float32"), 0  # first는 score의 첫 칸 번호
        self.rows: list[dict] = []
        self.songs: list[dict] = []
        self.loud = np.zeros((0, B.BARS))  # 막대 한 칸(B.STEP ms)마다의 세기. 첫 칸은 loud_at번째다
        self.loud_at, self.count = 0, 0

    @property
    def heard(self) -> int:
        """여기까지 정했다(ms)"""
        return (self.first + len(self.score)) * CELL

    def feed(self, pcm: bytes) -> bool:
        """소리를 더 넣는다. 새로 정한 것이 있으면 True"""
        self.sound, new = np.concatenate([self.sound, np.frombuffer(pcm, "<i2").astype("float32") / 32768]), False
        while len(self.sound) >= SPAN:
            got = self.model.run(None, {"mel": S.mel(self.sound[:SPAN], self.bank, self.look)})[0][0, 62:187]
            self.score = np.concatenate([self.score, got])
            self._bars(self.sound[EDGE : EDGE + STEP + B.SIZE])
            self.sound, self.base, new = self.sound[STEP:], self.base + STEP, True
            old = max(0, len(self.score) - KEEP // CELL)
            self.score, self.first = self.score[old:], self.first + old
            if self.rule.sounds:
                self._sounds()
            if self.rule.tune:
                self._songs()
            self.rows = [r for r in self.rows if r["endMs"] > self.heard - KEEP]
        return new

    def _number(self) -> int:
        self.count += 1
        return self.count

    def _sounds(self) -> None:
        a = max(0, len(self.score) - PAST)
        at = (self.first + a) * CELL
        found = [r | {"startMs": r["startMs"] + at, "endMs": r["endMs"] + at} for r in S.sounds(self.score[a:], S.least(LIVE, self.rule)) + more(self.score[a:])]
        for r in found:
            if self.sport and r["group"] == "clap":
                r["most"] = CHEER
            most, r["till"] = r.pop("most", None), r["endMs"]  # till은 소리가 진짜로 끝난 때, endMs는 자막을 끄는 때
            if r["group"] in AMBIENT:
                for q in self.rows:  # 이미 띄운 물이 이어진다. 4초까지만 늘린다
                    if q["group"] == r["group"] and r["startMs"] <= q["endMs"] and q["startMs"] < r["endMs"]:
                        q["endMs"] = max(q["endMs"], min(r["endMs"], q["startMs"] + S.GLANCE))
                continue
            same = next((q for q in self.rows if q["group"] == r["group"] and r["startMs"] < q.get("till", q["endMs"]) + 300 and q["startMs"] < r["till"] + 300), None)
            if same:  # 이미 낸 소리가 이어진다. 시작과 이름은 바꾸지 않는다
                same["endMs"] = max(same["endMs"], r["endMs"] if most is None else min(r["endMs"], same["startMs"] + most))
                same["till"] = max(same.get("till", 0), r["till"])
                continue
            if "at" in r:  # 네 번 울린 뒤에야 안다. 화면에서 아직 지나가지 않은 울림부터 띄운다
                r["startMs"] = next((a + at for a in r.pop("at") if a + at >= self.heard - RECENT), None)
                if r["startMs"] is None:
                    continue
            if most is not None:
                r["endMs"] = min(max(r["endMs"], r["startMs"] + Q.LEAST), r["startMs"] + most)
            if S.fresh(self.rows, [r]):
                self.rows += Q.cards([r | {"id": self._number()} | ({"important": True} if Q.important(r) else {})], self.rule)
        # 물과 비는 한 번에 4초까지, 1분에 한 번만 띄운다. 불은 올린 영상에서만 쟀으므로 내지 않는다
        water = [r for r in found if r["group"] in ("flow", "rain") and r["startMs"] >= self.heard - RECENT]
        self.rows += [r | {"id": self._number()} for r in S.scene(self.rows, water)]
        self.rows.sort(key=lambda r: r["startMs"])

    def _bars(self, x) -> None:
        self.loud = np.concatenate([self.loud, B.loudness(np.concatenate([x, np.zeros(1, "float32")]) * 32768, SR * B.STEP // 1000)[: STEP * 1000 // SR // B.STEP]])
        old = max(0, len(self.loud) - KEEP // B.STEP)
        self.loud, self.loud_at = self.loud[old:], self.loud_at + old

    def _songs(self) -> None:
        """음악이 흐르는 동안들. 앞에서 낸 것과 이어지면 끝만 늘린다"""
        at = self.first * CELL
        known = [(s["startMs"] - at, s["endMs"] - at) for s in self.songs]
        # 아직 못 들은 뒤는 조용하다고 본다. 그냥 두면 끝에 걸린 짧은 소리를 길게 늘려 음악으로 본다 (16편에서 헛 막대 18초 → 0초, 2026-12-30)
        for a, b in B.tunes(np.append(self.score[:, S.GROUPS.index("music")], np.zeros(B.MEAN // CELL // 2, "float32")), known):
            a, b = a + at, b + at
            same = next((s for s in self.songs if a < s["endMs"] + 4000 and s["startMs"] < b + 4000), None)
            if same:
                same["endMs"] = max(same["endMs"], b)
            else:  # 잔잔하게 시작한 음악은 커진 뒤에야 안다. 시작한 때를 그대로 적으면 처음 5초만 나오는 "음악"이라는 이름이 지나가 버리고 막대만 뜬다
                self.songs.append({"id": self._number(), "startMs": max(a, self.heard - GONE), "endMs": b})
        self.songs = [s for s in self.songs if s["endMs"] > self.heard - KEEP]

    def cues(self) -> list[dict]:
        """화면에 줄 자막 줄. 모양은 올린 영상(I3)과 같다"""
        same = {"version": 1, "speaker": None, "style": "default"}
        out = [M.dress(same | {"layer": 0, "cueType": "sfx"} | {k: r[k] for k in ("id", "startMs", "endMs", "text", "important") if k in r}) for r in self.rows]
        for c, r in zip(out, self.rows):
            if r.get("fly"):
                next(w for w in c["words"] if "effect" in w)["fly"] = r["fly"]
        for s in self.songs:
            a = max(s["startMs"], self.loud_at * B.STEP) // B.STEP
            loud = self.loud[a - self.loud_at : s["endMs"] // B.STEP - self.loud_at]
            if len(loud):  # 오래 이어진 음악은 남긴 데부터 보낸다. 이름은 처음 5초만 나온다
                music = {"endMs": s["endMs"], "stepMs": B.STEP, "bars": B.digits(loud, np.percentile(self.loud, 97, axis=0)), "corner": "rb"}
                out.append(same | {"layer": 1, "cueType": "bgm", "text": "음악", "id": s["id"], "startMs": a * B.STEP, "endMs": max(s["startMs"] + 5000, (a + 1) * B.STEP), "music": music})
        out = [c | {"text": f"[{c['text']}]"} if c["cueType"] == "sfx" and not c["text"].startswith("[") else c for c in out]
        return sorted(out, key=lambda c: c["startMs"])


def sound_of(before: bytes, part: bytes, pts: int, duration: float) -> bytes:
    """조각의 소리를 조각 길이에 꼭 맞춘다. 압축된 소리는 앞이 있어야 풀리므로 앞 조각을 붙여 풀고, 화면이 시작하는 때(pts)부터 쓴다"""
    import av

    long = round(duration * SR)
    out = np.zeros(long, "<i2")  # 소리가 빠진 곳은 조용한 채로 둔다. 당기면 뒤의 자막이 모두 어긋난다
    for data in (before + part, part) if before else (part,):
        try:
            with av.open(io.BytesIO(data), format="mpegts") as box:
                to, at = av.AudioResampler("s16", "mono", SR), None
                for frame in box.decode(audio=0):
                    if at is None:
                        far = float(frame.pts * frame.time_base) - pts / 90000
                        if abs(far) > 30:  # 앞 조각과 시각이 이어지지 않는다
                            raise ValueError
                        at = round(far * SR)
                    for p in to.resample(frame):
                        x = p.to_ndarray()[0]
                        a, b = max(0, -at), min(len(x), long - at)
                        if a < b:
                            out[at + a : at + b] = x[a:b]
                        at += len(x)
            return out.tobytes()
        except (av.FFmpegError, IndexError, ValueError):  # IndexError는 소리가 없는 방송이다
            continue
    return out.tobytes()


class Live:
    """방송 하나. S3의 조각을 차례로 받아 듣고 captions.json을 쓴다"""

    def __init__(self, s3, bucket: str, live_id: str, ear: Ear, talk=None, read=None) -> None:
        self.read, self.bodies, self.looked = read, [], -LOOKS  # read는 laugh_spot.reader(). 없으면 화면을 보지 않는다. bodies는 최근 조각들의 (시작한 때, 첫 화면의 시각, 내용)
        self.talk = talk  # live_lines.Talk. 없으면 대사를 만들지 않는다
        self.s3, self.bucket, self.folder, self.ear = s3, bucket, f"hls/live/{live_id}/", ear
        self.next: int | None = None
        self.before, self.at, self.parts, self.last = b"", 0, {}, time.monotonic()

    def get(self, name: str, read: bool = True):
        from botocore.exceptions import ClientError

        try:
            got = (self.s3.get_object if read else self.s3.head_object)(Bucket=self.bucket, Key=self.folder + name)
        except ClientError as e:
            if e.response["Error"]["Code"] in ("404", "403", "NoSuchKey", "AccessDenied"):  # 목록 권한이 없으면 없는 파일을 HEAD는 403, GET은 AccessDenied라고 한다
                return None
            raise
        return got["Metadata"], got["Body"].read() if read else b""

    def step(self) -> bool | None:
        """조각 하나를 듣는다. 새 조각이 없으면 False, 방송이 끝났으면 None"""
        if self.next is None:
            listed = self.get("index.m3u8", read=False)
            if not listed:
                return False
            self.next = max(0, int(listed[0]["last"]) - 4)  # 막 들어온 시청자가 보는 자리부터 듣는다. 밀린 조각은 금방 따라잡는다
        got, skipped = self.get(f"{self.next:06}.ts"), 0
        if not got and time.monotonic() - self.last > HOLE:
            skipped = next((k for k in (1, 2, 3) if self.get(f"{self.next + k:06}.ts", read=False)), 0)
            if not skipped:
                end = self.get("index.m3u8", read=False)
                return None if end and "ended" in end[0] else False
            got = self.get(f"{self.next + skipped:06}.ts")
        if not got:
            return False
        meta, body = got
        long = float(meta["duration"])
        for k in range(skipped):  # 빠진 조각도 재생목록에는 같은 길이로 들어간다
            self._hear(self.next + k, long, bytes(round(long * SR) * 2))
        if self.read:
            self.bodies = [b for b in self.bodies if b[0] > self.at - SEEN] + [(self.at, int(meta["pts"]), body)]
        self._hear(self.next + skipped, long, sound_of(b"" if skipped else self.before, body, int(meta["pts"]), long))
        self.before, self.next, self.last = body, self.next + skipped + 1, time.monotonic()
        return True

    def _hear(self, n: int, long: float, pcm: bytes) -> None:
        self.parts[n] = self.at
        self.at += len(pcm) // 2 * 1000 / SR
        if self.talk:
            self.talk.feed(pcm)
        new = self.ear.feed(pcm)
        if new and self.read:
            self._laughs()
        self.parts = {k: v for k, v in self.parts.items() if v > self.at - KEEP}
        if new or self.talk and self.talk.fresh:
            self._write()

    def _laughs(self) -> None:
        """새 웃음소리 줄마다 글자를 띄울 자리를 한 번 찾는다. 찾지 못하면 줄만 나온다"""
        for r in self.ear.rows:
            if r["text"] != "웃음소리" or "fly" in r or r["startMs"] + 1000 + M.SPAN > self.at:
                continue
            r["fly"] = None
            if r["startMs"] - self.looked < LOOKS:
                continue
            self.looked = r["startMs"]
            try:
                r["fly"] = F.of_parts(self.bodies, r, self.read)
            except Exception as e:  # noqa: BLE001  여기서 멈추면 같은 조각을 다시 들어 뒤의 자막이 모두 밀린다
                print("화면을 보지 못함:", type(e).__name__, flush=True)

    def _write(self) -> None:
        said = self.talk.cues(self.at) if self.talk else []
        cues = sorted(self.ear.cues() + said, key=lambda c: c["startMs"])
        body = json.dumps({"talk": bool(self.talk and self.talk.on), "parts": {k: round(v) for k, v in self.parts.items()}, "cues": cues}, ensure_ascii=False)
        self.s3.put_object(Bucket=self.bucket, Key=self.folder + "captions.json", Body=body.encode(), ContentType="application/json", CacheControl="public, max-age=1")

    def run(self) -> None:
        try:
            self._run()
        finally:
            if self.talk:
                self.talk.close()

    def _run(self) -> None:
        while time.monotonic() - self.last < 120:  # 2분 동안 조각이 없으면 끝난 것으로 본다
            try:
                got = self.step()
                if not got and self.talk and self.talk.fresh:  # 마지막 조각 뒤에 도착한 대사도 적는다
                    self._write()
            except Exception as e:  # noqa: BLE001  한 번의 실패로 남은 방송의 자막이 모두 멈추면 안 된다. 글에 주소가 나올 수 있어 종류만 적는다
                print("다시 해 봄:", type(e).__name__, flush=True)
                got = False
            if got is None:
                return
            if not got:
                time.sleep(0.5)


def main() -> None:
    from urllib.request import urlopen

    import boto3
    from botocore.config import Config

    api, bucket, model, read = os.environ["API"], os.environ["MEDIA_BUCKET"], S.load(), F.reader()
    s3 = boto3.client("s3", region_name="ap-northeast-2", config=Config(connect_timeout=2, read_timeout=5))
    speak = None
    # 라이브 대사 자막 켜는 법: 서버에서 captions.sh live talk (LIVE_TALK=on을 넣어 준다). 켜면 방송 소리가 AWS로 가고 돈이 드니 팀이 정한 뒤에 켠다
    if os.environ.get("LIVE_TALK") == "on":
        import live_lines as speak

        Q.G.read_key()  # 구글을 쓸 때 키가 없으면 켜지 않고 여기서 멈춘다
    on: dict[str, threading.Thread] = {}
    print("준비됨", flush=True)
    while True:
        try:
            with urlopen(f"{api}/lives", timeout=5) as reply:
                lives = json.loads(reply.read())["items"]
        except (OSError, ValueError, KeyError) as e:
            print("방송 목록을 받지 못함:", type(e).__name__, flush=True)
            lives = []
        on = {k: t for k, t in on.items() if t.is_alive()}
        for x in lives:
            if x["live_id"] in on or len(on) >= MOST or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", x["live_id"]):
                continue
            on[x["live_id"]] = threading.Thread(target=Live(s3, bucket, x["live_id"], Ear(x.get("category"), model), speak and speak.Talk().start(), read).run, daemon=True)
            on[x["live_id"]].start()
            print("듣기 시작:", x["live_id"], flush=True)
        time.sleep(5)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        ear, data = Ear(), Path(sys.argv[1]).read_bytes()
        for a in range(0, len(data), 2 * SR * 2):
            ear.feed(data[a : a + 2 * SR * 2])
        for c in ear.cues():
            print(f"{c['startMs'] / 1000:.1f}~{c['endMs'] / 1000:.1f}초 {c['text']}")
    else:
        main()
