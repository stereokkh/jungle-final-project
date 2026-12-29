"""화면 아래의 체력바와 버프바를 색으로 읽고, 닳거나 움직일 때 알린다. 모델은 쓰지 않는다.

사용법: ../yolo-world/.venv/Scripts/python bars.py 영상 [--start 0] [--seconds 30]
"""

import argparse
import json

import cv2
import numpy as np

import common

PLACE = json.loads((common.PUBG / "bars.json").read_text(encoding="utf-8"))
WIDTH, HEIGHT = PLACE["size"]
LEFT, TOP, RIGHT, BOTTOM = PLACE["crop"]  # 읽을 때는 이만큼만 잘라 쓴다
X0, X1 = (x - LEFT for x in PLACE["health"]["x"])
INSIDE = slice(*(y - TOP for y in PLACE["health"]["inside_y"]))
LINES = [y - TOP for y in PLACE["health"]["outline_y"]]
OUTSIDE = [slice(a - TOP, b - TOP) for a, b in PLACE["health"]["outside_y"]]
STRIP = slice(*(y - TOP for y in PLACE["boost"]["y"]))
PARTS = [((a - LEFT, b - LEFT), value) for (a, b), value in ((p["x"], p["value"]) for p in PLACE["boost"]["parts"])]
LEVELS = [value[1] for _, value in PARTS[:-1]]
EDGES = np.cumsum([0] + [b - a for (a, b), _ in PARTS]), [0.0] + LEVELS + [1.0]
ITEMS = PLACE["boost"]["items"]

GAP = 0.35    # 앞에 읽은 값과 이만큼(초) 넘게 떨어지면 이어진 것으로 보지 않는다
HIT = 0.03    # 한 번에 이만큼 넘게 줄면 맞은 것, 그보다 작으면 조금씩 닳는 것
DRAIN = 2.5   # 조금씩 닳는 것이 이 시간(초) 안에 이어지면 한 번으로 친다
SAME = 0.5    # 앞 장면과 닮은 정도가 이보다 낮으면 장면이 바뀐 것으로 본다
STAY = 1.0    # 버프가 칸 경계 아래로 이만큼(초) 머물러야 떨어진 것. 막대가 잠깐 가려질 때가 있다


def cut_out(image):
    """막대 둘레만 1080p 크기로 잘라 낸다."""
    scale = image.shape[0] / HEIGHT
    if image.shape[:2] == (HEIGHT, WIDTH):
        return image[TOP:BOTTOM, LEFT:RIGHT]
    x = image.shape[1] / 2 + (LEFT - WIDTH / 2) * scale
    move = np.float32([[scale, 0, x + (scale - 1) / 2], [0, scale, TOP * scale + (scale - 1) / 2]])
    return cv2.warpAffine(image, move, (RIGHT - LEFT, BOTTOM - TOP), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)


def read_health(crop):
    """(체력 0~1 또는 None, 칸마다 '빈 칸보다 얼마나 밝은지')"""
    part = crop[:, X0:X1].astype(np.float32)
    gray = part.mean(2)
    colour = np.median(part[INSIDE], axis=0)
    inside = colour.mean(1)
    outside = (gray[OUTSIDE[0]].mean(0) + gray[OUTSIDE[1]].mean(0)) / 2
    over = inside - (0.47 * outside + 6)  # 잃은 칸은 뒤 배경이 이만큼 어둡게 비친다

    # 막대가 있으면 위아래 테두리가 안팎보다 밝다. 확대·흐림·검은 화면에는 이 줄이 없다
    top, bottom = LINES
    up = gray[top] - np.maximum(gray[OUTSIDE[0]].mean(0), gray[top + 3 : top + 6].mean(0))
    down = gray[bottom] - np.maximum(gray[OUTSIDE[1]].mean(0), gray[bottom - 5 : bottom - 2].mean(0))
    line = ((up > 5).astype(float) + (down > 5)) / 2
    # 눈밭처럼 밝은 배경에서는 테두리가 묻힌다. 대신 뿌연 판이 배경을 어둡게 만든 정도로 안다
    line[(outside > 170) & (np.abs(inside - (0.354 * outside + 77)) < 15)] = 1

    blue, green, red = first = np.median(colour[4:12], axis=0)
    white = min(first) > 235
    pink = red > 200 and green > 50 and red - green > 40 and abs(green - blue) < 45
    if white or pink:
        around = (part[OUTSIDE[0]].mean(0) + part[OUTSIDE[1]].mean(0)) / 2
        other = np.abs(colour - first).max(1) > (14 if white else 22)
        other[:4] = False  # 왼쪽 끝은 바깥 색이 번진다
        ends = np.flatnonzero(np.convolve(other, np.ones(4), "valid") >= 3)
        end = int(ends[0] + np.argmax(other[ends[0] :])) if len(ends) else len(other)
        apart = np.count_nonzero(np.abs(colour - around).max(1)[:end] > 12) / max(end, 1)
        # 남은 자리는 테두리가 있거나, 어두운 빈 칸이거나, 방금 잃어 아직 밝은 칸이어야 한다
        rest = ((line > 0) | (outside - inside > 20) | (over > 60))[end + 2 :]
        if end >= 4 and apart > 0.6 and (len(rest) < 10 or rest.mean() > 0.6):
            value = end / len(other)
            if white and value < 0.7:  # 이만큼 적으면 분홍이어야 한다. 흰 것은 다 잃은 자리의 자국
                return None, over
            return (1.0 if value > 0.99 else round(value, 3)), over
        return None, over
    if line.mean() < 0.5:
        return None, over
    # 가득 찬 막대는 흰색이 아니라 뿌연 판이다. 뿌옇지 않으면 다 잃은 것
    edge = np.median(np.concatenate([up, down]))
    if over.mean() > 0.6 * edge and np.percentile(over, 5) > 0.2 * edge:
        return 1.0, over
    return (0.0 if edge > 20 else None), over


