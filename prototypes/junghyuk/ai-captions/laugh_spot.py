"""웃음소리의 글자("하하")를 웃는 얼굴 위에 띄울 자리를 찾는다. AI 서비스에 묻지 않고 이 컴퓨터에서 셈한다.

python laugh_spot.py --get        표정 모델을 받는다 (서버 이미지를 만들 때)

왜: word_motion.py는 소리 나는 것의 자리를 AI에게 사진으로 묻는다. 물을 수 없으면 튀어나오는 글자가 하나도 안 떴고, 라이브는 늘 그랬다.
얼굴은 speaker_spot.py의 YuNet이 찾고, 그 얼굴이 웃는지는 표정 모델이 본다. 누구의 얼굴인지는 모른다.
옆사람에게 붙은 글자는 없는 것보다 나쁘다. 그래서 웃는 얼굴이 꼭 하나일 때만 띄우고, 나머지는 자막 줄에만 둔다.
비명과 울음에는 쓰지 않는다. 놀란 얼굴과 슬픈 얼굴은 소리를 낸 사람이 아니라 보던 사람일 때가 많고, 모델도 울음을 잘 가리지 못했다(슬픈 40명 중 4명만 찾음).

모델: Progressive Teacher, MobileFaceNet (Apache-2.0, https://github.com/opencv/opencv_zoo/tree/main/models/facial_expression_recognition)
"""

import io
import sys
from collections.abc import Callable, Iterator

import speaker_spot as P
import word_motion as M

MODEL = P.S.FOLDER / "facial_expression_recognition_mobilefacenet_2022july.onnx"
SHA256 = "4f61307602fc089ce20488a31d4e4614e3c9753a7d6c41578c854858b183e1a9"
SOURCE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505ae/models/facial_expression_recognition/"
SPOTS = ((38.2946, 51.6963), (73.5318, 51.5014), (56.0252, 71.7366), (41.5493, 92.3655), (70.7299, 92.2041))  # 모델이 받는 112x112 그림에서 두 눈, 코, 입의 두 끝이 놓일 자리
HAPPY = 3  # 모델이 내는 일곱 표정 가운데 웃음의 차례
SMILE = 0.8  # 화면들의 평균이 이 이상이면 웃는 얼굴이다. 배우 40명씩의 영상(CREMA-D)에서 웃는 사람은 36명, 덤덤한 사람은 1명, 화난·무서운·슬픈 사람은 120명 중 10명이 넘었다 (2027-01-02)
MAYBE = 0.5  # 다른 얼굴이 이 이상이면 그 사람이 웃었을 수도 있으므로 띄우지 않는다
SMALL = 0.12  # 얼굴의 높이가 화면의 이보다 작으면 표정을 알 수 없다. 그런 얼굴은 가장 크게 나온 얼굴의 절반도 안 될 때만 무시한다
STRAY = 0.2  # 화면 사이에 얼굴이 이보다 많이 움직이면 다른 사람으로 본다
LIFT = 0.24  # 화면(motion.ts)은 웃음 글자를 y보다 이만큼 위에 그린다. 글자가 뜰 높이에 미리 더해 둔다
ABOVE = 0.05  # 글자는 얼굴 네모의 위쪽에서 이만큼 더 위에 뜬다
HEAD = 0.12  # 얼굴의 위쪽이 화면 위에서 이보다 가까우면 글자가 얼굴을 가린다. 그때는 얼굴 옆에 띄운다 (진짜 영상 12곳 중 2곳, 2027-01-02)
BESIDE, ROOM = 0.09, 0.18  # 얼굴 옆에 띄울 때 얼굴 끝에서 글자 가운데까지의 거리와, 글자가 들어갈 너비
OFTEN, RUN = 200, 4  # 처음에 못 띄운 웃음은 이 간격(ms)으로 더 보고, 웃는 얼굴 하나가 이만큼(0.6초) 이어지면 그때부터 띄운다. 올린 영상에서만 한다

Look = tuple[P.Box, float]  # 얼굴 네모와 웃는 정도


