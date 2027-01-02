"""대사 줄마다 말하는 사람의 얼굴 자리를 붙인다. 화면은 사용자가 고르면 대사를 얼굴을 피해 그 사람 옆에 띄운다.

python speaker_spot.py <영상> <자막.json>
python speaker_spot.py --get        얼굴 찾는 모델을 받는다 (서버 이미지를 만들 때)

왜: 소리를 못 들으면 누가 말하는지 목소리로 알 수 없다. 자막이 말하는 사람 옆에 있으면 이름표가 없어도 안다.
얼굴이 어디 있는지는 이 컴퓨터의 YuNet이 찾고, 그 가운데 누가 말하는지만 AI에게 소리와 화면으로 묻는다. YuNet은 누구의 얼굴인지는 모른다.
붙이는 칸은 near: {"x", "y": 말하는 얼굴의 가운데, "faces": 줄이 떠 있는 동안 보인 모든 얼굴의 [왼쪽, 위, 오른쪽, 아래]}이다. 자리는 화면 전체를 1로 본 값이다.
누가 말하는지 모르면 x, y 없이 faces만 붙인다. 화면은 가운데가 비어 있으면 가운데에, 아니면 아래에 띄워 보는 사람이 알아서 읽게 한다.
얼굴이 하나도 안 보이면 붙이지 않는다. 그 줄은 늘 있던 아래에 나온다.

같은 사람이 이어 말하고 얼굴이 하나뿐인 같은 장면이면 다시 묻지 않고 앞의 답을 쓴다. 줄마다 물으면 1분 토큰 한도를 기다리는 시간이 대부분이었다.
얼굴이 둘 이상이면 줄마다 묻는다. 이름표 단계가 화자가 바뀐 것을 놓치면 앞의 답이 앞사람에게 붙었다 (2026-12-31, 이어진 5줄이 듣던 사람 옆에 떴다).
묻는 동안에도 화면을 계속 읽는다. 답을 기다리는 시간과 화면을 읽는 시간이 겹쳐서 늦어지지 않는다.
말하는 중에 장면이 바뀌어 사람의 자리가 달라지는 줄은 묻지 않고 x, y 없이 둔다. 바뀌기 전의 화면을 보내면 앞사람을 골랐다 (2026-12-31, 겹친 6쌍 중 2쌍).
확대하거나 흔들려서 화면만 달라지고 얼굴 자리가 그대로면 같은 사람으로 본다. 화면만 보고 가르면 맞던 자리를 잃었다.

AWS를 쓸 때(CAPTION_AI=bedrock)는 얼굴이 하나뿐인 줄만 묻는다. Claude는 소리를 듣지 못해 둘 가운데 누가 말하는지 가릴 수 없다. 그런 줄은 누군지 모르는 줄로 둔다.

모델: YuNet (MIT, Copyright (c) 2020 Shiqi Yu, https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)
"""

import base64
import copy
import json
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from itertools import chain
from pathlib import Path

import dialogue as D
import quick_sfx as Q
import sure_sfx as S
import word_motion as M

MODEL = S.FOLDER / "face_detection_yunet_2026may.onnx"
SHA256 = "ebafce4e3c118d6554634be5c27ab333b4c047a9a8c3faf1d7cf93101c22f0f0"
SOURCE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505ae/models/face_detection_yunet/"
WIDTH = 640  # 얼굴을 찾을 때의 화면 너비. 모델은 10~300픽셀의 얼굴을 찾는다
FACE = 0.6  # 이 점수 이상만 얼굴로 본다. 새 영상 24편에서 큰 얼굴 26개 중 24개를 찾았다 (2026-12-31)
SAME = 0.3  # 이만큼 겹치면 같은 얼굴이다
EVERY = 300  # 줄이 떠 있는 동안 얼굴을 다시 찾는 간격(ms)
NEXT = 3000  # 다음 줄이 이 안에(ms) 시작하면 영상을 뒤로 돌리지 않고 이어서 읽는다. 돌리면 1초 앞의 온전한 화면부터 다시 풀어야 하고, 온전한 화면은 보통 2~5초마다 있다
GLIMPSE = 90  # 화면을 보는 간격(ms). 모든 화면을 보면 서버 CPU를 더 쓰는데, 장면이 바뀐 것은 이만큼마다 봐도 안다
SEEN = 0.5  # 말하는 사람이 보인다는 확률
CLOSE = 0.15  # AI가 답한 자리에서 이만큼 안에 있는 얼굴만 그 사람으로 본다
EDGE = 300  # 말의 처음과 끝에서 이만큼 안에 장면이 바뀐 것은 따지지 않는다(ms). 자막의 때가 그만큼 어긋날 수 있다
AHEAD = 8  # 답을 기다리는 요청을 이만큼까지 쌓아 두고 화면을 먼저 읽는다. 더 쌓으면 그림이 램을 차지한다
MOST = 200  # 한 영상에서 묻는 가장 많은 수. STOP은 시간만 막아서, 답이 빨리 오면 그만큼 더 묻는다
STOP = 420  # 이 시간(초)이 지나면 더 묻지 않는다. caption_job.py는 한 단계를 600초까지 기다리고, 넘으면 받은 답까지 버린다

