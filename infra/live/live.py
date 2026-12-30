"""방송 조각을 S3에 올리고, 정한 시간만큼 늦게 재생목록에 넣어요.

라이브 서버와 메인 서버가 같은 방송을 받아 이 코드를 똑같이 돌려요.
번호마다 먼저 올라온 조각 하나만 쓰고, 메인 서버는 WAIT초 기다렸다가 빈 번호만 채워요.
누가 죽었는지 판단하지 않아도 방송이 이어져요.

해설을 만드는 프로그램이 ad.json을 올리면 해설용 재생목록 ad.m3u8도 만들어요.
해설이 든 조각({번호}-ad.ts)이 제때 올라온 번호만 그것으로 바꿔 넣어요.

송출 이름은 비밀 키예요. 시청 주소에 쓸 방송 id는 우리 API(backend의 live/studio.py)에 물어봐요.
API가 비어 있으면(내 컴퓨터 시험) 송출 이름을 방송 id로 그대로 써요.

MediaMTX가 /rec/events에 한 줄씩 적어요.
  start <방송 경로>              방송이 시작되거나 다시 연결됨
  seg <방송 경로> <파일> <길이>   2초 조각 하나가 완성됨
"""

import json
import logging
import os
import re
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait
from copy import copy
from itertools import repeat
from pathlib import Path
from queue import Empty, SimpleQueue
from typing import NamedTuple
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from mpegts import first_picture, move_time

BUCKET = os.environ["BUCKET"]
PREFIX = "hls/live"  # CloudFront가 hls/*만 읽을 수 있어요. 7일 뒤 지우는 규칙도 이 폴더에만 걸어요.
DELAY = float(os.environ.get("DELAY", "20"))  # 해설을 만들 시간. 10~25초에서 고르기로 했어요.
# 해설용 재생목록의 버퍼. 비워 두면 DELAY와 같아요.
AD_DELAY = float(os.environ.get("AD_DELAY") or DELAY)
WAIT = float(os.environ.get("WAIT", "0"))  # 라이브 서버는 0, 메인 서버는 3
# 같은 조각을 이만큼 찾아도 없으면 새 방송으로 봐요. 메인 서버가 기다리는 3초보다 길어야 해요.
JOIN = 6
# 조각을 못 올리면 이만큼 다시 해 봐요. 버퍼가 짧아도 잠깐의 오류로 조각을 버리지 않게 따로 정해요.
RETRY = max(18, DELAY - 2)
CUT_WAIT = 5  # 잘렸을 수 있는 조각은 다른 서버가 온전한 것을 올릴 때까지 기다려요.
WINDOW = 15  # 재생목록에 보여 줄 조각 수
IDLE = 30  # 이만큼 조각이 없으면 방송이 끝난 것으로 봐요.
API = os.environ.get("API", "")  # 예) https://audivia.cloud/api/v1
BEAT = 30  # 방송 중이라고 API에 알리는 간격. API는 2분 동안 소식이 없으면 끝난 것으로 봐요.
EVENTS = Path(os.environ.get("EVENTS", "/rec/events"))
ERRORS = (BotoCoreError, ClientError, OSError, ValueError, KeyError)
POOL = ThreadPoolExecutor(8)
# 해설용 재생목록이 느리거나 실패해도 원래 재생목록이 기다리지 않게 따로 돌려요.
AD_JOBS, AD_POOL = ThreadPoolExecutor(8), ThreadPoolExecutor(8)
HOOKS = ThreadPoolExecutor(2)  # API가 느려도 조각 올리기가 기다리지 않게 따로 돌려요.
log = logging.getLogger("live")


class Part(NamedTuple):
    """S3에 올라간 조각. 조각의 메타데이터로 저장해서 두 서버가 같은 값을 봐요."""

    picture: str  # 첫 화면의 지문
    pts: int  # 첫 화면의 시각
    duration: float
    cuts: int  # 이 조각까지 방송이 끊긴 횟수
    end: float  # 조각이 완성된 시각


class Piece(NamedTuple):
    """이 서버가 받아서 아직 올리지 않은 조각."""

    path: Path
    picture: str
    pts: int
    duration: float
    end: float


