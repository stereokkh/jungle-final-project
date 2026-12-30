"""방송 조각(.ts)의 소리에 해설을 섞는다. 화면은 그대로 두고 소리 패킷만 새로 만들어 끼운다.

소리가 이어지게 하려고 앞뒤 조각의 소리까지 넣어 압축하고, 이 조각 몫만 꺼내 쓴다.
한 줄기(스레드)에서만 부른다.
"""

import struct
from dataclasses import dataclass, field
from fractions import Fraction

import av
import numpy as np

DUCK, BEFORE, AFTER = 0.35, 0.25, 0.4  # 해설하는 동안 방송 크기, 줄이는 시간, 되돌리는 시간
KEEP = 60.0  # 이보다 오래된 조각은 버린다
CEILING = 0.89  # 해설과 겹친 소리가 이보다 크면 부드럽게 누른다
SIZE, CLOCK, WRAP, FRAME = 188, 90000, 2**33, 1024
CONTEXT, AHEAD = 8, 2  # 압축기에 함께 넣는 앞뒤 프레임 수
GAP = 0.1  # 소리 시각이 이만큼 넘게 비어야 빈 것으로 본다. RTMP 시각은 몇 ms씩 흔들린다
JUMP = 60.0  # 시각이 이보다 크게 건너뛰면 다시 연결된 것으로 보고 바로 이어 붙인다
RATES = (96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350)