def read_boost(crop):
    """버프 0~1. 막대가 없으면 None"""
    strip = crop[STRIP].astype(np.float32).mean(0)
    gray = strip.mean(1)
    # 버프가 있으면 마지막 칸은 늘 흰색(또는 가득 차 주황)이고, 그 둘레는 어둡다
    a, b = PARTS[-1][0]
    last = strip[a + 4 : b - 4]
    peak = np.percentile(gray[a + 4 : b - 4], 90)
    orange = last[:, 2] - last[:, 0] > 0.5 * last[:, 2]
    white = (last.mean(1) > 0.9 * peak) & (last.max(1) - last.min(1) < 0.35 * peak)
    around = [gray[a - 4 : a].min(), gray[b + 3 : b + 9].mean()]
    around += [crop[rows, a:b].mean() for rows in (slice(STRIP.start - 5, STRIP.start - 3), slice(STRIP.stop + 2, STRIP.stop + 4))]
    if peak < 20 or (orange | white).mean() < 0.85 or max(around) > 0.87 * peak:
        return None
    # 노란 옷이 비친 빈 칸도 누렇게 보이므로, 파란색이 아주 적을 때만 찬 칸으로 본다
    full = strip[:, 2] - strip[:, 0] > 0.5 * strip[:, 2]
    full = np.concatenate([full[a:b] for (a, b), _ in PARTS])
    # 왼쪽은 차 있고 오른쪽은 비어 있게 나누는 자리. 막대를 가린 얼룩 몇 칸에 흔들리지 않는다
    end = int(np.argmax(np.concatenate([[0], np.cumsum(np.where(full, 1, -1))])))
    return round(float(np.interp(end, *EDGES)), 3)


def small_picture(image):
    step = max(1, image.shape[0] // 68)
    return cv2.resize(image[::step, ::step], (60, 34), interpolation=cv2.INTER_AREA).astype(np.float32).mean(2)


def alike(a, b):
    """두 작은 화면이 닮은 정도(-1~1). 전체가 밝아지거나 붉어지는 것에는 덜 흔들린다."""
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-6))


def lost(new, old, over, before):
    """방금 맞은 흔적이 있는지. 맞으면 잃은 만큼만 잠깐 밝게 남고, 편집으로 바뀐 장면에는 그 자국이 없다."""
    a, b = round(new * len(over)), round(old * len(over))
    mark, rest = over[a + 2 : b - 1], slice(b + 4, None)
    if not len(mark) or mark.mean() < 25 or (mark > 12).mean() < 0.9:
        return False
    if len(over[rest]) < 6:
        return True
    # 자국은 앞의 체력에서 딱 끝나야 한다. 회복 중이라 원래 밝던 자리는 앞과 같으면 된다
    return over[rest].mean() < 0.6 * mark.mean() or abs(over[rest] - before[rest]).mean() < 20


