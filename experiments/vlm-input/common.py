"""영상을 읽는 함수와, 부분들이 주고받는 모양."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPERIMENTS = Path(os.environ.get("EXPERIMENTS", HERE.parent))  # 모델과 파이썬 환경이 다른 작업 폴더에 있으면 그곳을 적는다
MODELS = EXPERIMENTS / "yolo-world" / "models"
PUBG = HERE / "pubg"
DATA = Path(os.environ.get("DATA", HERE))  # 결과와 올린 영상, 탐지 범위 설정을 두는 곳
LOOK = 10  # 1초에 보는 장수. 물건과 픽셀 변화는 이 간격으로 살핀다
HOLD = 1.0  # 그림이 이만큼(초) 넘게 비면 마지막 그림이 멈춰 있는 것으로 본다


def python(*folder):
    """실험 폴더의 파이썬. 한 파이썬에 모두 설치한 곳(start.py가 만든 .venv, 리눅스의 도커)에서는 지금 도는 것을 쓴다."""
    if os.name != "nt" or Path(sys.prefix) == HERE / ".venv":
        return Path(sys.executable)
    return EXPERIMENTS.joinpath(*folder, ".venv", "Scripts", "python.exe")


def upright(frame):
    """PyAV 프레임을 회전 표시대로 돌려 BGR 이미지로 준다."""
    import numpy as np

    return np.ascontiguousarray(np.rot90(frame.to_ndarray(format="bgr24"), round(frame.rotation / 90) % 4))


def measure(video):
    """(길이(초), (가로, 세로))"""
    import av

    with av.open(str(video)) as box:
        begin, size = (box.start_time or 0) / av.time_base, None
        if box.streams.video:
            for frame in box.decode(video=0):
                size = upright(frame).shape[1::-1]
                break
        if size is None:
            raise SystemExit("화면을 읽을 수 없는 파일입니다. 깨졌거나 영상이 아닙니다.")
        if box.duration and box.duration > 0:
            return box.duration / av.time_base, size
    with av.open(str(video)) as box:  # 브라우저로 녹화한 webm에는 길이가 없어서 끝까지 훑는다
        ends = [float((p.pts + (p.duration or 0)) * p.time_base) for p in box.demux() if p.pts is not None]
    return max(ends) - begin, size


def frames(video, fps=LOOK, start=0.0, seconds=None):
    """(시각, BGR 원본 크기 이미지)를 1초에 fps장씩 준다.

    시각은 파일에 적힌 것을 쓴다. 장수로 세면 간격이 고르지 않은 영상에서 말·글자와 어긋난다.
    그림이 HOLD초 넘게 비면 마지막 그림을 되풀이한다. 그래야 그동안에도 15초마다 묶음을 자른다.
    """
    import av

    last = float("inf") if seconds is None else start + seconds
    end = min(last, measure(video)[0])  # 적힌 길이가 실제보다 짧은 파일도 있어, 그림은 last까지 읽는다
    with av.open(str(video)) as box:
        stream = box.streams.video[0]
        stream.codec_context.thread_type = "AUTO"
        begin = (box.start_time or 0) / av.time_base
        if start:
            box.seek(int((start + begin) * av.time_base))
        want, before = start, None

        def fill(until):
            nonlocal want
            image = upright(before)
            while want < until - 1e-6:
                yield round(want, 3), image
                want += 1 / fps

        for frame in box.decode(stream):
            if frame.time is None:
                continue
            t = frame.time - begin
            if t >= last:
                break
            if before is not None and t - want > HOLD:
                yield from fill(t)
            before = frame
            if t + 1e-6 < want:
                continue
            want = start + (int((t - start) * fps + 1e-3) + 1) / fps
            yield round(t, 3), upright(frame)
        if before is not None and end - want > HOLD:
            yield from fill(end)


def cut(image, box):
    """화면을 1로 본 비율로 적힌 칸을 잘라 (그림, (왼쪽, 위) 픽셀)로 준다. 아무리 얇아도 한 픽셀은 남긴다."""
    high, wide = image.shape[:2]
    left, top = min(round(box[0] * wide), wide - 1), min(round(box[1] * high), high - 1)
    return image[top:max(top + 1, round(box[3] * high)), left:max(left + 1, round(box[2] * wide))], (left, top)


def group_areas(shots, step, length):
    """[(시각, 줄 목록)]을 칸마다 따로 시간표로 만든 뒤 합친다. 같은 시각이면 먼저 추가한 칸이 앞에 온다. 칸이 없는 줄은 그대로 묶는다."""
    if (folder := str(EXPERIMENTS / "screen-text")) not in sys.path:
        sys.path.append(folder)
    from screen_text import group

    names = {one.get("area"): one.get("order", 0) for _, lines in shots for one in lines}
    rows = []
    for name, order in names.items():
        found = group([(t, [x for x in lines if x.get("area") == name]) for t, lines in shots], step, length)
        rows += found if name is None else [{**r, "area": name, "order": order} for r in found]
    return sorted(rows, key=lambda r: (r["start"], r.get("order", 0), r["box"][1]))


PACE = 5  # 해설을 1초에 읽는 글자 수
HEARD = "말과 소리만 들어도 알 수 있는 내용이라 뺐습니다."


def lines(answer):
    """답 하나에 든 해설들 [{"at": 말하려는 시각 또는 None, "text", "heard": 소리만으로 알 수 있어 뺄 것인가}]. 해설이 하나뿐이던 때의 답도 읽는다."""
    if answer.get("lines") is not None:
        return answer["lines"]
    text = answer.get("say") or answer.get("text")
    return [{"at": None, "text": text, "heard": False}] if text else []


def save(file, what):
    part = file.with_name(file.name + ".part")
    part.write_text(json.dumps(what, ensure_ascii=False, indent=1), encoding="utf-8")
    for left in reversed(range(20)):
        try:
            return part.replace(file)
        except PermissionError:  # 마침 다른 곳에서 읽는 중이면 윈도우가 바꿔 주지 않는다
            if not left:
                raise
            time.sleep(0.05)


def kill(run):
    """그 아래 프로그램까지 끝낸다."""
    if run.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(run.pid)], capture_output=True)
        else:
            import psutil

            try:
                tree = [*psutil.Process(run.pid).children(recursive=True), psutil.Process(run.pid)]
            except psutil.NoSuchProcess:
                return
            for one in tree:
                try:
                    one.kill()
                except psutil.NoSuchProcess:
                    pass


def event(t, frame_t, kind, what, **detail):
    """프레임을 더 넣을 이유 하나.

    t: 일이 시작된 시각, frame_t: VLM에 보여 줄 프레임의 시각(이미 본 프레임이어야 한다),
    kind: object | pixel, what: 한국어 한 줄 설명
    """
    return {"t": round(t, 2), "frame_t": round(frame_t, 3), "kind": kind, "what": what, "detail": detail}
