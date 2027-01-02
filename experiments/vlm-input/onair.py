"""방송 중인 라이브 하나에 화면 해설을 넣는다. S3에 올라오는 2초 조각을 받아 live.py에 흘려보내고,
돌아온 해설을 목소리로 바꿔 말이 없는 자리에 섞은 조각(000012-ad.ts)을 시청자가 볼 차례가 되기 전에 올린다.

사용법: python onair.py --live 방송id [--custom 설정 이름] [--voice gemini|windows] [--delay 20] [--script 대본.json] [--keep]
"""

import argparse
import io
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from queue import Queue
from typing import NamedTuple

import av
import cv2
import numpy as np

import voice
from common import DATA, HEARD, HERE, PACE, kill, lines
from custom import Customs
from jobs import Refused
from listen import HEAD, SR
from mix import BEFORE, Mixer, resample
from share import PYTHON
from vlm import MOST, has_key, model

PREFIX = "hls/live"  # infra/live/live.py와 같은 폴더
POLL = 0.3  # 다음 조각이 있는지 묻는 간격
IDLE = 30.0  # 이만큼 조각이 없으면 방송이 끝난 것으로 본다
SKIP = 6.0  # 이만큼 기다려도 없는데 뒤 번호가 있으면 빠진 조각이다. 메인 서버는 3초 뒤에 빈 번호를 채운다
SLACK = 1.0  # 조각이 들쭉날쭉 와도 끊기지 않게 늦춰 흘려보내는 시간
BEHIND = 8.0  # 조각이 완성된 지 이만큼 지나서야 받으면 가장 새 조각으로 건너뛴다
BAD = 3  # 첫 조각부터 읽지 못한 것이 이만큼 이어지면 다룰 수 없는 방송으로 본다
LATE = 3  # 조각이 이만큼 이어서 늦게 오면 시계를 다시 맞춘다
FPS, WIDE = 8, 1920  # live.py에 보내는 그림. 폭은 화면 공유와 같다
OLD = 0.3  # 이보다 늦은 그림은 버린다
SAFE = 1.5  # 자리를 고른 뒤 첫 조각을 섞어 올릴 때까지 넉넉히 잡은 시간
EDGE = 0.3  # 재생목록에 나가기 이만큼 전부터는 조각을 바꾸지 않는다
ROOM = 3 << 30  # 디스크가 이만큼도 안 남으면 방송 영상을 그만 남긴다
REST = 0.5  # 앞 해설과 띄우는 시간


class Part(NamedTuple):
    n: int
    start: float  # 처음 받은 조각의 첫 화면부터 센 초
    duration: float
    end: float  # 방송 서버에서 조각이 완성된 시각


class Store:
    """S3의 방송 폴더. 시각은 이 PC가 아니라 S3의 시계로 센다. 늦으면 안 되는 때를 방송 서버의 시각으로 정하기 때문이다."""

    def __init__(self, live_id):
        import boto3
        from botocore.config import Config
        from botocore.exceptions import BotoCoreError, ClientError

        self.s3 = boto3.client("s3", config=Config(connect_timeout=2, read_timeout=5, max_pool_connections=16))
        self.bucket, self.folder = os.environ["BUCKET"], f"{PREFIX}/{live_id}/"
        self.refused, self.errors = ClientError, (BotoCoreError, ClientError, OSError)
        self.ahead = deque(maxlen=300)  # 이 PC의 시계가 앞선 초. 날짜 머리말은 1초 단위로 내려 적혀 있어 가장 작은 값이 맞다

    def told(self, answer):
        date = answer.get("ResponseMetadata", {}).get("HTTPHeaders", {}).get("date")
        if date:
            self.ahead.append(time.time() - parsedate_to_datetime(date).timestamp())
        return answer

    def now(self):
        return time.time() - min(self.ahead, default=0.0)

    def newest(self, after=-1):
        """after보다 큰 번호 가운데 가장 큰 것. 없으면 after."""
        pages = self.s3.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=self.folder, StartAfter=f"{self.folder}{after:06}.ts" if after >= 0 else self.folder)
        found = [int(m[1]) for p in pages for o in self.told(p).get("Contents", []) if (m := re.search(r"/(\d+)\.ts$", o["Key"]))]
        return max(found, default=after)

    def get(self, n):
        """(내용, 메타데이터). 아직 없으면 None. 목록 권한에 따라 없는 파일에도 403이 온다."""
        try:
            got = self.told(self.s3.get_object(Bucket=self.bucket, Key=f"{self.folder}{n:06}.ts"))
            return got["Body"].read(), got["Metadata"]
        except self.refused as why:
            self.told(why.response)
            if why.response["Error"]["Code"] in ("404", "403", "NoSuchKey", "AccessDenied"):
                return None
            raise

    def kept(self):
        """이미 올린 ad.json의 해설. 워커를 껐다 켜도 앞의 해설을 지우지 않는다."""
        try:
            return json.loads(self.s3.get_object(Bucket=self.bucket, Key=self.folder + "ad.json")["Body"].read())["lines"]
        except self.refused as why:
            if why.response["Error"]["Code"] in ("404", "403", "NoSuchKey", "AccessDenied"):
                return []
            raise

    def put(self, name, body, kind, cache):
        self.told(self.s3.put_object(Bucket=self.bucket, Key=self.folder + name, Body=body, ContentType=kind, CacheControl=cache))


