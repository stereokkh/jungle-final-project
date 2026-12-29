"""영상을 읽는 함수와, 부분들이 주고받는 모양."""

from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
MODELS = EXPERIMENTS / "yolo-world" / "models"
PUBG = HERE / "pubg"
LOOK = 10  # 1초에 보는 장수. 물건과 막대는 이 간격으로 살핀다


def frames(video, fps=LOOK, start=0.0, seconds=None):
    """(시각, BGR 1920x1080 등 원본 크기 이미지)를 1초에 fps장씩 준다."""
    import cv2

    source = cv2.VideoCapture(str(video))
    if not source.isOpened():
        raise SystemExit(f"영상을 열지 못했습니다: {video}")
    rate = source.get(cv2.CAP_PROP_FPS)
    at = round(start * rate)
    source.set(cv2.CAP_PROP_POS_FRAMES, at)
    want, last = start, float("inf") if seconds is None else start + seconds
    while source.grab():
        t = at / rate
        at += 1
        if t >= last:
            break
        if t + 1e-6 < want:
            continue
        want += 1 / fps
        ok, image = source.retrieve()
        if ok:
            yield round(t, 3), image
    source.release()


def event(t, frame_t, kind, what, **detail):
    """프레임을 더 넣을 이유 하나.

    t: 일이 시작된 시각, frame_t: VLM에 보여 줄 프레임의 시각(이미 본 프레임이어야 한다),
    kind: object | health | boost, what: 한국어 한 줄 설명
    """
    return {"t": round(t, 2), "frame_t": round(frame_t, 3), "kind": kind, "what": what, "detail": detail}