class Bars:
    def __init__(self):
        self.state = {"health": None, "boost": None}
        self.small = None
        self.last = None     # 바로 앞에 읽은 체력 (t, 값, 밝기)
        self.zero = []       # 0으로 보인 프레임들 (t, 밝기)
        self.top = None      # 조금씩 닳기 시작하기 전의 체력
        self.drained = -99.0
        self.boost = None    # 자리 잡은 버프 값
        self.level = 0       # 그 값이 넘어선 칸 경계의 수
        self.below = None    # 칸 경계 아래로 처음 보인 때
        self.recent = []     # 요즘 읽은 버프 (t, 값, 앞 장면과 닮은 정도)

    def feed(self, t, image):
        return self.look(t, cut_out(image), small_picture(image))

    def look(self, t, crop, small):
        same = 1.0 if self.small is None else alike(self.small, small)
        self.small = small
        health, over = read_health(crop)
        boost = read_boost(crop)
        if boost is None and health is not None:
            boost = 0.0  # 버프바는 버프가 있을 때만 그려진다
        events, health, cut = self.feel_health(t, health, over, same)
        events += self.feel_boost(t, boost, -1.0 if cut else same)
        if boost == 0 and self.boost:
            boost = None  # 남아 있던 버프가 갑자기 사라질 수는 없다. 잠깐 못 읽은 것
        self.state = {"health": health, "boost": boost}
        return events

    def feel_health(self, t, health, over, same):
        """(알릴 일, 믿을 수 있는 체력, 체력이 다른 장면 것으로 튀었는지)"""
        if health is None:
            return [], None, False
        if health == 0:
            # 가득 찬 막대가 한 프레임만 까맣게 깜빡일 때가 있어 세 번은 봐야 믿는다
            self.zero.append((t, over))
            if len(self.zero) < 3:
                return [], None, False
            if len(self.zero) == 3:
                t, over = self.zero[0]
        else:
            self.zero = []
        last, self.last = self.last, (t, health, over)
        if last is None or t - last[0] > GAP:
            self.top = health
            return [], health, False
        old = last[1]
        if health > old - 0.004:
            if health > old + 0.004:
                self.top = health
            return [], health, health > old + HIT
        if old - health > HIT:
            self.top = health
            if not lost(health, old, over, last[2]):
                return [], health, True
            return [self.drop(t, old, health)], health, False
        if same < SAME:
            self.top = health
            return [], health, False
        again = t - self.drained <= DRAIN
        if not again and self.top - health < 0.02:
            return [], health, False
        self.drained = t
        top, self.top = self.top, health
        return [] if again else [self.drop(t, top, health)], health, False

    def drop(self, t, old, new):
        what = f"체력이 약 {old * 100:.0f}%에서 {new * 100:.0f}%로 줄어듦"
        return common.event(t, t, "health", what, before=old, after=new)

    def feel_boost(self, t, boost, same):
        if boost is None:
            return []
        if self.recent and t - self.recent[-1][0] > GAP:
            self.boost, self.below, self.recent = None, None, []
        self.recent = (self.recent + [(t, boost, same)])[-5:]
        three = self.recent[-3:]
        values = [value for _, value, _ in three]
        if len(three) < 3 or max(values) - min(values) > 0.03:
            return []
        old, new = self.boost, sorted(values)[1]
        self.boost = new
        if old is None:
            self.level = sum(new > level + 0.002 for level in LEVELS)
            return []
        start = next(at for at, value, _ in self.recent if abs(value - new) <= 0.03)
        if new == 0 and 0 < old <= 0.02:
            self.level, self.below = 0, None
            return [common.event(start, start, "boost", "버프가 다 떨어짐", before=old, after=0.0)]
        if abs(new - old) <= 0.04:
            if not self.level or new > LEVELS[self.level - 1] + 0.001:
                self.below = None
                return []
            self.below = self.below or (t, old)
            if t - self.below[0] < STAY:
                return []
            (at, old), self.below = self.below, None
            self.level -= 1
            what = f"버프가 {LEVELS[self.level] * 100:.0f}% 아래로 떨어짐"
            return [common.event(at, at, "boost", what, before=old, after=new)]
        self.level, self.below = sum(new > level + 0.002 for level in LEVELS), None
        still = min(value for _, _, value in self.recent)
        # 약마다 차는 양이 정해져 있다. 그 양이 아니거나 장면이 바뀌었으면 다른 판의 막대다
        item = new > 0.97 or min(abs(new - old - amount) for amount in ITEMS) < 0.04
        if new - old < 0.08 or not item or still < SAME:
            return []
        what = f"약이나 음료를 써서 버프가 약 {old * 100:.0f}%에서 {new * 100:.0f}%로 참"
        return [common.event(start, start, "boost", what, before=old, after=new)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("video")
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--seconds", type=float)
    args = parser.parse_args()
    bars = Bars()
    for t, image in common.frames(args.video, start=args.start, seconds=args.seconds):
        for event in bars.feed(t, image):
            print(event["t"], event["what"], flush=True)
