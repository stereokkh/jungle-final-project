"""방송 조각을 S3에 올리고, 정한 시간만큼 늦게 재생목록에 넣어요.

라이브 서버와 메인 서버가 같은 방송을 받아 이 코드를 똑같이 돌려요.
번호마다 먼저 올라온 조각 하나만 쓰고, 메인 서버는 WAIT초 기다렸다가 빈 번호만 채워요.
누가 죽었는지 판단하지 않아도 방송이 이어져요.

MediaMTX가 /rec/events에 한 줄씩 적어요.
  start <방송 경로>              방송이 시작되거나 다시 연결됨
  seg <방송 경로> <파일> <길이>   2초 조각 하나가 완성됨
"""

import logging
import os
import re
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty, SimpleQueue
from typing import NamedTuple

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from mpegts import first_picture, move_time

BUCKET = os.environ["BUCKET"]
PREFIX = "hls/live"  # CloudFront가 hls/*만 읽을 수 있어요. 7일 뒤 지우는 규칙도 이 폴더에만 걸어요.
DELAY = float(os.environ.get("DELAY", "20"))  # 해설을 만들 시간. 10~25초에서 고르기로 했어요.
WAIT = float(os.environ.get("WAIT", "0"))  # 라이브 서버는 0, 메인 서버는 3
# 같은 조각을 이만큼 찾아도 없으면 새 방송으로 봐요. 메인 서버가 기다리는 3초보다 길어야 해요.
JOIN = 6
CUT_WAIT = 5  # 잘렸을 수 있는 조각은 다른 서버가 온전한 것을 올릴 때까지 기다려요.
WINDOW = 15  # 재생목록에 보여 줄 조각 수
IDLE = 30  # 이만큼 조각이 없으면 방송이 끝난 것으로 봐요.
EVENTS = Path(os.environ.get("EVENTS", "/rec/events"))
ERRORS = (BotoCoreError, ClientError, OSError, ValueError, KeyError)
POOL = ThreadPoolExecutor(8)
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
    def __init__(self, s3, live_id):
        self.s3, self.id = s3, live_id
        self.inbox = SimpleQueue()  # Piece, 또는 다시 연결됐다는 뜻의 None
        self.reset()

    def reset(self):
        self.parts = {}  # S3에 있는 것을 확인한 조각
        self.pending = deque()
        self.due = deque()  # (재생목록에 넣을 시각, 번호)
        self.next = None  # 다음 번호. None이면 S3에 있는 번호와 아직 맞추지 않았어요.
        self.cuts = self.shift = 0
        self.last = None

    def key(self, n):
        return f"{PREFIX}/{self.id}/{n:06}.ts"

    def head(self, key):
        try:
            return self.s3.head_object(Bucket=BUCKET, Key=key)
        except ClientError as e:
            # 목록 권한이 이 폴더에만 있어서, 없는 파일을 물으면 S3가 404 대신 403을 줘요.
            if e.response["Error"]["Code"] in ("404", "403", "NoSuchKey"):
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
        """S3에 있는 번호를 작은 것부터 돌려줘요."""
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
        self.next += 1
        self.pending.popleft()
        self.drop(piece)
        return True

    def publish(self, n, ended=False):
        key = f"{PREFIX}/{self.id}/index.m3u8"
        now = self.head(key)
        if now:
            last, done = int(now["Metadata"].get("last", -1)), "ended" in now["Metadata"]
            if last > n or last == n and (done or not ended):
                return  # 다른 서버가 이미 썼어요.
        elif n < 2 and not ended:
            return  # 조각이 1~2개뿐일 때 틀면 바로 멈춰요. 3개가 모이면 공개해요.
        numbers = range(0 if ended else max(0, n - WINDOW + 1), n + 1)
        parts = list(POOL.map(self.part, numbers))  # 이 서버가 못 본 조각만 S3에 물어봐요.
        rows = [(f"{k:06}.ts", p) for k, p in zip(numbers, parts)]
        self.put(
            key,
            playlist(rows, numbers[0], ended).encode(),
            "application/vnd.apple.mpegurl",
            "public, max-age=1",
            {"last": str(n)} | ({"ended": "1"} if ended else {}),
            **({"IfMatch": now["ETag"]} if now else {"IfNoneMatch": "*"}),
        )

    def finish(self):
        numbers = self.stored()
        # 이 서버만 방송을 못 받는 중이면 끝내지 않아요. 받고 있는 서버가 끝내요.
        if numbers and self.part(numbers[-1]).end < time.time() - IDLE + 5:
            self.publish(numbers[-1], ended=True)
            log.info("방송 끝 %s: 조각 %d개", self.id, len(numbers))
        self.reset()

    def tick(self):
        now = time.time()
        while self.pending:
            piece = self.pending[0]
            if piece is None:
                self.next = None
                self.pending.popleft()
                continue
            if now < piece.end + WAIT or now < piece.end + CUT_WAIT and not whole(piece):
                break
            try:
                if not self.place(piece):
                    break
            except ERRORS as e:
                log.error("조각을 못 올렸어요 %s: %s", self.id, type(e).__name__)
                if now < piece.end + DELAY - 2:
                    break  # 재생목록에 나갈 때까지는 다시 해 봐요.
                self.drop(self.pending.popleft())
                self.next = None if self.next is None else self.next + 1
        ready = None
        while self.due and self.due[0][0] <= now:
            ready = self.due.popleft()[1]
        if ready is not None:
            self.publish(ready)
        if self.last and not self.pending and not self.due and now - self.last > max(IDLE, DELAY):
            self.finish()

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


def read(line):
    """이벤트 한 줄을 (방송 id, 조각)으로 바꿔요. 다시 연결된 것이면 조각이 None이에요."""
    kind, _, rest = line.partition(" ")
    path, *rest = rest.split(" ")
    # 송출 경로는 live/<id>예요. 이상한 이름은 S3 주소가 되지 않게 버려요.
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
        log.info("준비됨. 버퍼 %.0f초, 기다리는 시간 %.0f초", DELAY, WAIT)
        while True:
            line += events.readline()
            if not line.endswith("\n"):
                time.sleep(0.1)
                continue
            try:
                if found := read(line.strip()):
                    live_id, piece = found
                    if live_id not in streams:
                        streams[live_id] = Stream(s3, live_id)
                        threading.Thread(target=streams[live_id].run, daemon=True).start()
                    streams[live_id].inbox.put(piece)
            except (OSError, ValueError, IndexError) as e:
                log.error("이벤트를 처리하지 못했어요: %s", type(e).__name__)
            line = ""


if __name__ == "__main__":
    main()