def mood():
    """(화면, 얼굴의 다섯 점) → 웃는 정도(0~1). 얼굴을 바로 세워 112x112로 오려서 본다"""
    import numpy as np
    import onnxruntime as ort

    o = ort.SessionOptions()
    o.intra_op_num_threads, o.log_severity_level = 1, 3
    model = ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"])
    name, spots = model.get_inputs()[0].name, np.array(SPOTS)
    middle = spots.mean(0)
    a = spots - middle
    grid = np.stack(np.meshgrid(np.arange(112), np.arange(112)), -1).reshape(-1, 2) - middle

    def happy(picture, points) -> float:
        b = points - points.mean(0)
        c, s = (a * b).sum() / (a * a).sum(), (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() / (a * a).sum()
        at = grid @ np.array([[c, s], [-s, c]]) + points.mean(0)
        high, wide = picture.shape[:2]
        x, y = np.clip(at[:, 0], 0, wide - 1.001), np.clip(at[:, 1], 0, high - 1.001)
        i, j = x.astype(int), y.astype(int)
        u, v, p = (x - i)[:, None], (y - j)[:, None], picture.astype("float32")
        cut = (p[j, i] * (1 - u) + p[j, i + 1] * u) * (1 - v) + (p[j + 1, i] * (1 - u) + p[j + 1, i + 1] * u) * v
        out = model.run(None, {name: (cut.reshape(112, 112, 3).transpose(2, 0, 1)[None] / 127.5 - 1).astype("float32")})[0][0]
        share = np.exp(out - out.max())
        return float(share[HAPPY] / share.sum())

    return happy


def reader() -> Callable | None:
    """화면(높이, 너비, 빨강·초록·파랑) → 얼굴마다 (네모, 웃는 정도). 모델 파일이 없거나 열리지 않으면 None"""
    if not (P.MODEL.exists() and MODEL.exists()):
        return None
    try:
        find, happy = P.finder(), mood()
    except Exception as e:  # noqa: BLE001  모델이 깨졌어도 자막은 나와야 한다. 글자가 튀어나오지 않을 뿐이다
        return print("얼굴 모델을 열지 못함:", type(e).__name__, flush=True)
    return lambda picture: [(box, happy(picture, points)) for box, points in find(picture[:, :, ::-1], points=True)]


def laugher(looks: list[list[Look]]) -> list[tuple[float, float]] | None:
    """화면마다의 얼굴들 → 화면마다 글자의 x, y. 웃는 얼굴이 하나로 가려지지 않으면 None"""
    if not looks or not all(looks):
        return None
    size = lambda box: box[3] - box[1]  # noqa: E731
    best = [max(faces, key=lambda f: f[1]) for faces in looks]
    if sum(h for _, h in best) < SMILE * len(best) or min(size(b) for b, _ in best) < SMALL:
        return None
    for (box, _), faces in zip(best, looks):
        if any(h >= MAYBE or (size(b) < SMALL and size(b) * 2 > size(box)) for b, h in faces if b is not box):
            return None
    at = [((b[0] + b[2]) / 2, b[1]) for b, _ in best]
    if any(max(abs(a[0] - b[0]), abs(a[1] - b[1])) > STRAY for a, b in zip(at, at[1:])):
        return None
    boxes = [b for b, _ in best]
    side = beside(boxes, [[b for b, _ in faces if b is not box] for box, faces in zip(boxes, looks)]) if min(b[1] for b in boxes) < HEAD else None
    spots = side or [(x, y - ABOVE) for x, y in at]
    return [(round(min(1.0, max(0.0, x)), 3), round(min(1.0, max(0.0, y + LIFT)), 3)) for x, y in spots]


def beside(boxes: list[P.Box], others: list[list[P.Box]]) -> list[tuple[float, float]] | None:
    """얼굴 옆의 자리. 화면마다 오가지 않게 한쪽으로 정하고, 넓은 쪽부터 본다. 자리가 없거나 다른 얼굴이 있으면 None"""
    right = lambda b: (b[2] + BESIDE, (max(0.0, b[1]) + b[3]) / 2)  # noqa: E731
    left = lambda b: (b[0] - BESIDE, (max(0.0, b[1]) + b[3]) / 2)  # noqa: E731
    free = {right: 1 - max(b[2] for b in boxes), left: min(b[0] for b in boxes)}
    for way in sorted(free, key=free.get, reverse=True):
        spots = [way(b) for b in boxes]
        if free[way] >= ROOM and not any(abs(x - (b[0] + b[2]) / 2) < BESIDE + (b[2] - b[0]) / 2 and b[1] - 0.05 < y < b[3] + 0.05 for (x, y), rest in zip(spots, others) for b in rest):
            return spots
    return None


def later(looks: list[list[Look]], left: int) -> tuple[int, int, list] | None:
    """OFTEN마다 본 얼굴들 → (늦출 ms, 떠 있을 ms, 화면마다 글자의 x, y). 웃는 얼굴이 사라지면 글자도 거기서 끝난다. 둘이 함께 웃은 화면이 하나라도 있으면 누구의 소리인지 모르므로 None"""
    if any(sum(h >= MAYBE for _, h in faces) > 1 for faces in looks):
        return None
    for i in range(len(looks) - RUN + 1):
        n = next((n for n in range(RUN, len(looks) - i) if not laugher(looks[i : i + n + 1])), len(looks) - i)
        at, stay = laugher(looks[i : i + RUN]) and laugher(looks[i : i + n]), (left - i * OFTEN if i + n == len(looks) else n * OFTEN)
        if at and stay >= M.READ:
            return i * OFTEN, stay, at
    return None


def pictures(frames: Iterator, times: list[int]) -> list:
    """(때 ms, 화면)들에서 times마다의 그림. 영상이 먼저 끝나면 찾은 것까지만 준다"""
    import screen_text as T

    got = []
    for ms, f in frames:
        while len(got) < len(times) and ms >= times[len(got)]:
            got.append(T.photo(f, P.WIDTH))
        if len(got) == len(times):
            break
    return got


def of_video(video, read: Callable) -> Callable[[int, int, int], dict | None]:
    """올린 영상에서 (장면의 시작 ms, 장면의 길이, 웃음의 끝 ms) → fly를 만드는 함수. 화면을 읽다 실패하면 그 줄만 튀어나오지 않는다"""

    def find(start: int, left: int, end: int) -> dict | None:
        try:
            return look(start, left, end)
        except Exception as e:  # noqa: BLE001  한 줄 때문에 다른 효과음의 움직임까지 잃지 않게 한다
            return print("화면을 보지 못함:", type(e).__name__, flush=True)

    def look(start: int, left: int, end: int) -> dict | None:
        import av

        first = [t for t in M.LOOKS if t < left]
        more = range(0, min(left, max(M.LOOKS[-1], end - start)), OFTEN)
        soon = sorted({*first, *(t for t in more if t <= first[-1])})
        with av.open(str(video)) as box:
            track = box.streams.video[0]
            track.codec_context.thread_count, track.codec_context.thread_type = 2, "AUTO"
            zero = (box.start_time or 0) / av.time_base
            box.seek(int((zero + max(0, start / 1000 - 1)) / track.time_base), stream=track)
            frames = (((f.time - zero) * 1000, f) for f in box.decode(track))
            got = dict(zip(soon, pictures(frames, [start + t for t in soon])))
            faces = {t: read(got[t]) for t in first if t in got}
            if len(faces) >= min(2, len(first)) and (at := laugher([*faces.values()])):  # 영상이 끝나 마지막 화면이 없어도 둘이면 안다
                return M.flying("하하", start, left, first, at)
            rest = [t for t in more if t > first[-1]]
            got |= zip(rest, pictures(frames, [start + t for t in rest])) if rest else {}
        if found := later([faces[t] if t in faces else read(got[t]) for t in more if t in got], left):
            wait, stay, at = found
            return M.flying("하하", start + wait, stay, [k * OFTEN for k in range(len(at))], at)
        return None

    return find


def of_parts(parts: list[tuple[float, int, bytes]], row: dict, read: Callable) -> dict | None:
    """라이브: 조각들((시작한 때 ms, 첫 화면의 시각, 내용), 차례대로)에서 웃음 줄 하나의 fly를 만든다. 장면이 곧 바뀌면 바뀐 장면에서 띄운다"""
    import av

    import screen_text as T

    shots, start, end = [], row["startMs"], row["startMs"] + 1000 + M.SPAN
    for (at, pts, data), (until, *_) in zip(parts, [*parts[1:], (float("inf"),)]):
        if until <= start or at >= end:
            continue
        with av.open(io.BytesIO(data), format="mpegts") as box:
            track = box.streams.video[0]
            track.codec_context.thread_count, track.codec_context.skip_frame = 1, "NONREF"  # 다른 화면이 쓰지 않는 화면은 풀지 않는다. CPU가 3분의 1쯤 덜 든다
            for f in box.decode(track):
                ms = at + (float(f.pts * f.time_base) - pts / 90000) * 1000
                if ms >= end:
                    break
                if ms >= start and (not shots or ms - shots[-1][0] >= P.GLIMPSE):
                    shots.append((ms, f.reformat(32, 18, "gray").to_ndarray().astype("int16"), T.photo(f, P.WIDTH)))
    if not shots or shots[-1][0] < start + M.READ:
        return None
    cuts = [b[0] for a, b in zip(shots, shots[1:]) if M.changed(a[1], b[1])]
    seen = M.scene(row, lambda at: int(min([c for c in cuts if c > at], default=shots[-1][0]) - at))
    if not seen:
        return None
    begin, left = seen
    times = [t for t in M.LOOKS if t < left]
    at = laugher([read(next(p for ms, _, p in shots if ms >= begin + t)) for t in times])
    return at and M.flying("하하", begin, left, times, at)


def get() -> None:
    """모델 파일을 받는다. 코드에 적힌 값과 다르면 두지 않고 멈춘다"""
    import hashlib
    from urllib.request import urlopen

    if not (MODEL.exists() and hashlib.sha256(MODEL.read_bytes()).hexdigest() == SHA256):
        with urlopen(SOURCE + MODEL.name, timeout=60) as reply:
            data = reply.read()
        if hashlib.sha256(data).hexdigest() != SHA256:
            raise SystemExit(f"{MODEL.name}이 코드에 적힌 파일과 다릅니다.")
        MODEL.write_bytes(data)
    print("표정 모델이 있음")


if __name__ == "__main__" and sys.argv[1:] == ["--get"]:
    get()
