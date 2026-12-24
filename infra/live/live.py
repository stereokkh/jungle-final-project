"""방송 조각을 S3에 올리고, 정한 시간만큼 늦게 재생목록에 넣어요.

MediaMTX가 /rec/events에 한 줄씩 적어요.
  start <방송 경로>              방송이 시작되거나 다시 연결됨
  seg <방송 경로> <파일> <길이>   2초 조각 하나가 완성됨
"""

import logging
import os
import re
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError

BUCKET = os.environ["BUCKET"]
PREFIX = "hls/live"  # CloudFront가 hls/*만 읽을 수 있어요. 7일 뒤 지우는 규칙도 이 폴더에만 걸어요.
DELAY = float(os.environ.get("DELAY", "20"))  # 해설을 만들 시간. 10~25초에서 고르기로 했어요.
WINDOW = 15  # 재생목록에 보여 줄 조각 수
IDLE = 30  # 이만큼 조각이 없으면 방송이 끝난 것으로 봐요.
EVENTS = Path(os.environ.get("EVENTS", "/rec/events"))
S3_ERRORS = (BotoCoreError, ClientError, OSError)
log = logging.getLogger("live")


def playlist(segments, sequence, breaks, ended):
    """segments: (이름, 길이, 앞 조각과 끊겼는지). breaks: 창 밖으로 나간 끊김의 수."""
    target = max((round(d) for _, d, _ in segments), default=2)
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", f"#EXT-X-TARGETDURATION:{max(target, 1)}"]
    lines += [f"#EXT-X-MEDIA-SEQUENCE:{sequence}", f"#EXT-X-DISCONTINUITY-SEQUENCE:{breaks}"]
    for name, duration, cut in segments:
        lines += ["#EXT-X-DISCONTINUITY"] * cut + [f"#EXTINF:{duration:.3f},", name]
    return "\n".join(lines + ["#EXT-X-ENDLIST"] * ended) + "\n"


class Stream:
    def __init__(self, live_id, first):
        self.id, self.next, self.first = live_id, first, first
        self.waiting = deque()  # (업로드 결과, 이름, 길이, 끊김, 완성된 시각)
        self.shown = []
        self.cut = first > 0  # 서버를 다시 켰으면 앞 조각과 이어지지 않아요.
        self.last = time.time()


class Live:
    def __init__(self, s3, pool):
        self.s3, self.pool, self.streams = s3, pool, {}

    def put(self, key, body, kind, cache):
        self.s3.put_object(Bucket=BUCKET, Key=key, Body=body, ContentType=kind, CacheControl=cache)

    def open(self, live_id):
        if live_id not in self.streams:
            # 서버가 다시 켜져도 이미 있는 조각을 덮어쓰지 않게 마지막 번호 다음부터 써요.
            pages = self.s3.get_paginator("list_objects_v2").paginate(
                Bucket=BUCKET, Prefix=f"{PREFIX}/{live_id}/"
            )
            used = [
                int(m[1])
                for p in pages
                for o in p.get("Contents", [])
                if (m := re.search(r"/(\d+)\.ts$", o["Key"]))
            ]
            self.streams[live_id] = Stream(live_id, max(used, default=-1) + 1)
        return self.streams[live_id]

    def upload(self, key, path):
        try:
            self.put(key, path.read_bytes(), "video/mp2t", "public, max-age=31536000, immutable")
            return True
        except S3_ERRORS as e:  # 조각 하나를 놓쳐도 방송은 계속해요.
            log.error("조각을 못 올렸어요 %s: %s", key, type(e).__name__)
            return False
        finally:
            path.unlink(missing_ok=True)

    def event(self, line):
        kind, _, rest = line.partition(" ")
        path, *rest = rest.split(" ")
        # 송출 경로는 live/<id>예요. 이상한 이름은 S3 주소가 되지 않게 버려요.
        m = re.fullmatch(r"live/([A-Za-z0-9_-]{1,64})", path)
        if not m or kind not in ("start", "seg"):
            return
        stream = self.open(m[1])
        if kind == "start":
            stream.cut = stream.next > 0
            return
        name = f"{stream.next:06}.ts"
        job = self.pool.submit(self.upload, f"{PREFIX}/{stream.id}/{name}", Path(rest[0]))
        stream.waiting.append((job, name, float(rest[1]), stream.cut, time.time()))
        stream.next += 1
        stream.cut, stream.last = False, time.time()

    def tick(self):
        now = time.time()
        for stream in list(self.streams.values()):
            changed = False
            while (
                stream.waiting
                and stream.waiting[0][4] + DELAY <= now
                and stream.waiting[0][0].done()
            ):
                job, name, duration, cut, _ = stream.waiting.popleft()
                if job.result():
                    stream.shown.append((name, duration, cut))
                    changed = True
                else:  # 빠진 자리를 플레이어가 알게 해요.
                    if stream.waiting:
                        j, n, d, _, t = stream.waiting[0]
                        stream.waiting[0] = (j, n, d, True, t)
                    else:
                        stream.cut = True
            ended = not stream.waiting and now - stream.last > max(IDLE, DELAY)
            if not (changed or ended):
                continue
            # 끝나면 처음부터 볼 수 있게 전체 목록을 써요.
            skip = 0 if ended else max(0, len(stream.shown) - WINDOW)
            body = playlist(
                stream.shown[skip:],
                stream.first + skip,
                sum(c for *_, c in stream.shown[:skip]),
                ended,
            )
            try:
                if stream.shown:
                    self.put(
                        f"{PREFIX}/{stream.id}/index.m3u8",
                        body.encode(),
                        "application/vnd.apple.mpegurl",
                        "public, max-age=1",
                    )
            except S3_ERRORS as e:  # 다음 조각이 나올 때 다시 써요.
                log.error("재생목록을 못 썼어요 %s: %s", stream.id, type(e).__name__)
                continue
            if ended:
                log.info("방송 끝 %s: 조각 %d개", stream.id, len(stream.shown))
                del self.streams[stream.id]


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    EVENTS.touch()
    with ThreadPoolExecutor(8) as pool, EVENTS.open(encoding="utf-8") as events:
        events.seek(0, 2)  # 꺼져 있던 동안의 조각은 건너뛰어요.
        live, part = Live(boto3.client("s3"), pool), ""
        log.info("준비됨. 버퍼 %.0f초", DELAY)
        while True:
            part += events.readline()
            if part.endswith("\n"):
                try:
                    live.event(part.strip())
                except (*S3_ERRORS, ValueError, IndexError) as e:
                    log.error("이벤트를 처리하지 못했어요: %s", type(e).__name__)
                part = ""
                continue
            live.tick()
            time.sleep(0.2)


if __name__ == "__main__":
    main()
