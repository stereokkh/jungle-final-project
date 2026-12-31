"""물건을 찾아 새로 나타난 것만 알린다. 이름을 주지 않는 YOLOE가 찾고, 0.5초 넘게 보였는지는 Rule이 정한다."""

import json
import os
import math
import types
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch
from ultralytics import YOLOE

from common import LOOK, MODELS, PUBG, cut as cut_out, event

DEVICE = os.environ.get("DEVICE", "cuda")  # 그래픽카드가 없는 컴퓨터는 start.py가 cpu로 바꿔 준다
LOW = 0.1  # 이보다 낮은 점수는 버린다


def inside(box, area):
    """box가 area 안에 들어 있는 비율."""
    wide = min(box[2], area[2]) - max(box[0], area[0])
    high = min(box[3], area[3]) - max(box[1], area[1])
    size = (box[2] - box[0]) * (box[3] - box[1])
    return max(0, wide) * max(0, high) / size if size > 0 else 1.0


class Rule:
    """찾은 것 목록만 보고 사건을 만든다. 모델도 그림도 쓰지 않는다. box는 화면을 1로 본 비율이다."""

    def __init__(self, setting):
        self.setting, self.pace = setting, LOOK  # pace는 1초에 실제로 본 장수. 라이브에서 밀리면 줄어든다
        self.things = []  # 지금 장면에 나타난 것들. 추적 번호가 바뀌어도 같은 것이면 하나로 잇는다

    def kind(self, one):
        """차가 한 프레임에서 배로 불리기도 해서, 같은 것인지는 묶음보다 넓게 본다. 나와 남은 섞지 않는다."""
        return "나" if one.get("me") else self.setting["groups"][one["group"]].get("kind", one["group"])

    def feed(self, t, found, cut=False):
        """(남긴 것, 새로 나타난 것)을 돌려준다. 남긴 것에는 내 캐릭터인지 "me"가 적힌다."""
        if cut:
            self.things = []  # 장면이 바뀌면 앞 장면에서 본 것은 모두 끝난 것이다
        self.things = [x for x in self.things if t - x["last"] <= self.setting["again"]]
        found = self.clean(found)
        taken, new = set(), []
        for one in found:
            thing = next((x for x in self.things if self.key(one) in x["keys"]), None)
            if not thing:
                new.append(one)
            elif id(thing) not in taken:
                self.add(thing, t, one)
                taken.add(id(thing))
        for one in new:
            near = [x for x in self.things if id(x) not in taken and self.same(x, one)]
            thing = min(near, key=lambda x: far(x["box"], one["box"]), default=None)
            if not thing:
                thing = {"keys": set(), "kind": self.kind(one), "start": t, "seen": [], "fired": False}
                self.things.append(thing)
            self.add(thing, t, one)
            taken.add(id(thing))
        fresh = [x for x in (self.ready(x, t) for x in self.things) if x]
        return found, fresh

    def key(self, one):
        """추적기는 종류를 가리지 않아 사람 번호가 차로 옮겨 가기도 한다. 그래서 번호와 종류를 함께 본다."""
        return one["id"], self.kind(one)

    def clean(self, found):
        """화면 표시와 손에 든 총을 빼고, 내 캐릭터에 "me"를 적는다.

        3인칭 게임이라 아래 가운데에 크게 걸친 것은 내 몸이거나 조준한 총이다.
        """
        me, known, left = self.setting["me"], set(), []
        for thing in self.things:
            if thing["fired"]:
                known |= thing["keys"]
        for one in found:
            x1, y1, x2, y2 = box = one["box"]
            wide, high = (x2 - x1) * 16 / 9, y2 - y1
            person = one["group"] == "사람"
            start, stop = me["center"] if person else me["gun"]
            middle = start <= (x1 + x2) / 2 <= stop
            low = y2 >= me["bottom"] and high >= me["height"] or y2 >= me["edge"]
            one["me"] = person and middle and low
            tall = high >= me["scope"] or low and wide < high or y2 >= me["edge"] and wide < me["wide"]
            gun = middle and tall or high >= 0.97  # 위아래로 꽉 찬 것은 대개 벽이나 건물이다
            if any(inside(box, x) > 0.7 for x in self.setting["hud"]):
                continue
            if person or not gun or self.key(one) in known:  # 이미 알린 차는 가운데로 와도 총이 아니다
                left.append(one)
        mine = [x for x in left if x["me"]]
        if not mine:  # 벽에 붙으면 카메라가 밀려 내 몸이 가운데를 벗어난다
            mine = [
                x
                for x in left
                if x["group"] == "사람" and x["box"][3] >= me["edge"] and x["box"][3] - x["box"][1] >= me["close"]
            ]
        if mine:
            body = max(mine, key=lambda x: (x["box"][3] >= me["edge"], x["score"]))["box"]
            for one in left:  # 나는 한 명이다. 가방이나 팔이 따로 잡힌 것은 내 몸과 겹친다
                one["me"] = one["group"] == "사람" and (
                    one["box"] == body or one["me"] and (one["box"][3] >= me["edge"] or far(one["box"], body) < 0.15)
                )
        return left

    def add(self, thing, t, one):
        x1, y1, x2, y2 = one["box"]
        good = one["score"] * ((x2 - x1) * (y2 - y1)) ** 0.25  # 또렷하고 크게 보일수록 좋은 프레임
        thing["keys"].add(self.key(one))
        thing["last"], thing["box"] = t, one["box"]
        near = [x for x in thing["seen"] if t - x["t"] <= self.setting["seen"] + 0.05]
        thing["seen"] = [*near, {**one, "t": t, "good": good}]

    def same(self, thing, one):
        """추적 번호는 다르지만 조금 전 그 자리에 있던 것인가."""
        a, b = thing["box"], one["box"]
        size = max(a[2] - a[0], b[2] - b[0], (a[3] - a[1]) * 9 / 16, (b[3] - b[1]) * 9 / 16)
        return thing["kind"] == self.kind(one) and far(a, b) <= 0.6 * size + 0.03

    def ready(self, thing, t):
        """방금 0.5초를 채운 것이면 가장 잘 보인 순간을 돌려준다."""
        rule, seen = self.setting, thing["seen"]
        if thing["fired"] or thing["last"] != t or t - thing["start"] < rule["seen"] - 1e-6:
            return None
        if thing["kind"] == "나" or len(seen) < rule["seen"] * self.pace * 0.5:
            return None  # 나 자신이거나, 절반도 안 잡혀서 아직 믿을 수 없다
        votes = defaultdict(float)
        for x in seen:
            votes[x["group"]] += x["score"]
        group = max(votes, key=votes.get)
        if sum(x["score"] for x in seen) / len(seen) < rule["groups"][group]["score"]:
            return None
        thing["fired"] = True
        best = max((x for x in seen if x["group"] == group), key=lambda x: x["good"])
        return {"start": thing["start"], "group": group, "best": best}


