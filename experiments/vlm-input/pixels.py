"""사용자가 정한 칸의 그림이 정한 만큼 바뀌면 알린다. 무엇이 그려진 칸인지는 모르므로 어느 게임·방송에나 쓴다.

바뀐 정도는 "바로 앞 프레임"이 아니라 "마지막으로 알렸을 때의 그림"과 견준다. 그래야 조금씩 닳는 막대도 쌓여서 잡힌다.
"""

import cv2
import numpy as np

from common import cut, event

WIDE = 96  # 칸을 이 너비까지 줄여 본다. 영상 압축으로 자글거리는 것이 뭉개진다
FAR = 32  # 색이 이만큼(0~255) 넘게 달라져야 바뀐 픽셀로 센다
TWICE = 2  # 이만큼 이어서 바뀌어 있어야 믿는다. 한 프레임만 번쩍인 것은 뺀다
REST = 1.0  # 한 번 알린 뒤 쉬는 시간(초). 배경이 비치는 칸이 프레임을 다 차지하지 않게 한다


def small(image, box):
    part = cut(image, box)[0]
    high, wide = part.shape[:2]
    shrink = min(1.0, WIDE / max(high, wide))
    size = max(1, round(wide * shrink)), max(1, round(high * shrink))
    return cv2.resize(part, size, interpolation=cv2.INTER_AREA).astype(np.int16)


class Pixels:
    """bars.Bars 자리에 그대로 들어간다. 체력과 버프는 모르므로 None이다."""

    def __init__(self, places):
        self.state = {"health": None, "boost": None}
        self.places = [{**p, "old": None, "since": None, "count": 0, "told": -REST} for p in places]
        self.now = {p["name"]: 0 for p in places}  # 지금 바뀐 정도(%). 화면에 보여 주어 기준을 맞추게 한다

    def feed(self, t, image):
        events = []
        for p in self.places:
            new = small(image, p["box"])
            if p["old"] is None or p["old"].shape != new.shape:  # 공유한 창의 크기가 바뀌었다
                p.update(old=new, count=0)
                self.now[p["name"]] = 0
                continue
            changed = float((np.abs(new - p["old"]).max(2) > FAR).mean() * 100)
            self.now[p["name"]] = round(changed)
            if changed < p["percent"]:
                p["count"] = 0
                continue
            p["count"] += 1
            if p["count"] == 1:
                p["since"] = t
            if p["count"] < TWICE or t - p["told"] < REST:
                continue
            what = f"{p['name']} 칸의 그림이 {changed:.0f}% 바뀜"
            events.append(event(p["since"], t, "pixel", what, name=p["name"], percent=round(changed)))
            p.update(old=new, count=0, told=t)
        return events