def away(pts, base):
    """33비트에서 한 바퀴 돌아도 맞는 pts - base(초)."""
    return ((pts - base + WRAP // 2) % WRAP - WRAP // 2) / CLOCK


def pes_time(data, i):
    a, b, c, d, e = data[i:i + 5]
    return (a >> 1 & 7) << 30 | b << 22 | c >> 1 << 15 | d << 7 | e >> 1


def read(ts):
    """(화면 시각들, 소리 PID, 소리 PES들). PES는 [첫 패킷 자리, 내용]."""
    pictures, video, audio, sounds = [], None, None, []
    for at in range(0, len(ts) - SIZE + 1, SIZE):
        if ts[at] != 0x47:
            raise ValueError("MPEG-TS가 아니다")
        pid, flags = (ts[at + 1] & 31) << 8 | ts[at + 2], ts[at + 3]
        body = at + 4 + (1 + ts[at + 4] if flags & 0x20 else 0)
        if not flags & 0x10 or body >= at + SIZE:
            continue
        if ts[at + 1] & 0x40 and ts[body:body + 3] == b"\0\0\1":
            kind = ts[body + 3]
            if kind & 0xF0 == 0xE0 and video in (None, pid) and ts[body + 7] & 0x80:
                video = pid
                pictures.append(pes_time(ts, body + 9))
            elif kind & 0xE0 == 0xC0 and audio in (None, pid):
                audio = pid
                sounds.append([at, bytearray()])
        if pid == audio:
            sounds[-1][1] += ts[body:at + SIZE]
    return pictures, audio, sounds


def frames(pes):
    """PES 하나를 (머리말, 시각, AAC 프레임들)로 나눈다. 연결이 끊겨 잘린 마지막 프레임은 버린다."""
    if not pes[7] & 0x80:
        raise ValueError("소리에 시각이 없다")
    at, out = 9 + pes[8], []
    head, pts = bytes(pes[:at]), pes_time(pes, 9)
    while at + 7 <= len(pes):
        if pes[at] != 0xFF or pes[at + 1] & 0xF6 != 0xF0 or pes[at + 6] & 3:
            raise ValueError("소리가 AAC(ADTS)가 아니다")
        size = (pes[at + 3] & 3) << 11 | pes[at + 4] << 3 | pes[at + 5] >> 5
        if size < 7 or at + size > len(pes):
            break
        out.append(bytes(pes[at:at + size]))
        at += size
    return head, pts, out


def shape(frame):
    """(초당 표본 수, 채널 수)"""
    rate, channels = frame[2] >> 2 & 15, (frame[2] & 1) << 2 | frame[3] >> 6
    if rate >= len(RATES) or channels not in (1, 2):
        raise ValueError("모노나 스테레오 AAC만 섞을 수 있다")
    return RATES[rate], channels


def adts(like, raw):
    """원본 프레임의 머리말에서 길이만 바꿔 붙인다."""
    size = len(raw) + 7
    return bytes([0xFF, like[1] | 1, like[2], like[3] & 0xFC | size >> 11, size >> 3 & 255, (size & 7) << 5 | 31, 0xFC]) + raw


def packets(pid, count, pes):
    """PES 하나를 TS 패킷으로 자른다. (바이트, 다음 순번)"""
    out, at = bytearray(), 0
    while at < len(pes):
        left = len(pes) - at
        out += bytes([0x47, (0 if at else 0x40) | pid >> 8, pid & 255, (0x10 if left >= 184 else 0x30) | count])
        if left < 184:  # 남는 자리는 채움 바이트로 메운다
            fill = 183 - left
            out += bytes([fill]) + (b"\0" + b"\xff" * (fill - 1) if fill else b"")
        out += pes[at:at + 184]
        at += 184
        count = count + 1 & 15
    return bytes(out), count


def coder(name, mode, rate, channels):
    c = av.CodecContext.create(name, mode)
    if mode == "w":
        c.sample_rate, c.layout, c.format = rate, "stereo" if channels == 2 else "mono", "fltp"
        c.bit_rate, c.time_base = 96000 * channels, Fraction(1, rate)
    return c


def encode(pcm, rate, channels):
    """{프레임 번호: AAC}. 압축기가 앞에 붙이는 빈 프레임은 -1번이라 저절로 빠진다."""
    enc, out = coder("aac", "w", rate, channels), {}
    for i in range(len(pcm) // FRAME + 1):
        one = None
        if i < len(pcm) // FRAME:
            one = av.AudioFrame.from_ndarray(np.ascontiguousarray(pcm[i * FRAME:(i + 1) * FRAME].T), "fltp", enc.layout.name)
            one.sample_rate, one.pts, one.time_base = rate, i * FRAME, enc.time_base
        out.update((p.pts // FRAME, bytes(p)) for p in enc.encode(one))
    return out


def decode(dec, frame, channels):
    """깨진 프레임은 조용한 소리로 둔다."""
    try:
        got = [f.to_ndarray() for f in dec.decode(av.Packet(frame))]
    except av.error.FFmpegError:  # 깨진 모양에 따라 오류 종류가 다르다
        got = []
    if not got:
        return np.zeros((FRAME, channels), np.float32)
    if got[0].shape != (channels, FRAME):
        raise ValueError("AAC-LC만 섞을 수 있다")
    return got[0].T


@dataclass
class Segment:
    n: int
    ts: bytes
    start: float
    duration: float
    pid: int = 0
    heard: float = 0.0  # 첫 소리의 시각
    at: int = 0  # 첫 소리의 표본 번호
    pcm: np.ndarray = None
    sounds: list = field(default_factory=list)  # (첫 패킷 자리, PES 머리말, [(표본 번호, 프레임)])
    fresh: bool = False  # 앞 조각과 이어지지 않는다


class Mixer:
    def __init__(self):
        self.segments, self.clips, self.decoder, self.shape = [], [], None, None
        self.base = None  # (첫 화면의 pts, 그 시각). 다시 연결되면 새로 잡는다
        self.next = None  # (다음 소리가 올 시각, 그 표본 번호)

    def add(self, n, ts):
        """조각을 번호 순서대로 넣는다. (시작, 길이)를 초로 돌려준다. 처음 넣은 조각의 첫 화면이 0초다."""
        if self.segments and n <= self.segments[-1].n:
            raise ValueError("조각은 번호 순서대로 넣어야 한다")
        pictures, pid, sounds = read(ts)
        if not pictures:
            raise ValueError("화면이 없는 조각이다")
        sounds = [(at, *frames(pes)) for at, pes in sounds]
        kinds = {shape(f) for *_, got in sounds for f in got}
        if len(kinds) > 1:
            raise ValueError("조각 안에서 소리 형식이 바뀐다")

        last, start, fresh = self.segments[-1] if self.segments else None, 0.0, True
        if last:
            end = last.start + last.duration
            start = self.base[1] + away(pictures[0], self.base[0])
            fresh = not -1 < start - end < JUMP
            if fresh:
                start = end
        spans = [away(p, pictures[0]) for p in pictures]
        length = max(spans) - min(spans)
        length += length / max(1, len(pictures) - 1)
        seg = Segment(n, ts, start, length, pid)

        if kinds:
            kind = kinds.pop()
            if self.shape and kind != self.shape:  # 표본 번호의 뜻이 달라지므로 앞의 것을 버린다
                self.segments, self.clips, self.next = [], [], None
            fresh = fresh or kind != self.shape or not self.next
            if fresh:
                self.decoder = coder("aac", "r", *kind)
            seg.fresh, self.shape = fresh, kind
            self.hear(seg, pictures[0], sounds)
        self.base = pictures[0], start
        self.segments.append(seg)
        while self.segments[0].start < start - KEEP:
            self.segments.pop(0)
        oldest = next((s.at for s in self.segments if s.pcm is not None), 0)
        self.clips = [c for c in self.clips if c[0] + len(c[1]) + AFTER * self.shape[0] > oldest]
        return start, length

    def hear(self, seg, first, sounds):
        """소리를 풀어 표본 번호를 매긴다. 번호는 1024의 배수로만 늘어나 조각끼리 압축 단위가 맞는다."""
        rate, channels = self.shape
        chunks = []
        for at, head, pts, got in sounds:
            when, spot = seg.start + away(pts, first), 0
            if self.next:
                due, spot = self.next
                if when - due > GAP:
                    missing = round((when - due) * rate / FRAME)
                    spot += missing * FRAME
                    if chunks:
                        chunks.append(np.zeros((missing * FRAME, channels), np.float32))
            if not chunks:
                seg.heard, seg.at = when, spot
            chunks += [decode(self.decoder, f, channels) for f in got]
            seg.sounds.append((at, head, [(spot + i * FRAME, f) for i, f in enumerate(got)]))
            self.next = when + len(got) * FRAME / rate, spot + len(got) * FRAME
        seg.pcm = np.concatenate(chunks) if chunks else None

    def lay(self, at, clip):
        """at초에 해설(48k 모노)을 놓는다. 이미 넣은 조각 중 소리가 바뀌는 번호들을 돌려준다.

        아직 넣지 않은 조각은 add한 뒤 touched(n)으로 묻는다.
        """
        heard = [s for s in self.segments if s.pcm is not None]
        if not heard:
            raise ValueError("소리가 있는 조각을 먼저 넣어야 한다")
        rate = self.shape[0]
        clip = np.asarray(clip, np.float32)
        if rate != 48000:
            clip = resample(clip, 48000, rate)
        near = max((s for s in heard if s.heard <= at), key=lambda s: s.at, default=heard[0])
        self.clips.append((near.at + round((at - near.heard) * rate), clip))
        return [s.n for s in heard if self.meets(s, self.clips[-1])]

    def touched(self, n):
        """이 조각을 make로 새로 만들어야 하는지."""
        seg = self.find(n)
        return seg.pcm is not None and any(self.meets(seg, c) for c in self.clips)

    def find(self, n):
        for s in self.segments:
            if s.n == n:
                return s
        raise KeyError(n)

    def meets(self, seg, clip):
        at, voice = clip
        rate = self.shape[0]
        return at - BEFORE * rate < seg.at + len(seg.pcm) and seg.at < at + len(voice) + AFTER * rate

    def blend(self, pcm, a):
        """표본 번호 a에서 시작하는 방송 소리에 해설을 섞는다."""
        rate, where = self.shape[0], np.arange(a, a + len(pcm))
        gain, voice, under = np.ones(len(pcm), np.float32), np.zeros(len(pcm), np.float32), np.zeros(len(pcm), bool)
        for at, clip in self.clips:
            end = at + len(clip)
            gain = np.minimum(gain, np.interp(where, [at - BEFORE * rate, at, end, end + AFTER * rate], [1, DUCK, DUCK, 1]))
            lo, hi = max(a, at), min(a + len(pcm), end)
            if lo < hi:
                voice[lo - a:hi - a] += clip[lo - at:hi - at]
                under[lo - a:hi - a] = True
        out = pcm * gain[:, None] + voice[:, None]
        over = np.abs(out) - CEILING
        soft = np.sign(out) * (CEILING + (1 - CEILING) * np.tanh(over / (1 - CEILING)))
        return np.where((over > 0) & under[:, None], soft, out).astype(np.float32)

    def tail(self, seg):
        """다음 조각이 아직 없을 때, 마지막 프레임에 반쯤 담긴 다음 소리. 이것을 넣고 압축하면 원본과 같은 값이 나온다."""
        rate, channels = self.shape
        dec = coder("aac", "r", rate, channels)
        last = [f for *_, got in seg.sounds for _, f in got][-2:]
        for f in last:
            decode(dec, f, channels)
        quiet = encode(np.zeros((FRAME * 2, channels), np.float32), rate, channels)[0]
        return decode(dec, adts(last[-1], quiet), channels)

    def make(self, n):
        """해설을 섞은 조각. 다음 조각을 아직 넣지 않았어도 이음매가 이어진다."""
        seg = self.find(n)
        if seg.pcm is None:
            raise ValueError("소리가 없는 조각이다")
        rate, channels = self.shape
        a, end = seg.at - CONTEXT * FRAME, seg.at + len(seg.pcm)
        pcm = np.zeros((end - a + AHEAD * FRAME, channels), np.float32)
        after = next((s for s in self.segments if s.n > n and s.pcm is not None), None)
        joined = after and not after.fresh and after.at == end
        for s in self.segments:
            if s.pcm is not None and (s.n <= n or joined):
                lo, hi = max(a, s.at), min(a + len(pcm), s.at + len(s.pcm))
                if lo < hi:
                    pcm[lo - a:hi - a] = s.pcm[lo - s.at:hi - s.at]
        if not joined:
            pcm[end - a:end - a + FRAME] = self.tail(seg)
        made = encode(self.blend(pcm, a), rate, channels)

        ts, out, new, count = seg.ts, bytearray(), {}, None
        for where, head, got in seg.sounds:
            pes = bytearray(head + b"".join(adts(f, made[(spot - a) // FRAME]) for spot, f in got))
            pes[4:6] = struct.pack(">H", len(pes) - 6 if len(pes) - 6 < 65536 else 0)
            new[where], count = packets(seg.pid, ts[where + 3] & 15 if count is None else count, pes)
        for at in range(0, len(ts) - SIZE + 1, SIZE):
            if (ts[at + 1] & 31) << 8 | ts[at + 2] != seg.pid:
                out += ts[at:at + SIZE]
            elif at in new:
                out += new[at]
        return bytes(out)


def resample(clip, before, after):
    """모노 float32의 초당 표본 수를 바꾼다."""
    r = av.AudioResampler("flt", "mono", after)
    one = av.AudioFrame.from_ndarray(np.ascontiguousarray(clip, np.float32)[None], "flt", "mono")
    one.sample_rate = before
    return np.concatenate([f.to_ndarray()[0] for f in [*r.resample(one), *r.resample(None)]])