def far(a, b):
    """두 상자 가운데 사이의 거리. 화면 너비가 1이다."""
    return math.hypot((a[0] + a[2] - b[0] - b[2]) / 2, (a[1] + a[3] - b[1] - b[3]) / 2 * 9 / 16)


class Cut:
    """장면이 바뀌었는지 본다. 화면을 빨리 돌리면 모양만, 섬광이 터지면 색만 크게 변해서 둘 다 볼 때만 믿는다."""

    def __init__(self):
        self.last = None

    def feed(self, image):
        small = cv2.resize(image, (160, 90), interpolation=cv2.INTER_AREA)[:88]  # 맨 아래 글자 줄은 뺀다
        shape = cv2.resize(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (40, 22), interpolation=cv2.INTER_AREA).astype(float)
        shape -= shape.mean()
        lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB)
        color = cv2.calcHist([lab], [0, 1, 2], None, [8, 16, 16], [0, 256, 64, 192, 64, 192]).ravel()
        color /= max(color.sum(), 1)
        last, self.last = self.last, (shape, color)
        if last is None:
            return False
        alike = (shape * last[0]).sum() / math.sqrt((shape**2).sum() * (last[0] ** 2).sum() + 1)
        return bool(alike < 0.35 and np.abs(color - last[1]).sum() / 2 > 0.55)


