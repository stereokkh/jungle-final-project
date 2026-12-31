"""분석이 본 그림을 그 시각 그대로 영상으로 남긴다. live.py --record가 켠다.

표준 입력으로 그림(J, 시각, JPEG)을 받아 video.mkv에 적는다. 내용이 비었으면 앞 그림이 그대로 떠 있는 것이다.
다른 프로세스로 나눈 까닭: 압축이 밀리거나 실패해도 분석은 그대로 돌아야 한다.
"""

import os
import sys
import threading
from collections import deque
from fractions import Fraction
from pathlib import Path

from listen import HEAD, messages

WAITING = 50  # 이보다 많이 밀리면 그림을 빼고 간다. 시각은 저마다 적혀 있어 어긋나지 않는다


class Film:
    """live.py 쪽. 그림을 넘기는 일이 분석을 막지 않게 따로 돈다."""

    def __init__(self, run):
        self.run, self.line, self.turn = run, deque(), threading.Condition()
        self.last, self.lost, self.ended = None, 0, False
        self.thread = threading.Thread(target=self.send, daemon=True)
        self.thread.start()

    def show(self, t, jpeg):
        with self.turn:
            if len(self.line) >= WAITING:
                self.lost += 1
                return
            self.line.append((t, b"" if jpeg is self.last else jpeg))
            self.last = jpeg
            self.turn.notify()

    def send(self):
        while True:
            with self.turn:
                while not self.line and not self.ended:
                    self.turn.wait()
                if not self.line:
                    break
                t, body = self.line.popleft()
            try:
                self.run.stdin.write(HEAD.pack(b"J", t, len(body)) + body)
                self.run.stdin.flush()
            except OSError:
                return

    def close(self, wait=15):
        """남은 그림까지 적고 끝낸다."""
        with self.turn:
            self.ended = True
            self.turn.notify()
        self.thread.join(wait)
        try:
            self.run.stdin.close()
        except OSError:
            pass


def fitted(image, size):
    """공유한 창의 크기가 바뀌어도 처음 크기 안에 비율대로 넣는다."""
    import cv2
    import numpy as np

    wide, high = size
    if image.shape[1::-1] == size:
        return image
    scale = min(wide / image.shape[1], high / image.shape[0])
    w, h = max(1, round(image.shape[1] * scale)), max(1, round(image.shape[0] * scale))
    out = np.zeros((high, wide, 3), np.uint8)
    left, top = (wide - w) // 2, (high - h) // 2
    out[top:top + h, left:left + w] = cv2.resize(image, (w, h), interpolation=cv2.INTER_AREA)
    return out


def write(source, out):
    import av
    import cv2
    import numpy as np

    box, stream, image, before = None, None, None, -1
    for _, t, body in source:
        if body:
            new = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
            image = image if new is None else new
        if image is None:
            continue
        if box is None:
            size = image.shape[1] // 2 * 2, image.shape[0] // 2 * 2  # 압축은 짝수 크기만 된다
            box = av.open(str(out), "w", format="matroska")
            # 1초마다 온전한 그림을 두어야 끌어서 넘길 때 바로 따라온다
            stream = box.add_stream("libx264", rate=10, options={"preset": "veryfast", "crf": "26", "bf": "0", "g": "10", "threads": "2"})
            one = stream.codec_context
            one.width, one.height, one.pix_fmt, one.time_base = *size, "yuv420p", Fraction(1, 1000)
            t = 0.0
        pts = max(before + 1, round(t * 1000))
        frame = av.VideoFrame.from_ndarray(fitted(image, size), "bgr24")
        frame.pts, frame.time_base, before = pts, Fraction(1, 1000), pts
        box.mux(stream.encode(frame))
    if box:
        box.mux(stream.encode(None))
        box.close()


if __name__ == "__main__":
    if os.name == "nt":  # 분석보다 뒤로 미룬다
        import ctypes

        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    write(messages(), Path(sys.argv[1]))
