"""가짜로 찾은 것만 넣어 사건 규칙을 확인한다. 모델과 그래픽카드는 쓰지 않는다.

사용법: ../yolo-world/.venv/Scripts/python -m unittest test_objects
"""

import json
import unittest

import numpy as np

from common import PUBG
from objects import Cut, Rule

SETTING = json.loads((PUBG / "objects.json").read_text(encoding="utf-8"))
FAR_MAN = [0.70, 0.40, 0.74, 0.55]
JEEP = [0.05, 0.40, 0.35, 0.75]
ME = [0.36, 0.55, 0.50, 1.0]
GUN = [0.40, 0.35, 0.60, 0.98]


def one(box, group="사람", number=1, score=0.6):
    return {"id": number, "word": "x", "group": group, "score": score, "box": list(box)}


def play(rule, scenes, start=0.0):
    """scenes는 0.1초마다 찾은 것 목록. (사건이 난 시각, 사건) 목록을 돌려준다."""
    out = []
    for n, found in enumerate(scenes):
        t = round(start + n / 10, 3)
        out += [(t, x) for x in rule.feed(t, [dict(x) for x in found])[1]]
    return out


class Events(unittest.TestCase):
    def setUp(self):
        self.rule = Rule(SETTING)

    def test_half_second(self):
        self.assertEqual(play(self.rule, [[one(FAR_MAN)]] * 5), [])  # 0.4초
        events = play(self.rule, [[one(FAR_MAN)]] * 20, 0.5)
        self.assertEqual([t for t, _ in events], [0.5])  # 계속 보여도 한 번만
        self.assertEqual(events[0][1]["start"], 0.0)

    def test_best_frame(self):
        scenes = [[one(FAR_MAN, score=0.9 if n == 3 else 0.5)] for n in range(7)]
        (_, event), = play(self.rule, scenes)
        self.assertEqual(event["best"]["t"], 0.3)

    def test_flicker_and_low_score(self):
        self.assertEqual(play(self.rule, [[one(FAR_MAN)] if n % 5 == 0 else [] for n in range(30)]), [])
        self.assertEqual(play(self.rule, [[one(FAR_MAN, score=0.2)]] * 20, 10), [])

    def test_new_number_same_place(self):
        play(self.rule, [[one(FAR_MAN, number=1)]] * 10)
        moved = [v + 0.01 for v in FAR_MAN]
        self.assertEqual(play(self.rule, [[one(moved, number=2)]] * 10, 1.5), [])
        away = [0.1, 0.4, 0.14, 0.55]
        self.assertEqual(len(play(self.rule, [[one(moved, number=2), one(away, number=3)]] * 10, 2.5)), 1)

    def test_number_broken_early(self):
        events = play(self.rule, [[one(FAR_MAN, number=n)] for n in range(8)])
        self.assertEqual([t for t, _ in events], [0.5])

    def test_come_back_later(self):
        play(self.rule, [[one(FAR_MAN)]] * 10)
        self.assertEqual(len(play(self.rule, [[one(FAR_MAN, number=2)]] * 10, 5)), 1)

    def test_vote(self):
        scenes = [[one(JEEP, "배" if n == 2 else "차", score=0.7)] for n in range(10)]
        (_, event), = play(self.rule, scenes)
        self.assertEqual((event["group"], event["best"]["group"]), ("차", "차"))

    def test_number_moves_to_other_kind(self):
        """내 번호가 차로 옮겨 가도 차 사건에 사람이 섞이지 않는다."""
        play(self.rule, [[one(ME, number=7)]] * 10)
        (_, event), = play(self.rule, [[one(JEEP, "차", number=7)]] * 10, 1.0)
        self.assertEqual((event["group"], event["start"]), ("차", 1.0))

    def test_me(self):
        for n in range(20):
            found, new = self.rule.feed(n / 10, [one(ME), one(FAR_MAN, number=2)])
            self.assertTrue(all(x["best"]["id"] == 2 for x in new))
        self.assertEqual({x["id"]: x["me"] for x in found}, {1: True, 2: False})

    def test_enemy_next_to_me(self):
        """가까이 온 적이 화면 아래쪽까지 걸쳐도 나는 한 명뿐이다."""
        enemy = [0.60, 0.35, 0.70, 0.84]
        events = play(self.rule, [[one(ME), one(enemy, number=2)]] * 10)
        self.assertEqual([x["best"]["id"] for _, x in events], [2])

    def test_hud_and_gun(self):
        icon, small_map = [0.01, 0.93, 0.03, 0.99], [0.86, 0.75, 0.97, 0.95]
        scene = [one(icon), one(small_map, "차", 2), one(GUN, "차", 3)]
        self.assertEqual(play(self.rule, [scene] * 20), [])
        self.assertEqual(self.rule.feed(3.0, scene)[0], [])

    def test_known_car_in_the_middle(self):
        """이미 알린 차가 총 자리로 와도 found에 남는다."""
        play(self.rule, [[one([0.3, 0.5, 0.55, 0.9], "차")]] * 10)
        self.assertEqual(len(self.rule.feed(1.0, [one(GUN, "차")])[0]), 1)

    def test_cut(self):
        play(self.rule, [[one(JEEP, "차")]] * 4)
        self.rule.feed(0.4, [one(JEEP, "차", 2)], cut=True)  # 앞 장면의 0.4초는 이어 받지 않는다
        events = play(self.rule, [[one(JEEP, "차", 2)]] * 10, 0.5)
        self.assertEqual([(t, x["start"]) for t, x in events], [(0.9, 0.4)])


class Cuts(unittest.TestCase):
    def test_cut(self):
        cut, draw = Cut(), np.random.default_rng(0)
        red = draw.integers(0, 90, (9, 16, 3), np.uint8).repeat(120, 0).repeat(120, 1)
        blue = red[:, ::-1].copy()
        red[..., 2] += 150
        blue[..., 0] += 150
        self.assertEqual([cut.feed(x) for x in (red, red, blue, blue)], [False, False, True, False])
        self.assertFalse(cut.feed(np.clip(blue.astype(int) + 60, 0, 255).astype(np.uint8)))  # 밝기만 변함


if __name__ == "__main__":
    unittest.main()