def ask(hook, **body):
    """API에 물어요. 오류 글에 키가 나오지 않게 주소와 보낸 것은 적지 않아요."""
    data, head = json.dumps(body).encode(), {"Content-Type": "application/json"}
    with urlopen(Request(f"{API}/live-hooks/{hook}", data, head), timeout=3) as reply:
        return json.loads(reply.read() or "null")


def began(path):
    """파일 이름(%s-%f)에 적힌 시작 시각."""
    seconds, micros = path.stem.split("-")
    return int(seconds) + int(micros) / 1e6


def whole(piece):
    """바로 이어지는 조각이 있으면 온전해요. 연결이 끊기거나 서버가 꺼지면 조각이 중간에 잘려요."""
    end = began(piece.path) + piece.duration
    # 0.5초보다 짧게 잘린 조각은 자기 자신을 다음 조각으로 착각할 수 있어서 빼고 찾아요.
    others = (p for p in piece.path.parent.glob("*.ts") if p != piece.path)
    return any(abs(began(p) - end) < 0.5 for p in others)


def playlist(rows, sequence, ended):
    """rows: (이름, Part). 두 서버 모두 올리지 못한 번호는 Part가 None이에요."""
    known = [p for _, p in rows if p]
    target = max(round(p.duration) for p in known)
    cuts = known[0].cuts
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", f"#EXT-X-TARGETDURATION:{max(target, 1)}"]
    lines += [f"#EXT-X-MEDIA-SEQUENCE:{sequence}", f"#EXT-X-DISCONTINUITY-SEQUENCE:{cuts}"]
    for name, part in rows:
        if part is None:  # 번호는 그대로 두고 플레이어가 건너뛰게 해요.
            lines += ["#EXT-X-GAP", f"#EXTINF:{target:.3f},", name]
            continue
        lines += ["#EXT-X-DISCONTINUITY"] * (part.cuts > cuts)
        lines += [f"#EXTINF:{part.duration:.3f},", name]
        cuts = part.cuts
    return "\n".join(lines + ["#EXT-X-ENDLIST"] * ended) + "\n"