EARLY = 5.0  # 말하려는 시각보다 이만큼까지만 앞당긴다. 더 앞이면 아직 안 보이는 일을 말하게 된다
SLOW = "목소리가 늦어 다음 해설부터 말했습니다."


def opens(parts, now, delay):
    """지금부터 만들어도 제때 올릴 수 있는 첫 시각. 방송 소리를 줄이기 시작하는 곳까지 들어가야 한다."""
    for i, p in enumerate(parts):
        if now + SAFE < p.end + delay:
            return p.start + BEFORE + 0.1 if i else p.start  # 조각의 소리는 화면보다 조금 어긋나 시작한다
    return float("inf")


def choose(slots, clip, begin, fit):
    """(시작, 소리)와 까닭. 들어갈 수 있는 가장 긴 자리를 고른다. begin 전은 이미 늦었거나 앞 해설이 있는 곳이다."""
    rooms = sorted(((s["end"] - max(s["start"], begin), max(s["start"], begin)) for s in slots), key=lambda r: (-r[0], r[1]))
    for room, at in rooms:
        if room > 0 and (one := fit(clip, room)) is not None:
            return (at, one), ""
    whole = any(fit(clip, s["end"] - s["start"]) is not None for s in slots)
    return None, "늦음" if whole else "김"


def settle(slots, line, clip, soon, free, fit, later=()):
    """해설 하나의 자리. ((시작, 소리), "")나 (None, 까닭)을 준다. 말하려는 시각(line["at"])과 가장 가까운 곳에 넣는다.

    soon: 이보다 앞은 이미 나갔다. free: 앞 해설이 끝나는 시각. later: 같은 묶음에서 뒤에 말할 해설들. 그 몫은 남겨 둔다.
    """
    at = line.get("at")

    def home(t):
        return min(slots, key=lambda s: max(s["start"] - t, t - s["end"], 0.0))

    def search(begin, later):
        if at is None:
            return choose(slots, clip, begin, fit)[0]
        tries = []
        for s in slots:
            low, ends = max(s["start"], begin, (min(at, s["end"]) if s is home(at) else at) - EARLY), [s["end"]]
            if here := [x for x in later if x["at"] is not None and home(x["at"]) is s]:
                left = s["end"] - sum(len(x["text"]) / PACE + REST for x in here)
                ends = [left, s["end"]] if s is home(at) else [min(left, here[0]["at"] - REST)]  # 남의 자리는 빼앗지 않는다
            for end in ends:
                if end > low and (one := fit(clip, end - low)) is not None:
                    start = min(max(at, low), max(low, end - len(one) / voice.RATE))
                    tries.append((abs(start - at), start, one))
                    break
        return min(tries, key=lambda x: x[:2])[1:] if tries else None

    if spot := search(max(soon, free), later):
        return spot, ""
    if not search(float("-inf"), ()):
        return None, "김"
    return None, "늦음" if search(free, later) else "겹침"


def ready(made, later, soon):
    """목소리를 기다린다. 기다리다가 먼저 완성된 다음 해설까지 늦게 되면 그만 기다리고 False를 준다. later: (해설, 목소리)들"""
    while not made.done():
        if any(x["at"] is not None and m.done() and not m.cancelled() and not m.exception() and soon() >= x["at"] for x, m in later):
            return False
        wait([made], 0.05)
    return True