Box = tuple[float, float, float, float]


def overlap(a: Box, b: Box) -> float:
    """겹친 넓이를 합친 넓이로 나눈 값. 예: 같은 네모면 1, 떨어져 있으면 0"""
    both = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both)


def finder():
    """화면(높이, 너비, 파랑·초록·빨강) → 얼굴 네모들. 자리는 화면 전체를 1로 본 값. points면 얼굴마다 (네모, 두 눈·코·입의 두 끝의 자리(픽셀))를 준다"""
    import numpy as np
    import onnxruntime as ort

    o = ort.SessionOptions()
    o.intra_op_num_threads = 1
    model = ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"])
    names = [x.name for x in model.get_outputs()]

    def find(picture, points: bool = False) -> list:
        high, wide = picture.shape[:2]
        pad = np.zeros((-(-high // 32) * 32, -(-wide // 32) * 32, 3), "float32")  # 모델은 32로 나누어떨어지는 크기만 받는다
        pad[:high, :wide] = picture
        out, found = dict(zip(names, model.run(None, {"input": pad.transpose(2, 0, 1)[None]}))), []
        for step in (8, 16, 32):  # 작은 얼굴, 보통 얼굴, 큰 얼굴
            sure = np.sqrt(np.clip(out[f"cls_{step}"][0, :, 0], 0, 1) * np.clip(out[f"obj_{step}"][0, :, 0], 0, 1))
            for i in np.flatnonzero(sure >= FACE):
                (row, col), (x, y, w, h) = divmod(int(i), pad.shape[1] // step), out[f"bbox_{step}"][0][i]
                dots = (out[f"kps_{step}"][0][i].reshape(5, 2) + (col, row)) * step
                x, y, w, h = (col + x) * step, (row + y) * step, np.exp(w) * step, np.exp(h) * step
                found.append((float(sure[i]), (float((x - w / 2) / wide), float((y - h / 2) / high), float((x + w / 2) / wide), float((y + h / 2) / high)), dots))
        keep: list[tuple] = []
        for _, box, dots in sorted(found, key=lambda f: f[:2], reverse=True):
            if all(overlap(box, k) <= SAME for k, _ in keep):
                keep.append((box, dots))
        return keep if points else [box for box, _ in keep]

    return find


def merge(boxes: list[Box]) -> list[Box]:
    """여러 화면의 얼굴 가운데 거의 같은 자리인 것을 모두 덮는 네모로 합친다. 예: 조금씩 움직인 얼굴 다섯 개 → 하나"""
    out: list[Box] = []
    for b in boxes:
        k = next((i for i, a in enumerate(out) if overlap(a, b) > SAME), None)
        if k is None:
            out.append(b)
        else:
            a = out[k]
            out[k] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
    return out


def shown(cues: list[dict]) -> list[tuple[int, int, int]]:
    """줄마다 (시작, 말의 끝, 화면에서 사라지는 때). 내보낼 때 읽을 시간만큼 줄을 더 남기므로(linger), 그동안 바뀐 장면의 얼굴도 피해야 한다"""
    late = copy.deepcopy(cues)
    D.linger(late)
    return [(c["startMs"], c["endMs"], x["endMs"]) for c, x in zip(cues, late)]


def same_view(before: list[Box], faces: list[Box], small, now) -> bool:
    """얼굴이 하나뿐인 같은 장면이면 같은 구도로 본다. 앞의 답을 다시 써도 되는지 가른다"""
    return len(before) == len(faces) == 1 and not M.changed(small, now)


def same_people(before: list[Box], after: list[Box]) -> bool:
    """장면이 바뀐 앞뒤로 얼굴 수가 같고 가로 자리가 CLOSE 안인지"""
    middle = lambda b: (b[0] + b[2]) / 2  # noqa: E731
    return len(before) == len(after) and all(abs(a - b) <= CLOSE for a, b in zip(sorted(map(middle, before)), sorted(map(middle, after))))


def watch(video: Path, spans: list[tuple[int, int, int]], find):
    """줄마다 (물을 때의 화면, 그때의 얼굴들, 떠 있는 동안의 모든 얼굴, 말하는 중에 장면이 바뀌어 사람이 달라졌는지, 견줄 작은 흑백 화면).

    물을 때는 말의 5분의 1이 지난 때다. 말이 시작된 뒤에 장면이 바뀌는 곳을 피해 EDGE만큼은 지나서 묻되, 짧은 말은 가운데를 넘기지 않는다."""
    import av

    import screen_text as T

    with av.open(str(video)) as box:
        track = box.streams.video[0]
        track.codec_context.thread_count, track.codec_context.thread_type = 2, "AUTO"
        track.codec_context.skip_frame = "NONREF"  # 다른 화면이 쓰지 않는 화면은 풀지 않는다. CPU가 30%쯤 덜 든다
        zero = (box.start_time or 0) / av.time_base
        frames, left, past, at = None, [], 0, 0.0  # 앞줄을 읽다 멈춘 자리: 아직 안 푼 화면들, 풀었지만 앞줄의 것이 아니던 화면, 앞줄이 사라진 때, 그 화면의 때
        for a, said, b in spans:
            ask, due, photo, now, every = a + max((said - a) // 5, min(EDGE, (said - a) // 2)), a, None, [], []
            cut, small, last = False, None, None
            if not left or not past <= a <= at + NEXT:  # 앞줄과 겹치는 줄은 지나간 화면을 다시 봐야 한다
                box.seek(int((zero + max(0, a / 1000 - 1)) / track.time_base), stream=track)
                frames, left = box.decode(track), []
            past = b
            for f in chain(left, frames):
                at = (f.time - zero) * 1000
                if at >= b:
                    left = [f]
                    break
                if at < a or last and at - last[2] < GLIMPSE:
                    continue
                gray = f.reformat(32, 18, "gray").to_ndarray().astype("int16")
                if last and a + EDGE < at < said - EDGE and M.changed(last[0], gray):
                    cut = cut or not same_people(*(find(T.photo(x, WIDTH)[:, :, ::-1]) for x in (last[1], f)))
                last = (gray, f, at)
                asked = photo is None and at >= ask
                if at < due and not asked:
                    continue
                faces = find(T.photo(f, WIDTH)[:, :, ::-1])
                every += faces
                due = max(due, int(at) + EVERY)
                if asked:
                    photo, now, small = T.photo(f, 960), faces, gray
            else:
                left = []  # 영상이 끝났다
            yield photo, now, merge(every), cut, small


def who(photo: bytes, clip: dict, text: str) -> dict:
    """이 말을 하는 사람이 보이는지와 얼굴의 자리를 묻는 요청"""
    lead = {"type": "text", "text": f'One frame of a Korean video and the sound of that moment. Someone says: "{text}"'}
    return {
        "model": Q.SHARP,
        "input": [lead, {"type": "image", "data": base64.b64encode(photo).decode(), "mime_type": "image/png"}, clip],
        "questions": {
            "see": {"type": "noul", "instructions": "The person who says these words can be seen in the frame. It is false for a narrator, a voice on a phone, or when only the listener is seen."},
            "col": {"type": "choice", "instructions": "Where from left to right is the face of the person who says these words?", "criteria": M.COL},
            "row": {"type": "choice", "instructions": "Where from top to bottom is the face of the person who says these words?", "criteria": M.ROW},
        },
    }


def speaker(answers: dict | None, faces: list[Box]) -> tuple[float, float] | None:
    """답과 가까운 얼굴의 가운데. 안 보이거나, 자리가 두 곳으로 갈리거나, 가까운 얼굴이 없거나 둘이면 None"""
    if not answers or not faces:
        return None
    see, x, y = M.place(answers)
    if see < SEEN or M.path([0], [answers | {"see": {"noul": 1.0}}]) is None:
        return None
    middle = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)  # noqa: E731
    reach = lambda b: max(abs(middle(b)[0] - x) - (b[2] - b[0]) / 2, 0)  # noqa: E731  얼굴의 가로 끝까지의 거리. 세로는 답이 덜 맞아서 보지 않는다
    near = sorted((reach(b), -(b[2] - b[0]), b) for b in faces if reach(b) <= CLOSE)
    if not near or (len(near) > 1 and near[1][0] - near[0][0] < 0.03 and near[1][1] < near[0][1] / 2):
        return None  # 크기가 비슷한 두 얼굴이 똑같이 가까우면 고르지 않는다
    return middle(near[0][2])


def clash(a: dict, b: dict) -> bool:
    """b에서 말하는 사람이 바뀌었는데 자리는 앞줄 a와 같은 얼굴인지"""
    x, y = a.get("near", {}), b.get("near", {})
    return bool(b.get("turn")) and "x" in x and "x" in y and abs(x["x"] - y["x"]) < 0.08 and abs(x["y"] - y["y"]) < 0.12


def doubt(lines: list[dict], source: list[int | None] | None = None) -> int:
    """앞줄과 다른 사람이 말하는데 자리는 같은 얼굴이면 둘 가운데 하나는 틀렸다. 어느 쪽인지 모르므로 둘 다 모르는 것으로 바꾸고, 바꾼 수를 돌려준다.

    source[i]는 i번째 줄이 쓴 답을 물은 줄이다. 뒷줄의 답을 다시 쓴 줄들도 함께 바꾼다"""
    wrong = [i for i, (a, b) in enumerate(zip(lines, lines[1:])) if clash(a, b)]
    both = {k for i in wrong for k in (i, i + 1)}
    if source:
        late = {source[i + 1] for i in wrong} - {None}
        both |= {k for k, s in enumerate(source) if s in late and "x" in lines[k].get("near", {})}
    for i in both:
        lines[i]["near"] = {"faces": lines[i]["near"]["faces"]}
    return len(both)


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
    print("얼굴 모델이 있음")


def main() -> None:
    import screen_text as T

    video, path = map(Path, sys.argv[1:3])
    if not MODEL.exists():
        return print("얼굴 모델이 없어 건너뜀")
    if video.stem not in Q.G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    begin, track = time.perf_counter(), json.loads(path.read_text(encoding="utf-8"))
    lines = [c for c in track["cues"] if c["cueType"] == "dialogue"]
    got, planned, cuts = {"asked": 0, "tokens": 0, "errors": []}, [], 0  # planned: (줄 번호, 답, 물은 줄 번호, 물었을 때의 얼굴, 지금의 얼굴)
    spoken = [(i, c, span) for i, (c, span) in enumerate(zip(lines, shown(lines))) if not c.get("song")]
    for c in lines:
        c.pop("near", None)
    inside = lambda v: round(min(1.0, max(0.0, v)), 3)  # noqa: E731
    with Q.G.sound_file(video) as sound, ThreadPoolExecutor(1) as back:  # 요청은 뒤에서 하나씩, 화면은 앞에서 계속 읽는다
        rest, ask, last, waiting = Q.rest(), M.sender(Q.G.read_key(), got), None, deque()

        def body(photo, c: dict) -> dict:  # 막혀서 묻지 않을 때는 부르지 않는다. 화면을 PNG로 묶는 데 CPU가 많이 든다
            return who(T.png([photo]), Q._clip(sound, max(0, c["startMs"] - 200), min(c["endMs"] + 200, c["startMs"] + 4000)), c["text"])

        def one(photo, c: dict) -> dict | None:
            time.sleep(max(0.0, rest - (time.perf_counter() - begin)))  # 앞 단계가 쓴 1분 한도가 비워질 때까지
            if time.perf_counter() - begin > STOP:
                got["errors"].append("시간이 다 되어 나머지는 묻지 않음")
                return None
            if got["asked"] >= MOST:
                got["errors"].append(f"{MOST}번을 물어 나머지는 묻지 않음")
                return None
            return ask(M.Later([(photo, c)], body))[0]

        for (i, c, _), (photo, now, every, cut, small) in zip(spoken, watch(video, [span for *_, span in spoken], finder())):
            if every:
                c["near"] = {"faces": [[inside(v) for v in b] for b in every]}
            if c.get("turn"):
                last = None  # 말하는 사람이 바뀌면 앞의 답을 쓰지 않는다
            if time.perf_counter() - begin > STOP:
                got["errors"].append("시간이 다 되어 나머지는 묻지 않음")
                break
            if cut:
                cuts += 1  # 어느 장면의 사람이 말하는지 알 수 없다
            elif photo is not None and now and not (Q.A.ON and len(now) > 1):  # 얼굴이 없으면 묻지 않는다
                if not (last and same_view(last[2], now, last[3], small)):
                    while len(waiting) >= AHEAD:
                        waiting.popleft().result()
                    job = back.submit(one, photo, c)
                    waiting.append(job)
                    last = (job, i, now, small)
                planned.append((i, last[0], last[1], last[2], now))
    source = [None] * len(lines)
    count = again = 0
    for i, job, asked, before, now in planned:
        source[i], again = asked, again + (i != asked)
        if at := speaker(job.result(), before):
            x, y = at if i == asked else ((now[0][0] + now[0][2]) / 2, (now[0][1] + now[0][3]) / 2)  # 다시 쓰는 것은 얼굴이 하나인 줄뿐이다
            lines[i]["near"] |= {"x": inside(x), "y": inside(y)}
            count += 1
    count -= doubt(lines, source)
    temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
    temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)
    print(f"대사 {len(spoken)}줄 중 {count}줄에 말하는 사람의 자리. 요청 {got['asked']}번, 앞의 답을 쓴 줄 {again}, 장면이 바뀌어 묻지 않은 줄 {cuts}, 토큰 {got['tokens']}, {time.perf_counter() - begin:.0f}초")
    for e in dict.fromkeys(got["errors"]):
        print("  실패", got["errors"].count(e), e)


if __name__ == "__main__":
    get() if sys.argv[1:] == ["--get"] else main()