def only(model, words, low):
    """모델 머리가 우리가 쓸 이름의 점수만 셈하게 한다.

    이름 4585개를 모두 셈하면 한 장에 100ms 안팎이고, 차가 "우주왕복선" 같은 이름에 밀려 사라진다.
    이름을 새로 넣는 것이 아니라 원래 있던 이름 가운데 고르는 것이라 점수 자체는 그대로다.
    """
    want = torch.tensor([k for k, v in model.names.items() if v in words], device=DEVICE)
    low = math.log(low / (1 - low))

    def forward(self, look, place, _):
        score = torch.nn.functional.linear(look.flatten(2).transpose(1, 2), self.few, self.vocab.bias[want])
        keep = score[0].amax(1) > low  # 점수가 낮은 자리는 여기서 버린다. 결과는 같고 훨씬 빠르다
        keep[:7] = True  # 남은 자리가 꼭 6개면 ultralytics가 이미 정리된 결과로 잘못 읽는다
        full = score.new_full((1, len(model.names), int(keep.sum())), float("-inf"))
        full[:, want] = score[:, keep].transpose(1, 2)
        return self.loc(place), full, keep

    for part in model.predictor.model.model.model[-1].lrpc:
        part.few = part.vocab.weight.flatten(1)[want]
        part.forward = types.MethodType(forward, part)


class Objects:
    def __init__(self, setting=PUBG / "objects.json", size=640):
        self.setting = json.loads(Path(setting).read_text(encoding="utf-8"))
        self.group = {w: g for g, v in self.setting["groups"].items() for w in v["names"]}
        self.size, self.found, self.rule, self.cut = size, [], Rule(self.setting), Cut()
        self.model = YOLOE(MODELS / "yoloe-26n-seg-pf.pt")
        self.model.to(DEVICE)
        wrong = set(self.group) - set(self.model.names.values())
        if wrong:
            raise SystemExit(f"모델이 모르는 이름입니다: {sorted(wrong)}")
        blank = np.zeros((1080, 1920, 3), np.uint8)
        self.track(blank)  # 한 번 돌려야 고칠 머리가 생긴다
        only(self.model, self.group, LOW)
        for _ in range(3):  # 처음 몇 장은 느려서 미리 돌려 둔다
            self.track(blank)
        self.before = self.top = 0
        self.changed = False  # 방금 넣은 프레임에서 장면이 바뀌었나
        self.area = self.looked = None  # 물건을 찾을 칸(화면을 1로 본 비율). None이면 화면 전체

    def track(self, image):
        return self.model.track(
            image,
            persist=True,
            tracker="fasttrack.yaml",
            imgsz=self.size,
            conf=LOW,
            agnostic_nms=True,
            verbose=False,
        )[0].boxes.cpu()

    def feed(self, t, image):
        cut = self.changed = self.cut.feed(image)
        area, moved = self.area, self.area != self.looked
        self.looked = area
        if cut or moved:  # 찾는 칸이 바뀌면 추적기가 보던 자리도 달라진다
            self.model.predictor.trackers[0].reset()
            self.before = self.top  # 추적기가 1번부터 다시 매기므로 앞 번호에 이어 붙인다
        high, wide = image.shape[:2]
        part, (left, top) = cut_out(image, area) if area else (image, (0, 0))
        boxes, found = self.track(part), []
        if boxes.id is not None:
            for box, word, score, number in zip(
                boxes.xyxyn.tolist(), boxes.cls.tolist(), boxes.conf.tolist(), boxes.id.tolist()
            ):
                word, number = self.model.names[int(word)], self.before + int(number)
                self.top = max(self.top, number)
                box = [min(max(v, 0.0), 1.0) for v in box]
                if area:  # 규칙은 화면 전체에서의 자리를 보므로 되돌린다
                    box = [(v * part.shape[1 - i % 2] + (top if i % 2 else left)) / (high if i % 2 else wide) for i, v in enumerate(box)]
                found.append({"id": number, "word": word, "group": self.group[word], "score": score, "box": box})
        found, new = self.rule.feed(t, found, cut)

        def show(one):
            x1, y1, x2, y2 = one["box"]
            box = [round(x1 * wide), round(y1 * high), round(x2 * wide), round(y2 * high)]
            one = {k: one[k] for k in ("id", "word", "group", "score", "me")}
            return {**one, "score": round(one["score"], 2), "box": box}

        self.found = [show(x) for x in found]
        events = []
        for one in new:
            best = {**show(one["best"]), "group": one["group"]}
            best.pop("me")
            events.append(event(one["start"], one["best"]["t"], "object", f"{one['group']} 나타남(틀릴 수 있음)", **best))
        return events