def pictures(ts, start):
    """(시각, JPEG)를 1초에 FPS장씩 준다."""
    with av.open(io.BytesIO(ts), format="mpegts") as box:
        box.streams.video[0].thread_type = "AUTO"
        first, want = None, 0.0
        for frame in box.decode(video=0):
            first = frame.time if first is None else first
            t = frame.time - first
            if t + 1e-3 < want:
                continue
            want = (int(t * FPS + 1e-3) + 1) / FPS
            wide = min(WIDE, frame.width)
            image = frame.reformat(wide, round(frame.height * wide / frame.width / 2) * 2, "bgr24").to_ndarray()
            yield start + t, cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def sounds(seg, rate):
    """섞는 쪽이 이미 푼 소리를 16kHz 한 채널로 바꿔 0.1초씩 (시작 시각, int16)으로 준다."""
    if seg.pcm is None:
        return
    wav = (np.clip(resample(seg.pcm.mean(1), rate, SR), -1, 1) * 32767).astype(np.int16)
    step = SR // 10
    for i in range(0, len(wav), step):
        yield seg.heard + i / SR, wav[i:i + step].tobytes()


class Feed:
    """live.py 하나와, 방송을 제 빠르기로 흘려보내는 시계. begin에 0초의 그림을 보내므로 live.py의 t가 곧 방송의 초다."""

    hear = None  # live.py의 말을 듣는 함수. 묶음은 start 뒤에만 온다
    custom = None

    def __init__(self, name, every, vlm, command=None):
        command = command or [str(PYTHON), "-W", "ignore", str(HERE / "live.py")]
        env = {k: v for k, v in os.environ.items() if k != "VLM"} | {"PYTHONUTF8": "1"} | ({"VLM": "gemini"} if vlm else {})
        self.run = subprocess.Popen([*command, f"--name={name}", "--every", str(every), "--patient"], cwd=HERE, env=env,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.pipe, self.order = threading.Lock(), threading.Lock()  # order: 탐지 영역을 바꾼 차례를 지킨다
        self.ready, self.first, self.over = threading.Event(), threading.Event(), threading.Event()
        self.images, self.waves = Queue(), Queue()
        self.begin, self.shifts, self.sent, self.dropped = None, deque(maxlen=60), 0, 0
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        for line in self.run.stdout:
            try:
                said = json.loads(line)
            except ValueError:
                continue  # 모델이 찍은 안내 글
            if not isinstance(said, dict):
                continue
            if said.get("state") == "on" and self.begin:
                self.shifts.append(said["t"] - (time.monotonic() - self.begin))
            elif said.get("state") == "ready":
                self.ready.set()
            elif "bundle" in said or "answer" in said:
                self.hear(said)
        self.over.set()
        self.ready.set()

    def shift(self):
        """live.py의 t에서 방송의 초를 뺀 값. t는 0.1초 단위로 온다."""
        return round(statistics.median(self.shifts), 2) if self.shifts else None

    def start(self, begin):
        with self.order:
            self.begin = begin
            if self.custom:
                self.tell()
        threading.Thread(target=self.show, daemon=True).start()
        threading.Thread(target=self.play, daemon=True).start()

    def change(self, custom):
        """탐지 영역을 바꾼다. 아직 시작하지 않았으면 start가 보낸다."""
        with self.order:
            self.custom = custom
            if self.begin is not None:
                self.tell()

    def tell(self):
        self.give(b"C", 0, json.dumps(self.custom, ensure_ascii=False).encode())

    def give(self, kind, t, body):
        try:
            with self.pipe:
                self.run.stdin.write(HEAD.pack(kind, t, len(body)) + body)
                self.run.stdin.flush()
        except (OSError, ValueError):
            self.over.set()

    def wait(self, t):
        """제 차례까지 기다리고, 늦은 초를 돌려준다."""
        time.sleep(max(0.0, self.begin + t - time.monotonic()))
        return time.monotonic() - self.begin - t

    def show(self):
        while (one := self.images.get()) and not self.over.is_set():
            if self.wait(one[0]) > OLD and self.first.is_set():
                self.dropped += 1  # 늦은 그림을 보내면 그 뒤가 모두 밀린다
                continue
            self.give(b"J", 0, one[1])
            if not self.sent:  # live.py는 이 그림이 닿은 때부터 센다
                self.begin = max(self.begin, time.monotonic() - one[0])
            self.sent += 1
            self.first.set()

    def play(self):
        self.first.wait()
        while (one := self.waves.get()) and not self.over.is_set():
            t, body = one
            self.wait(t + len(body) / 2 / SR)
            self.give(b"S", max(t, 1e-6), body)  # 시작 시각을 적어 보내므로 늦게 가도 제자리에 놓인다

    def close(self):
        self.over.set()
        self.first.set()
        self.images.put(None)
        self.waves.put(None)
        kill(self.run)


def prepare(out, title, every, vlm, command=None):
    """live.py를 켜고 (결과 폴더, Feed)를 준다. 모델이 다 켜졌는지는 Feed.ready로 안다."""
    base = name = time.strftime(f"{title} %Y-%m-%d %H.%M.%S")
    k = 2
    while (out / name).exists():
        name, k = f"{base} ({k})", k + 1
    (out / name).mkdir(parents=True)
    return out / name, Feed(name, every, vlm, command)


class Desk:
    """live.py 한 번이 도는 동안의 해설. 받은 답을 차례로 목소리로 바꾸고 자리를 골라 섞어 올린다."""

    def __init__(self, store, speak, delay, log, lines, script=(), think=2.0, fit=voice.fit, mixer=None, keep=None):
        """keep: 방송 조각을 남길 폴더. review.py가 이것으로 방송을 다시 튼다. None이면 남기지 않는다."""
        self.keep, self.store, self.speak, self.delay, self.log, self.lines, self.fit = keep, store, speak, delay, log, lines, fit
        self.script, self.think, self.turn = script, think, 0
        self.mixer, self.lock, self.parts = mixer or Mixer(), threading.Lock(), deque(maxlen=60)
        self.bundles, self.jobs, self.free, self.feed = {}, Queue(), 0.0, None
        self.pool, self.voices = ThreadPoolExecutor(4), ThreadPoolExecutor(MOST)
        threading.Thread(target=self.work, daemon=True).start()

    def save(self, name, body):
        if self.keep:
            try:
                if shutil.disk_usage(self.keep).free < ROOM:
                    raise OSError(None, "디스크에 남은 자리가 적음")
                (self.keep / name).write_bytes(body)
            except OSError as why:  # 영상을 못 남겨도 해설은 계속 나가야 한다
                self.keep = None
                print(f"방송 영상을 그만 남김: {why.strerror}", flush=True)

    def add(self, n, ts, end):
        with self.lock:
            start, duration = self.mixer.add(n, ts)
            self.parts.append(part := Part(n, start, duration, end))
            owed = self.mixer.touched(n)
        self.save(f"{n:06}.ts", ts)
        if owed:  # 앞 조각에 놓은 해설이 이 조각까지 이어진다
            self.jobs.put((self.rest, n))
        return part

    def hear(self, said):
        """live.py가 묶음을 보냈거나 답을 받았다."""
        if one := said.get("bundle"):
            one["at"] = self.store.now()
            if one["asked"]:
                self.bundles[one["n"]] = one
            if self.script and one["asked"]:
                text, self.turn = self.script[self.turn % len(self.script)], self.turn + 1
                threading.Timer(self.think, self.hear, [{"answer": one["n"], "text": text}]).start()
        elif one := self.bundles.pop(said["answer"], None):
            self.jobs.put((self.line, one, said, self.store.now()))

    def work(self):
        while job := self.jobs.get():
            try:
                job[0](*job[1:])
            except Exception as why:  # 해설 하나 때문에 방송 전체의 해설이 멈추면 안 된다
                which = {"n": job[1]["n"], "text": job[2].get("text", "")} if job[0] == self.line else {}
                self.log(**which, result="실패", why=f"{type(why).__name__}: {why}")
        self.voices.shutdown()
        self.pool.shutdown()  # 하던 해설을 다 올린 뒤에 닫는다

    def line(self, bundle, said, answered):
        with self.lock:
            ended = next((p.end for p in self.parts if p.start + p.duration >= bundle["sent"]), bundle["at"])
        spent = {"bundle": bundle["at"] - ended, "answer": answered - ended}  # 묶음의 마지막 화면이 든 조각이 완성된 때부터 센 초
        row = {"n": bundle["n"], "sent": bundle["sent"], "text": "", "spent": spent}
        told = [x for x in lines(said) if not x.get("heard")]
        if not told:
            return self.log(**row, result="실패" if "error" in said else "할 말 없음", why=said.get("error") or (HEARD if lines(said) else ""))
        made = [self.voices.submit(self.speak, one["text"]) for one in told]  # 한꺼번에 만들고 넣는 것은 차례로 한다
        for i, one in enumerate(told):
            try:
                self.lay(bundle, one, made[i], list(zip(told, made))[i + 1:], ended, {**row, "text": one["text"], "spent": dict(spent)})
            except Exception as why:  # 하나가 잘못돼도 같은 묶음의 다음 해설은 넣는다
                self.log(n=bundle["n"], text=one["text"], result="실패", why=f"{type(why).__name__}: {why}")

    def soon(self):
        """지금부터 만들어도 제때 올릴 수 있는 첫 시각. 조각은 다른 줄기가 더하므로 잠그고 본다."""
        with self.lock:
            return opens(self.parts, self.store.now(), self.delay)

    def lay(self, bundle, one, made, later, ended, row):
        """해설 하나를 자리에 놓고 올린다."""
        spent = row["spent"]
        try:
            if not ready(made, later, self.soon):
                raise voice.Failed(SLOW)
            clip = made.result()
        except voice.Failed as why:
            return self.log(**row, result="실패", why=str(why))
        spent["voice"] = self.store.now() - ended
        row["length"] = len(clip) / voice.RATE
        with self.lock:
            begin = opens(self.parts, self.store.now(), self.delay)
            spot, why = settle(bundle["slots"], one, clip, begin, self.free, self.fit, [x for x, _ in later])
            if not spot:
                return self.log(**row, result=why, slots=bundle["slots"], begin=begin)
            at, clip = spot
            numbers = self.mixer.lay(at, clip)
            home = max((p for p in self.parts if p.start <= at), key=lambda p: p.start)
        row |= {"at": at, "duration": len(clip) / voice.RATE, "parts": numbers}
        margins = self.send(numbers)
        if None in margins:
            with self.lock:
                self.mixer.clips.pop()
            self.send([n for n, m in zip(numbers, margins) if m is not None])  # 해설의 일부만 나가지 않게 되돌린다
            return self.log(**row, result="늦음", why=f"{numbers[margins.index(None)]}번 조각을 제때 올리지 못함")
        spent["uploaded"] = self.store.now() - ended
        self.free = at + row["duration"] + REST
        self.lines.append({"n": home.n, "offset": round(at - home.start, 2), "duration": round(row["duration"], 2), "text": row["text"]})
        self.log(**row, result="올림", margin=min(margins, default=None), shift=self.feed and self.feed.shift())
        tell(self.store, self.lines)

    def rest(self, n):
        margin = self.send([n])[0]
        self.log(part=n, result="올림" if margin is not None else "늦음", margin=margin)

    def send(self, numbers):
        """해설을 섞은 조각들을 한꺼번에 올리고, 저마다 재생목록에 나가기까지 남은 초를 돌려준다. 올리지 못한 것은 None."""
        with self.lock:
            bodies = [self.mixer.make(n) for n in numbers]
            untils = [next(p.end for p in self.parts if p.n == n) + self.delay for n in numbers]
        if not numbers or self.store.now() > min(untils) - EDGE:  # 하나라도 늦으면 말이 중간에 끊기므로 모두 올리지 않는다
            return [None] * len(numbers)
        return list(self.pool.map(self.put, numbers, bodies, untils))

    def put(self, n, body, until):
        try:
            self.store.put(f"{n:06}-ad.ts", body, "video/mp2t", "public, max-age=31536000, immutable")
        except getattr(self.store, "errors", (OSError,)):
            return None
        left = until - self.store.now()
        if left <= 0:  # 올리는 사이에 이미 나갔다
            return None
        self.save(f"{n:06}-ad.ts", body)
        return left

    def close(self):
        self.jobs.put(None)


def tell(store, lines):
    """ad.json. 이 파일이 있으면 방송 서버가 해설 재생목록을 내보내기 시작한다."""
    store.put("ad.json", json.dumps({"lines": list(lines)}, ensure_ascii=False).encode(), "application/json", "public, max-age=1")


class Onair:
    def __init__(self, store, live_id, speak, delay=20.0, every=2.0, custom=None, script=(), think=2.0, out=DATA / "out", command=None,
                 warm=None, spend=lambda seconds: "", keep=False):
        """keep: 방송 조각도 남긴다. warm: 미리 켜 둔 (폴더, Feed). spend(초): 해설을 만든 시간을 알리고, 그만둘 까닭을 듣는다. 비었으면 계속한다."""
        self.store, self.id, self.speak, self.delay = store, live_id, speak, delay
        self.every, self.custom, self.script, self.think = every, custom, script, think
        self.out, self.command, self.warm, self.spend, self.folders = out, command, warm, spend, []
        self.keep = keep
        self.lines, self.last, self.longest, self.bad = deque(maxlen=50), 0.0, 2.0, 0
        self.errors, self.feed = getattr(store, "errors", (OSError,)), None

    def change(self, custom):
        """방송 중에 탐지 영역을 바꾼다. None이면 기본 방식으로 돌아간다."""
        self.custom = custom
        if self.feed:
            self.feed.change(custom)

    def arrive(self, after):
        """after보다 뒤 조각이 올라올 때까지 기다린다. 방송이 끝났으면 None."""
        while time.monotonic() - self.last < IDLE:
            if self.ask(self.store.newest, after) not in (None, after):
                return True
            time.sleep(1)
        return None

    def ask(self, call, *what):
        try:
            return call(*what)
        except self.errors as why:
            print(f"S3에 닿지 못함: {type(why).__name__}", flush=True)
            time.sleep(1)
            return None

    def go(self):
        seen, self.last, self.quit = self.store.newest(), time.monotonic(), False
        self.lines.extend(self.ask(self.store.kept) or [])
        print(f"{self.id}: {seen}번 다음 조각을 기다림", flush=True)
        while self.arrive(seen):
            seen, why = self.session(seen)
            print(f"{self.id}: {seen}번에서 멈춤 - {why}", flush=True)
            if why == "끝" or self.quit:
                return
            if self.bad >= BAD:
                raise SystemExit("이 방송의 조각을 읽을 수 없어 해설을 멈춥니다.")
        print(f"{self.id}: 방송이 끝남", flush=True)

    def session(self, seen):
        """live.py를 켜고 조각을 흘려보낸다. 방송이 끊기거나 이어지지 않으면 모두 버리고 돌아온다. (마지막 번호, 까닭)"""
        (folder, feed), self.warm = self.warm or prepare(self.out, f"라이브 {self.id}", self.every, not self.script, self.command), None
        self.folders.append(folder)

        def log(**row):
            row = {"time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), **trim(row)}
            text = json.dumps(row, ensure_ascii=False)
            print(text, flush=True)
            try:
                with (folder / "onair.jsonl").open("a", encoding="utf-8") as f:
                    f.write(text + "\n")
            except OSError as why:  # 여기서 멈추면 남은 해설이 모두 나가지 않는다
                print(f"기록하지 못함: {why.strerror}", flush=True)

        desk = Desk(self.store, self.speak, self.delay, log, self.lines, self.script, self.think)
        desk.feed, feed.hear, self.feed = feed, desk.hear, feed
        feed.custom = self.custom
        try:
            log(live=self.id, result="맡음", **({"model": "대본"} if self.script else {"model": model(), "tts": voice.model()}))  # 모델을 바꿔 가며 견줄 때 본다
            if self.keep:
                desk.keep = folder / "video"
                desk.keep.mkdir()
            feed.ready.wait()
            if feed.over.is_set():
                raise SystemExit("live.py가 켜지지 않았습니다.")
            self.ask(tell, self.store, self.lines)
            self.last = time.monotonic()  # 모델을 켜는 동안은 조각을 보지 않았다
            while (newest := self.ask(self.store.newest, seen)) is None:  # 옛 조각부터 읽으면 끝까지 늦는다
                if time.monotonic() - self.last > IDLE:
                    return seen, "S3에 닿지 못함"
            seen, why = self.follow(feed, desk, newest)
            log(result="멈춤", why=why, shift=feed.shift(), sent=feed.sent, dropped=feed.dropped)
            return seen, why
        finally:
            feed.close()
            desk.close()

    def follow(self, feed, desk, seen):
        cuts, late, looked = None, 0, time.monotonic()
        counted = looked
        while True:
            now, before = time.monotonic(), counted
            if now - before > 1:
                counted = now
                if why := self.spend(now - before):
                    self.quit = True
                    return seen, why
            if feed.over.is_set():
                return seen, "live.py가 멈춤"
            got = self.ask(self.store.get, seen + 1)
            if not got:
                now = time.monotonic()
                if now - self.last > IDLE:
                    return seen, "끝"
                if now - self.last > SKIP and now - looked > 1:
                    looked = now
                    if self.ask(self.store.newest, seen + 1) not in (None, seen + 1):
                        return seen, f"{seen + 1}번 조각이 빠짐"
                time.sleep(POLL)
                continue
            self.last = time.monotonic()
            ts, meta = got
            if cuts not in (None, meta["cuts"]):
                return seen, "방송이 다시 연결됨"
            cuts = meta["cuts"]
            seen += 1
            if self.store.now() - float(meta["end"]) > BEHIND:
                return seen, "방송보다 뒤처짐"
            try:
                part = desk.add(seen, ts, float(meta["end"]))
            except (ValueError, av.error.FFmpegError) as why:
                self.bad += feed.begin is None
                return seen, f"{seen}번 조각을 읽지 못함: {why}"
            self.bad = 0
            self.longest = max(self.longest, part.duration)
            if feed.begin is None:  # 긴 조각이 와도 다음 것이 제때 닿게 한다
                feed.start(self.last + SLACK + self.longest - part.duration)
            late = late + 1 if self.last > feed.begin + part.start + OLD else 0
            if late >= LATE:
                return seen, "조각이 계속 늦게 옴"
            with desk.lock:
                heard = list(sounds(desk.mixer.find(seen), (desk.mixer.shape or (SR,))[0]))
            for one in heard:
                feed.waves.put(one)
            try:
                for one in pictures(ts, part.start):
                    feed.images.put(one)
            except av.error.FFmpegError:
                print(f"{seen}번 조각의 그림이 깨짐", flush=True)


def trim(x):
    if isinstance(x, dict):
        return {k: trim(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [trim(v) for v in x]
    return round(x, 2) if isinstance(x, float) else x


def settings(ask):
    """worker.py와 함께 쓰는 설정."""
    ask.add_argument("--custom", default="", help="custom.json에 저장한 탐지 범위의 이름")
    ask.add_argument("--voice", choices=("gemini", "windows"), default="gemini")
    ask.add_argument("--delay", type=float, default=20.0, help="조각이 완성되고 해설 재생목록에 나갈 때까지의 초. 방송 서버의 AD_DELAY와 같아야 한다")
    ask.add_argument("--every", type=float, default=2.0)
    ask.add_argument("--script", help="Gemini 대신 차례로 쓸 해설(JSON 글 목록). 무료로 시험할 때 쓴다")
    ask.add_argument("--think", type=float, default=2.0, help="--script일 때 답이 오는 데 걸린 셈 치는 초")


def read_script(file):
    """대본. 없으면 Gemini를 부르므로 키가 있어야 한다."""
    script = json.loads(open(file, encoding="utf-8").read()) if file else []
    if file and not (isinstance(script, list) and script and all(isinstance(x, str) and x.strip() for x in script)):
        raise SystemExit("대본은 비어 있지 않은 글의 목록이어야 합니다.")
    if not script and not has_key():
        raise SystemExit("GEMINI_API_KEY가 없습니다. 무료로 시험하려면 --script를 쓰세요.")
    return script


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--live", required=True)
    ask.add_argument("--keep", action="store_true", help="방송 영상도 out/에 남긴다. review.py로 돌아볼 때 쓴다")
    settings(ask)
    ask = ask.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", ask.live):
        raise SystemExit("방송 id가 잘못됐습니다.")
    script = read_script(ask.script)
    try:
        custom, speak = Customs().find(ask.custom), voice.speaker(ask.voice, True)
    except (Refused, voice.Failed) as why:
        raise SystemExit(str(why)) from None
    Onair(Store(ask.live), ask.live, speak, ask.delay, ask.every, custom, script, ask.think, keep=ask.keep).go()


if __name__ == "__main__":
    main()