class Stream:
    def __init__(self, s3, name):
        self.s3, self.name = s3, name  # name은 송출 키라서 기록에 적지 않아요.
        self.inbox = SimpleQueue()  # Piece, 또는 다시 연결됐다는 뜻의 None
        self.reset()

    def reset(self):
        self.last = None
        self.pending = deque()
        self.use(None if API else self.name)

    def use(self, live_id):
        self.id = live_id
        self.shown, self.beaten = False, 0
        self.parts = {}  # S3에 있는 것을 확인한 조각
        self.due = deque()  # (재생목록에 넣을 시각, 번호)
        self.ad_due = deque()  # 해설용 재생목록에 넣을 것
        self.ad_job = None  # 지금 해설용 재생목록을 쓰는 작업
        self.names = {}  # 해설용 재생목록에 이미 나간 이름. 한번 나간 이름은 바꾸지 않아요.
        self.next = None  # 다음 번호. None이면 S3에 있는 번호와 아직 맞추지 않았어요.
        self.cuts = self.shift = 0

    def enter(self):
        """이 키가 지금 어느 방송인지 물어요. 다시 연결했으면 하던 방송이 그대로 와요."""
        self.next = None
        if not API:
            return
        try:
            live_id = ask("start", key=self.name)["live_id"]
        except HTTPError as e:
            if e.code != 403:
                raise
            log.warning("쓸 수 없는 송출 키예요")  # 방송 중에 키를 새로 만들었어요.
            self.reset()
            return
        except OSError:
            if self.id is None:
                raise
            return  # API가 잠깐 안 돼도 하던 방송은 이어 가요.
        if live_id != self.id:
            self.use(live_id)

    def beat(self, now):
        if API and self.id and now - self.beaten >= BEAT:
            self.beaten = now
            HOOKS.submit(self.tell, key=self.name, live_id=self.id, shown=self.shown)

    def tell(self, **body):
        try:
            ask("beat", **body)
        except (OSError, ValueError) as e:  # 다음에 다시 알려요.
            log.error("API에 알리지 못했어요 %s: %s", body["live_id"], type(e).__name__)

    def key(self, n):
        return f"{PREFIX}/{self.id}/{n:06}.ts"

    def head(self, key, body=False):
        """파일의 정보. body면 내용까지 받아요. 없으면 None이에요."""
        try:
            return (self.s3.get_object if body else self.s3.head_object)(Bucket=BUCKET, Key=key)
        except ClientError as e:
            # 목록 권한이 이 폴더에만 있어서, 없는 파일을 물으면 S3가 404 대신 403을 줘요.
            if e.response["Error"]["Code"] in ("404", "403", "NoSuchKey", "AccessDenied"):
                return None
            raise

    def put(self, key, body, kind, cache, meta, **condition):
        """조건에 맞을 때만 저장해요. 다른 서버가 먼저 썼으면 False예요."""
        try:
            self.s3.put_object(
                Bucket=BUCKET,
                Key=key,
                Body=body,
                ContentType=kind,
                CacheControl=cache,
                Metadata=meta,
                **condition,
            )
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] in ("PreconditionFailed", "ConditionalRequestConflict"):
                return False
            raise

    def part(self, n):
        if n not in self.parts:
            found = self.head(self.key(n))
            if not found:
                return None
            m = found["Metadata"]
            self.parts[n] = Part(
                m["picture"], int(m["pts"]), float(m["duration"]), int(m["cuts"]), float(m["end"])
            )
        return self.parts[n]

    def stored(self):
        """S3에 있는 번호를 작은 것부터 돌려줘요. 해설이 든 조각(-ad.ts)은 세지 않아요."""
        pages = self.s3.get_paginator("list_objects_v2").paginate(
            Bucket=BUCKET, Prefix=f"{PREFIX}/{self.id}/"
        )
        keys = [o["Key"] for p in pages for o in p.get("Contents", [])]
        return sorted(int(m[1]) for k in keys if (m := re.search(r"/(\d+)\.ts$", k)))

    def join(self, piece):
        """S3에서 같은 조각을 찾아 번호를 맞춰요. 방송 중인 서버가 없으면 새 번호를 시작해요."""
        numbers = self.stored()
        near = {n: self.part(n) for n in numbers[-12:]}
        # 멈춘 화면은 지문이 같을 수 있어서, 완성된 시각이 가장 가까운 것을 골라요.
        same = [
            n for n, p in near.items() if p.picture == piece.picture and abs(p.end - piece.end) < 10
        ]
        if same:
            self.next = min(same, key=lambda n: abs(near[n].end - piece.end))
            return True
        newest = near[numbers[-1]] if numbers else None
        waited = time.time() > piece.end + JOIN
        nobody = newest is None or newest.end < piece.end - 10
        if (WAIT == 0 and nobody) or (waited and (nobody or newest.end < piece.end - 1)):
            self.next = numbers[-1] + 1 if numbers else 0
            self.cuts, self.shift = newest.cuts + 1 if newest else 0, 0
            log.info("새 방송 %s: %d번부터", self.id, self.next)
            return True
        if waited:  # 다른 서버가 이 조각 다음부터 받았어요. 다음 조각으로 다시 맞춰요.
            self.drop(self.pending.popleft())
        return False

    def drop(self, piece):
        piece.path.unlink(missing_ok=True)

    def place(self, piece):
        """맨 앞 조각을 제 번호에 넣어요. 이미 있으면 그대로 두고, 끝냈으면 True예요."""
        if self.next is None and not self.join(piece):
            return False
        n = self.next
        # 라이브 서버는 바로 올리고, 메인 서버는 비어 있는지 먼저 봐요.
        if n not in self.parts and (WAIT == 0 or self.part(n) is None):
            part = Part(
                piece.picture,
                (piece.pts + self.shift) % 2**33,
                piece.duration,
                self.cuts,
                piece.end,
            )
            meta = {k: str(v) for k, v in part._asdict().items()}
            body = move_time(piece.path.read_bytes(), self.shift)
            cache = "public, max-age=31536000, immutable"
            if self.put(self.key(n), body, "video/mp2t", cache, meta, IfNoneMatch="*"):
                self.parts[n] = part
                if WAIT:
                    log.info("빈 번호를 채움 %s: %d번", self.id, n)
        part = self.part(n)
        if part is None:  # 다른 서버가 지금 쓰는 중이에요.
            return False
        if part.picture != piece.picture:
            log.warning("번호가 어긋나 다시 맞춰요 %s: %d번", self.id, n)
            self.next = None
            return False
        # 서버마다 시작 시각이 달라요. 먼저 올라온 조각의 시각에 맞추면 이음매가 튀지 않아요.
        self.shift, self.cuts = (part.pts - piece.pts) % 2**33, part.cuts
        self.due.append((part.end + DELAY + (WAIT > 0), n))
        self.ad_due.append((part.end + AD_DELAY + (WAIT > 0), n))
        self.next += 1
        self.pending.popleft()
        self.drop(piece)
        return True

    def ad_name(self, n, part, last):
        """해설용 재생목록에 넣을 이름. last는 이미 나간 마지막 번호예요."""
        if n in self.names:
            return self.names[n]
        found = part and self.head(f"{PREFIX}/{self.id}/{n:06}-ad.ts")
        # 이미 나갔지만 이 서버가 못 본 번호는, 제때 올라온 것만 해설이 든 조각으로 나갔다고 봐요.
        if found and (n > last or found["LastModified"].timestamp() <= part.end + AD_DELAY):
            return f"{n:06}-ad.ts"
        return f"{n:06}.ts"

    def publish(self, n, ended=False, ad=False):
        folder = f"{PREFIX}/{self.id}"
        if ad and not self.names and not self.head(f"{folder}/ad.json"):
            return  # 해설이 없는 방송이에요.
        key, last = f"{folder}/{'ad' if ad else 'index'}.m3u8", -1
        now = self.head(key, body=ad)
        if ad and now:
            text = now["Body"].read().decode()
            self.names |= {int(m[1]): m[0] for m in re.finditer(r"^(\d+)(-ad)?\.ts$", text, re.M)}
        if not ad and (now or n >= 2) and not self.shown and not ended:
            self.shown, self.beaten = True, 0  # 이제 볼 수 있다고 바로 알려요.
        if now:
            last, done = int(now["Metadata"].get("last", -1)), "ended" in now["Metadata"]
            if last > n or last == n and (done or not ended):
                return  # 다른 서버가 이미 썼어요.
        elif n < 2 and not ended:
            return  # 조각이 1~2개뿐일 때 틀면 바로 멈춰요. 3개가 모이면 공개해요.
        numbers = range(0 if ended else max(0, n - WINDOW + 1), n + 1)
        pool = AD_POOL if ad else POOL
        parts = list(pool.map(self.part, numbers))  # 이 서버가 못 본 조각만 S3에 물어봐요.
        if ad:
            names = pool.map(self.ad_name, numbers, parts, repeat(last))
        else:
            names = (f"{k:06}.ts" for k in numbers)
        rows = list(zip(names, parts))
        self.put(
            key,
            playlist(rows, numbers[0], ended).encode(),
            "application/vnd.apple.mpegurl",
            "public, max-age=1",
            {"last": str(n)} | ({"ended": "1"} if ended else {}),
            **({"IfMatch": now["ETag"]} if now else {"IfNoneMatch": "*"}),
        )

    def publish_ad(self, n):
        try:
            self.publish(n, ad=True)
        except ERRORS as e:  # 다음 조각이 나올 때 다시 써요.
            log.error("해설용 재생목록을 못 썼어요 %s: %s", self.id, type(e).__name__)

    def finish(self, quiet):
        numbers = self.stored()
        # 이 서버만 방송을 못 받는 중이면 끝내지 않아요. 받고 있는 서버가 끝내요.
        if numbers and self.part(numbers[-1]).end < time.time() - quiet + 5:
            self.publish(numbers[-1], ended=True)
            try:
                if API:
                    ask("end", key=self.name, live_id=self.id)
            except HTTPError as e:  # 방송 중에 키가 없어졌으면 API가 스스로 끝내요.
                if e.code != 403:
                    raise
            if self.ad_job:  # 쓰던 것이 남아 있으면 끝 표시와 겹쳐요.
                wait([self.ad_job])
            self.publish(numbers[-1], ended=True, ad=True)
            log.info("방송 끝 %s: 조각 %d개", self.id, len(numbers))
        self.reset()

    def tick(self):
        now = time.time()
        while self.pending:
            piece = self.pending[0]
            if piece is None or self.id is None:
                self.enter()
                if piece is None and self.pending:
                    self.pending.popleft()
                continue
            if now < piece.end + WAIT or now < piece.end + CUT_WAIT and not whole(piece):
                break
            try:
                if not self.place(piece):
                    break
            except ERRORS as e:
                log.error("조각을 못 올렸어요 %s: %s", self.id, type(e).__name__)
                if now < piece.end + RETRY:
                    break
                self.drop(self.pending.popleft())
                self.next = None if self.next is None else self.next + 1
        ready = None
        while self.due and self.due[0][0] <= now:
            ready = self.due.popleft()[1]
        if ready is not None:
            self.publish(ready)
        ready = None
        while self.ad_due and self.ad_due[0][0] <= now and (not self.ad_job or self.ad_job.done()):
            ready = self.ad_due.popleft()[1]
        if ready is not None:  # 쓰는 동안 새 방송으로 바뀌어도 섞이지 않게 복사해서 넘겨요.
            self.ad_job = AD_JOBS.submit(copy(self).publish_ad, ready)
        self.beat(now)
        left, quiet = self.pending or self.due or self.ad_due, max(IDLE, DELAY, AD_DELAY)
        if self.last and not left and now - self.last > quiet:
            self.finish(quiet)

    def run(self):
        while True:
            try:
                piece = self.inbox.get(timeout=0.2 if self.last else None)
                self.pending.append(piece)
                self.last = time.time()
                continue
            except Empty:
                pass
            try:
                self.tick()
            except ERRORS as e:  # 다음 조각이 나올 때 다시 써요.
                log.error("다시 해 볼게요 %s: %s", self.id, type(e).__name__)
                time.sleep(1)


