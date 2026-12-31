"""다시보기의 조각을 이어 영상 파일 하나로 만들어요. 자막 프로그램이 써요.

조각의 시각은 0초부터 시작하지 않고, 올리지 못한 조각도 있어요.
그냥 이어 붙이면 그만큼 자막이 어긋나요. 그래서 조각마다 재생목록에 적힌 때에 놓고,
빈 곳은 조용한 소리로 채워요.
"""

import io
import re
import time
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from urllib.request import Request, urlopen

import av
import numpy as np

MS = Fraction(1, 1000)
RATE = 16_000  # 자막 프로그램이 듣는 소리의 속도


def download(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "audivia-captions"})
    with urlopen(request, timeout=30) as reply:
        return reply.read()


def pieces(playlist: str) -> list[tuple[str | None, float]]:
    """(조각 이름, 길이 초). 올리지 못한 조각(GAP)은 이름이 None이에요."""
    found = re.findall(r"(#EXT-X-GAP\n)?#EXTINF:([\d.]+),[^\n]*\n(\S+)", playlist)
    return [(None if gap else name, float(long)) for gap, long, name in found]


def start_of(piece: bytes) -> float:
    """조각이 시작하는 때(초). 화면이 있으면 첫 화면, 없으면 첫 소리예요."""
    with av.open(io.BytesIO(piece), format="mpegts") as box:
        stream = (*box.streams.video, *box.streams.audio)[0]
        return min(
            float(p.pts * p.time_base) for p in box.demux(stream) if p.pts is not None
        )


def sound_of(before: bytes, piece: bytes, start: float, count: int) -> np.ndarray:
    """조각의 소리를 count칸에 맞춰요. 압축을 풀려면 앞 조각이 조금 필요해요."""
    out = np.zeros(count, np.int16)
    for data in (before + piece, piece) if before else (piece,):
        with av.open(io.BytesIO(data), format="mpegts") as box:
            if not box.streams.audio:
                return out
            to, at = av.AudioResampler("s16", "mono", RATE), None
            try:
                for frame in box.decode(audio=0):
                    if at is None:
                        at = round((float(frame.pts * frame.time_base) - start) * RATE)
                        if abs(at) > 30 * RATE:  # 앞 조각과 시각이 이어지지 않아요
                            raise ValueError
                    for part in to.resample(frame):
                        x = part.to_ndarray()[0]
                        a, b = max(0, -at), min(len(x), count - at)
                        if a < b:
                            out[at + a : at + b] = x[a:b]
                        at += len(x)
                return out
            except (av.FFmpegError, ValueError):
                out[:] = 0
    return out


def join(
    url: str,
    to: Path,
    beat: Callable[[], None] = lambda: None,
    get: Callable[[str], bytes] = download,
) -> None:
    """재생목록(url)의 조각을 이어 to에 저장해요. 화면은 다시 압축하지 않아요.

    긴 방송은 조각이 1,800개라 몇 분 걸려요. 그동안 20초마다 beat를 불러요."""
    told = time.monotonic()
    done, samples, before, video = 0.0, 0, b"", None
    last = -1  # 앞 화면의 순서 시각(ms). 저장할 때 늘 커져야 해요
    with av.open(str(to), "w", format="matroska") as file:
        sound = file.add_stream("flac", RATE, layout="mono")
        listed, folder = pieces(get(url).decode()), url.rsplit("/", 1)[0]
        # 파일의 모양은 처음에 정해야 해요. 첫 조각이 빠졌으면 다음 조각을 봐요.
        first = next((name for name, _ in listed if name), None)
        if first is None:
            raise ValueError("다시보기에 조각이 없어요")
        with av.open(io.BytesIO(get(f"{folder}/{first}")), format="mpegts") as box:
            if box.streams.video:
                video = file.add_stream_from_template(box.streams.video[0])
        for name, long in listed:
            if time.monotonic() - told > 20:
                beat()
                told = time.monotonic()
            piece = get(f"{folder}/{name}") if name else b""
            start = start_of(piece) if piece else 0.0
            if piece:
                with av.open(io.BytesIO(piece), format="mpegts") as box:
                    if box.streams.video and video:
                        for packet in box.demux(box.streams.video[0]):
                            if packet.dts is None or packet.pts is None:
                                continue
                            ms = [
                                round(
                                    (float(t * packet.time_base) - start + done) * 1000
                                )
                                for t in (packet.pts, packet.dts)
                            ]
                            last = max(last + 1, ms[1])
                            packet.pts, packet.dts = max(ms[0], last), last
                            packet.time_base, packet.stream = MS, video
                            file.mux(packet)
            done += long
            count = round(done * RATE) - samples
            x = (
                sound_of(before, piece, start, count)
                if piece
                else np.zeros(count, np.int16)
            )
            for a in range(0, count, RATE):
                frame = av.AudioFrame.from_ndarray(x[None, a : a + RATE], "s16", "mono")
                frame.sample_rate, frame.pts = RATE, samples + a
                file.mux(sound.encode(frame))
            samples, before = samples + count, piece
        file.mux(sound.encode(None))
