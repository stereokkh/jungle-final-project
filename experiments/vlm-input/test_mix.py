import io
import unittest
from fractions import Fraction

import av
import numpy as np

import mix
from mix import FRAME, WRAP, Mixer

RATE = 48000


def sound(seconds, rate=RATE, channels=2):
    """끊기면 티가 나는 매끄러운 소리. 왼쪽과 오른쪽이 다르다."""
    t = np.arange(int(seconds * rate)) / rate
    left, right = 0.3 * np.sin(2 * np.pi * 220 * t), 0.2 * np.sin(2 * np.pi * 330 * t)
    return np.stack([left, right][:channels]).astype(np.float32)


def broadcast(pcm, rate=RATE, first=0, size=(160, 90), fps=30):
    """2초 조각들. 압축기 하나로 이어서 만들고 화면의 키프레임에서 자른다. 첫 화면의 시각은 first(90k)."""
    layout = "stereo" if len(pcm) == 2 else "mono"
    v, a = av.CodecContext.create("libx264", "w"), mix.coder("aac", "w", rate, len(pcm))
    v.width, v.height, v.pix_fmt, v.framerate, v.time_base = *size, "yuv420p", fps, Fraction(1, fps)
    v.gop_size, v.bit_rate, v.options = fps * 2, 4_000_000, {"sc_threshold": "0", "preset": "ultrafast", "bf": "2"}
    rng, items = np.random.default_rng(1), []
    noise = rng.integers(0, 255, (size[1], size[0] + 200, 3), np.uint8)
    for i in range(int(pcm.shape[1] / rate * fps)):
        f = av.VideoFrame.from_ndarray(np.ascontiguousarray(noise[:, i % 200:i % 200 + size[0]]), "rgb24")
        f.pts, f.time_base = i, v.time_base
        items += [("v", p) for p in v.encode(f)]
    items += [("v", p) for p in v.encode(None)]
    for i in range(pcm.shape[1] // FRAME):
        f = av.AudioFrame.from_ndarray(np.ascontiguousarray(pcm[:, i * FRAME:(i + 1) * FRAME]), "fltp", layout)
        f.sample_rate, f.pts, f.time_base = rate, i * FRAME, a.time_base
        items += [("a", p) for p in a.encode(f)]
    items = [(float(p.pts * p.time_base), float(p.dts * p.time_base), k, p) for k, p in items if p.pts >= 0 or k == "v"]
    out = []
    for n in range(int(pcm.shape[1] / rate) // 2):
        box = io.BytesIO()
        c = av.open(box, "w", "mpegts", options={"mpegts_copyts": "1", "muxdelay": "0", "muxpreload": "0"})
        sv, sa = c.add_stream("libx264", rate=fps), c.add_stream("aac", rate=rate)
        sv.width, sv.height, sv.pix_fmt, sa.layout = *size, "yuv420p", layout
        sv.time_base = sa.time_base = Fraction(1, 90000)
        turn = -1
        for pts, dts, k, p in sorted(items, key=lambda x: (x[1], x[2])):
            if k == "v":
                turn += p.is_keyframe
            if (turn if k == "v" else int(pts // 2)) != n:
                continue
            q = av.Packet(bytes(p))
            q.stream, q.time_base, q.is_keyframe = sv if k == "v" else sa, Fraction(1, 90000), p.is_keyframe
            q.pts, q.dts = round(pts * 90000) + 90000, round(dts * 90000) + 90000
            c.mux(q)
        c.close()
        out.append(shift(box.getvalue(), first - 90000))
    return out


def shift(ts, by):
    """모든 PTS와 DTS를 옮긴다. 33비트를 넘는 방송을 흉내 낸다."""
    out = bytearray(ts)

    def move(i):
        t = (mix.pes_time(ts, i) + by) % WRAP
        out[i:i + 5] = bytes([ts[i] & 0xF1 | t >> 30 << 1, t >> 22 & 255, (t >> 15 & 127) << 1 | 1, t >> 7 & 255, (t & 127) << 1 | 1])

    for at in range(0, len(ts), 188):
        body = at + 4 + (1 + ts[at + 4] if ts[at + 3] & 0x20 else 0)
        if ts[at + 1] & 0x40 and ts[body:body + 3] == b"\0\0\1":
            for flag, i in ((0x80, body + 9), (0x40, body + 14)):
                if ts[body + 7] & flag:
                    move(i)
    return bytes(out)


def rest(ts, pid):
    """소리를 뺀 나머지 패킷"""
    return b"".join(ts[i:i + 188] for i in range(0, len(ts), 188) if (ts[i + 1] & 31) << 8 | ts[i + 2] != pid)


def heard(parts):
    """조각들을 이어서 플레이어처럼 압축 풀기 하나로 푼다."""
    dec, out = av.CodecContext.create("aac", "r"), []
    for ts in parts:
        for _, pes in mix.read(ts)[2]:
            for f in mix.frames(pes)[2]:
                out += [x.to_ndarray() for x in dec.decode(av.Packet(f))]
    return np.concatenate(out, 1)


def times(ts):
    return [(pts, len(got)) for _, pts, got in (mix.frames(p) for _, p in mix.read(ts)[2])]


def mixed(parts, *lays, ahead=True):
    """플레이어가 받는 것과 같이, 바뀌는 조각만 새로 만든 목록."""
    m = Mixer()
    if ahead:
        for n, ts in enumerate(parts):
            m.add(n, ts)
        for at, clip in lays:
            m.lay(at, clip)
        return [m.make(n) if m.touched(n) else ts for n, ts in enumerate(parts)]
    out = []
    for n, ts in enumerate(parts):
        m.add(n, ts)
        if not n:
            for at, clip in lays:
                m.lay(at, clip)
        out.append(m.make(n) if m.touched(n) else ts)
    return out


def level(x):
    return float(np.sqrt((x ** 2).mean()))


class Mixing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pcm = sound(12)
        cls.parts = broadcast(cls.pcm)
        cls.plain = heard(cls.parts)

    def test_timeline_starts_at_the_first_picture(self):
        m = Mixer()
        got = [m.add(n + 40, ts) for n, ts in enumerate(self.parts)]
        np.testing.assert_allclose([s for s, _ in got], [0, 2, 4, 6, 8, 10], atol=1e-3)
        np.testing.assert_allclose([d for _, d in got], 2, atol=1e-3)

    def test_only_the_sound_changes(self):
        clip = np.full(RATE * 3, 0.2, np.float32)
        made = mixed(self.parts, (3, clip))
        self.assertEqual([a != b for a, b in zip(made, self.parts)], [False, True, True, True, False, False])
        for a, b in zip(self.parts, made):
            pid = mix.read(a)[1]
            self.assertEqual(rest(a, pid), rest(b, pid))
            self.assertEqual(times(a), times(b))
            counts = [b[i + 3] & 15 for i in range(0, len(b), 188) if (b[i + 1] & 31) << 8 | b[i + 2] == pid]
            self.assertTrue(all((y - x) % 16 == 1 for x, y in zip(counts, counts[1:])))
            with av.open(io.BytesIO(b)) as c:  # 다른 도구로 읽어도 같아야 한다
                self.assertEqual(sum(1 for p in c.demux(audio=0) if p.size), sum(k for _, k in times(a)))
        self.assertEqual(heard(made).shape, self.plain.shape)

    def test_click_lands_on_its_sample(self):
        clip = np.zeros(RATE, np.float32)
        clip[4800:4810] = 0.9
        got = heard(mixed(self.parts, (3.5, clip))) - heard(mixed(self.parts, (3.5, np.zeros(RATE, np.float32))))
        self.assertLess(abs(int(np.abs(got[0]).argmax()) - (3.6 * RATE + 5)), 0.005 * RATE)

    def test_broadcast_goes_down_and_comes_back(self):
        got = heard(mixed(self.parts, (3, np.zeros(RATE * 2, np.float32))))
        for ch in (0, 1):
            ratio = lambda a, b: level(got[ch, int(a * RATE):int(b * RATE)]) / level(self.plain[ch, int(a * RATE):int(b * RATE)])  # noqa: E731
            self.assertAlmostEqual(ratio(3.1, 4.9), 0.35, delta=0.01)
            self.assertAlmostEqual(ratio(2.1, 2.7), 1, delta=0.01)
            self.assertAlmostEqual(ratio(5.45, 5.95), 1, delta=0.01)

    def check_joins(self, made, clip_at, clip):
        """섞은 값을 직접 계산한 것과 견준다. 이음매의 오차가 조각 안쪽보다 튀면 끊긴 것이다."""
        got, n = heard(made), self.plain.shape[1]
        where = np.arange(n) / RATE
        end = clip_at + len(clip) / RATE
        want = self.plain * np.interp(where, [clip_at - 0.25, clip_at, end, end + 0.4], [1, 0.35, 0.35, 1])
        at = round(clip_at * RATE)
        want[:, at:at + len(clip)] += clip
        off = np.abs(got - want)
        edges, i = [], 0
        for ts in made:
            edges.append(i)
            i += sum(k for _, k in times(ts)) * FRAME
        near = max(off[:, e - FRAME * 2:e + FRAME * 2].max() for e in edges[1:])
        self.assertLess(near, 0.01)

    def test_no_click_between_segments(self):
        t = np.arange(RATE * 3) / RATE
        clip = (0.2 * np.sin(2 * np.pi * 500 * t) * np.minimum(1, np.minimum(t, 3 - t) * 100)).astype(np.float32)
        for ahead in (True, False):
            with self.subTest(ahead=ahead):
                self.check_joins(mixed(self.parts, (3, clip), ahead=ahead), 3, clip)

    def test_loud_sounds_do_not_clip(self):
        parts = broadcast(np.clip(sound(6) * 3.2, -0.95, 0.95))
        t = np.arange(RATE) / RATE
        got = heard(mixed(parts, (2.5, (0.88 * np.sin(2 * np.pi * 300 * t)).astype(np.float32))))
        self.assertLess(np.abs(got[:, int(2.55 * RATE):int(3.45 * RATE)]).max(), 1.03)

    def test_clock_wrap_and_reconnect(self):
        parts = broadcast(self.pcm, first=WRAP - 90000 * 3)
        m = Mixer()
        np.testing.assert_allclose([m.add(n, ts)[0] for n, ts in enumerate(parts)], [0, 2, 4, 6, 8, 10], atol=1e-3)
        m.lay(3, np.zeros(RATE, np.float32))
        self.assertEqual(times(m.make(1)), times(parts[1]))
        self.assertAlmostEqual(m.add(6, self.parts[0])[0], 12, places=2)  # 다시 연결되어 시각이 처음부터

    def test_missing_segment_leaves_its_room(self):
        m = Mixer()
        for n in (0, 1, 3, 4):
            m.add(n, self.parts[n])
        self.assertEqual(m.lay(6.5, np.zeros(RATE, np.float32)), [3])
        self.assertAlmostEqual(m.find(3).at / RATE, 6, delta=0.03)

    def test_lay_ahead_and_forget(self):
        m = Mixer()
        m.add(0, self.parts[0])
        self.assertEqual(m.lay(3.5, np.zeros(RATE, np.float32)), [])
        for n in (1, 2, 3):
            m.add(n, self.parts[n])
        self.assertEqual([m.touched(n) for n in range(4)], [False, True, True, False])
        for n in range(4, 40):
            m.add(n, shift(self.parts[n % 6], (n - n % 6) * 2 * 90000))
        self.assertEqual((m.segments[0].n, m.clips), (9, []))

    def test_other_rate_and_mono(self):
        for rate, channels in ((44100, 2), (48000, 1)):
            with self.subTest(rate=rate, channels=channels):
                parts = broadcast(sound(6, rate, channels), rate)
                clip = np.zeros(RATE, np.float32)
                clip[24000:24010] = 0.9
                made = mixed(parts, (2.5, clip))
                self.assertEqual([times(p) for p in made], [times(p) for p in parts])
                off = heard(made) - heard(mixed(parts, (2.5, clip * 0)))
                self.assertLess(abs(int(np.abs(off[0]).argmax()) - 3 * rate), 0.005 * rate)

    def test_cut_or_broken_sound_does_not_stop_the_broadcast(self):
        broken = bytearray(self.parts[1])
        at = mix.read(self.parts[1])[2][3][0]
        broken[at + 60:at + 180] = bytes(range(120))
        m = Mixer()
        m.add(0, self.parts[0])
        m.add(1, bytes(broken))
        m.add(2, self.parts[2][:len(self.parts[2]) // 376 * 188])
        m.lay(3, np.zeros(RATE * 2, np.float32))
        self.assertEqual(times(m.make(1)), times(bytes(broken)))
        self.assertEqual(times(m.make(2)), times(self.parts[2][:len(self.parts[2]) // 376 * 188]))


if __name__ == "__main__":
    unittest.main()