def read(line):
    """이벤트 한 줄을 (송출 이름, 조각)으로 바꿔요. 다시 연결된 것이면 조각이 None이에요."""
    kind, _, rest = line.partition(" ")
    path, *rest = rest.split(" ")
    # 송출 경로는 live/<송출 이름>이에요. 이상한 이름은 S3 주소가 되지 않게 버려요.
    m = re.fullmatch(r"live/([A-Za-z0-9_-]{1,64})", path)
    if not m or kind not in ("start", "seg"):
        return None
    if kind == "start":
        return m[1], None
    file = Path(rest[0])
    pts, picture = first_picture(file.read_bytes())
    return m[1], Piece(file, picture, pts, float(rest[1]), time.time())


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    # S3가 잠깐 답하지 않아도 오래 붙잡혀 있지 않게 해요.
    config = Config(connect_timeout=2, read_timeout=5, max_pool_connections=64)
    s3, streams, line = boto3.client("s3", config=config), {}, ""
    EVENTS.touch()
    with EVENTS.open(encoding="utf-8") as events:
        events.seek(0, 2)  # 꺼져 있던 동안의 조각은 건너뛰어요.
        log.info("준비됨. 버퍼 %.0f초(해설 %.0f초), 기다리는 시간 %.0f초", DELAY, AD_DELAY, WAIT)
        while True:
            line += events.readline()
            if not line.endswith("\n"):
                time.sleep(0.1)
                continue
            try:
                if found := read(line.strip()):
                    name, piece = found
                    if name not in streams:
                        streams[name] = Stream(s3, name)
                        threading.Thread(target=streams[name].run, daemon=True).start()
                    streams[name].inbox.put(piece)
            except (OSError, ValueError, IndexError) as e:
                log.error("이벤트를 처리하지 못했어요: %s", type(e).__name__)
            line = ""


if __name__ == "__main__":
    main()
