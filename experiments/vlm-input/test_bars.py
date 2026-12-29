"""막대 읽기 시험: python -m unittest test_bars

영상 없이, 실제 화면에서 잰 색으로 막대를 그려서 확인한다.
"""

import unittest

import cv2
import numpy as np

import bars

SIZE = (1080, 1920, 3)
NOISE = np.random.default_rng(1).normal(0, 2, (70, 1920, 3)).astype(np.float32)


def ground(seed=0, light=110):
    """얼룩덜룩한 배경. seed가 다르면 다른 장면이다."""
    rough = np.random.default_rng(seed).normal(light, 35, (9, 16, 3)).clip(5, 250).astype(np.float32)
    return cv2.resize(rough, SIZE[1::-1], interpolation=cv2.INTER_CUBIC).clip(0, 255)


def draw(back, health=1.0, boost=0.0, trail=None, fade=0.0, heal=None, dim=1.0, hud=True, hurt=False):
    """health: 1이면 뿌연 판(hurt면 흰색으로 꽉 참), trail: 방금 잃기 전의 체력, fade: 그 자국이 흐려진 정도, heal: 회복 예고의 끝"""
    image = back.copy()
    if hud:
        x0, x1, y0, y1 = 763, 1157, 1025, 1051
        edge = (slice(y0 - 1, y1 + 1), slice(x0 - 1, x1 + 1))
        image[edge] = 0.55 * back[edge] + 104
        behind = back[y0:y1, x0:x1]
        panel = 0.354 * behind + 77 if health == 1 and not hurt and trail is None else 0.47 * behind + 6
        at = lambda value: round(value * (x1 - x0))
        if heal:
            panel[:, : at(heal)] = 185
        if trail is not None:
            panel[:, : at(trail)] = fade * panel[:, : at(trail)] + (1 - fade) * 250
        if health < 1 or hurt or trail is not None:
            red = (255, 255, 255) if health > 0.74 else (166, 165, 238) if health > 0.45 else (90, 77, 231)
            panel[:, : at(health)] = red
        image[y0:y1, x0:x1] = panel
        if boost:
            image[1014:1018, 760:1159] *= 0.4
            for (a, b), (low, high) in bars.PARTS:
                a, b = a + bars.LEFT, b + bars.LEFT
                image[1014:1018, a:b] = 0.4 * back[1014:1018, a:b] + 95
                end = a + round((b - a) * np.clip((boost - low) / (high - low), 0, 1))
                image[1014:1018, a:end] = (40, 150, 228)
            if boost <= 0.9:
                image[1014:1018, a:b] = 252
    low = slice(1000, 1070)  # 영상 압축처럼 조금 번지고 거칠게
    image[low] = cv2.GaussianBlur(image[low].clip(0, 255), (3, 3), 0.5) + NOISE
    return (image * dim).clip(0, 255).astype(np.uint8)


def play(*frames, start=0.0, eye=None):
    """(그림, 장수) 들을 1초에 10장씩 보여 주고 알린 일을 모은다."""
    eye, t, events = eye or bars.Bars(), start, []
    for image, count in frames:
        for _ in range(count):
            events += eye.feed(round(t, 3), image)
            t += 0.1
    return events, eye


def hit(back, old, new, **more):
    """맞은 직후 자국이 흐려지는 다섯 프레임"""
    return [(draw(back, new, trail=old, fade=fade, **more), 1) for fade in (0.15, 0.5, 0.8, 0.95, 1.0)]


class ReadTest(unittest.TestCase):
    def test_health_on_many_backgrounds(self):
        for light in (30, 110, 200):
            for health in (0.12, 0.38, 0.55, 0.72, 0.76, 0.9, 1.0):
                with self.subTest(light=light, health=health):
                    _, eye = play((draw(ground(3, light), health), 1))
                    self.assertAlmostEqual(eye.state["health"], health, delta=0.01)
                    self.assertEqual(eye.state["boost"], 0.0)

    def test_white_full_bar(self):
        self.assertEqual(play((draw(ground(), 1.0, hurt=True), 1))[1].state["health"], 1.0)

    def test_boost(self):
        for boost in (0.05, 0.2, 0.4, 0.6, 0.75, 0.88, 1.0):
            with self.subTest(boost=boost):
                self.assertAlmostEqual(play((draw(ground(), 0.8, boost), 1))[1].state["boost"], boost, delta=0.01)

    def test_yellow_clothes_are_not_boost(self):
        back = ground()
        back[900:1080, 700:1000] = (60, 170, 215)
        self.assertEqual(play((draw(back), 3))[1].state["boost"], 0.0)
        self.assertAlmostEqual(play((draw(back, 1.0, 0.1), 1))[1].state["boost"], 0.1, delta=0.02)

    def test_no_hud(self):
        blur = cv2.GaussianBlur(draw(ground(), 0.6, 0.5), (0, 0), 25)
        for image in (draw(ground(), hud=False), blur, np.zeros(SIZE, np.uint8), np.full(SIZE, 255, np.uint8)):
            events, eye = play((image, 5))
            self.assertEqual((events, eye.state), ([], {"health": None, "boost": None}))

    def test_other_sizes(self):
        for size in ((1280, 720), (2560, 1440)):
            image = cv2.resize(draw(ground(), 0.62, 0.45), size, interpolation=cv2.INTER_AREA)
            state = play((image, 1))[1].state
            self.assertAlmostEqual(state["health"], 0.62, delta=0.01)
            self.assertAlmostEqual(state["boost"], 0.45, delta=0.015)


class HealthEventTest(unittest.TestCase):
    def kinds(self, events):
        return [(event["kind"], round(event["detail"]["before"], 1), round(event["detail"]["after"], 1)) for event in events]

    def test_hit(self):
        back = ground()
        events, _ = play((draw(back, 0.8), 5), *hit(back, 0.8, 0.5), (draw(back, 0.5), 5))
        self.assertEqual(self.kinds(events), [("health", 0.8, 0.5)])
        self.assertEqual((events[0]["t"], events[0]["frame_t"]), (0.5, 0.5))
        self.assertRegex(events[0]["what"], r"^체력이 약 80%에서 50%로 줄어듦$")

    def test_hit_from_full(self):
        for light in (30, 200):
            back = ground(2, light)
            events, _ = play((draw(back), 5), *hit(back, 1.0, 0.2), (draw(back, 0.2), 5))
            self.assertEqual(self.kinds(events), [("health", 1.0, 0.2)])

    def test_two_hits(self):
        back = ground()
        events, _ = play((draw(back, 0.9), 3), *hit(back, 0.9, 0.6)[:3], *hit(back, 0.6, 0.3))
        self.assertEqual(self.kinds(events), [("health", 0.9, 0.6), ("health", 0.6, 0.3)])

    def test_hit_with_red_flash(self):
        """맞을 때 화면이 크게 바뀌어도 놓치지 않는다."""
        events, _ = play((draw(ground(1)), 5), *hit(ground(2), 1.0, 0.2))
        self.assertEqual(self.kinds(events), [("health", 1.0, 0.2)])

    def test_hit_while_healing(self):
        back = ground()
        events, _ = play((draw(back, 0.6, heal=0.75), 5), *hit(back, 0.6, 0.4, heal=0.75))
        self.assertEqual(self.kinds(events), [("health", 0.6, 0.4)])

    def test_down_to_zero(self):
        back = ground()
        events, eye = play((draw(back, 0.3), 5), *hit(back, 0.3, 0.0), (draw(back, 0.0), 3))
        self.assertEqual(self.kinds(events), [("health", 0.3, 0.0)])
        self.assertEqual(eye.state["health"], 0.0)

    def test_one_dark_frame_is_not_zero(self):
        back = ground()
        events, _ = play((draw(back), 5), (draw(back, 0.0), 1), (draw(back), 5))
        self.assertEqual(events, [])

    def test_cut(self):
        for old, new in ((1.0, 0.2), (0.9, 0.75), (1.0, 0.75), (0.75, 1.0)):
            events, _ = play((draw(ground(1), old), 5), (draw(ground(2), new), 5))
            self.assertEqual(events, [])

    def test_cut_into_healing(self):
        events, _ = play((draw(ground(1), 0.9), 5), (draw(ground(2), 0.2, heal=0.75), 5))
        self.assertEqual(events, [])

    def test_healing(self):
        back = ground()
        events, _ = play((draw(back, 0.2), 5), (draw(back, 0.2, heal=0.75), 9), (draw(back, 0.75), 5), (draw(back), 5))
        self.assertEqual(events, [])

    def test_fade_and_hidden(self):
        back = ground()
        fade = [(draw(back, 0.8, 0.5, dim=dim), 1) for dim in (0.9, 0.7, 0.5, 0.3, 0.1, 0, 0, 0, 0)]
        events, _ = play((draw(back, 0.8, 0.5), 5), *fade, (draw(ground(5), 0.3), 5))
        self.assertEqual(events, [])
        events, _ = play((draw(back, 0.8), 5), (draw(back, hud=False), 6), (draw(back, 0.4), 5))
        self.assertEqual(events, [])

    def test_blue_zone_is_one_event(self):
        back = ground()
        steps = [(draw(back, 0.8 - 0.01 * n), 10) for n in range(20)]
        self.assertEqual(self.kinds(play(*steps)[0]), [("health", 0.8, 0.8)])


class BoostEventTest(unittest.TestCase):
    def said(self, *frames):
        return [event["what"] for event in play(*frames)[0] if event["kind"] == "boost"]

    def test_item(self):
        back = ground()
        self.assertEqual(
            self.said((draw(back), 8), (draw(back, 1.0, 0.4), 8), (draw(back, 1.0, 1.0), 8)),
            ["약이나 음료를 써서 버프가 약 0%에서 40%로 참", "약이나 음료를 써서 버프가 약 40%에서 100%로 참"],
        )

    def test_cut(self):
        self.assertEqual(self.said((draw(ground(1)), 8), (draw(ground(2), 1.0, 0.6), 8), (draw(ground(3)), 8)), [])

    def test_slow_decay_and_run_out(self):
        back = ground()
        steps = [(draw(back, 1.0, 0.64 - 0.01 * n), 4) for n in range(64)]
        self.assertEqual(
            self.said(*steps, (draw(back), 10)), ["버프가 60% 아래로 떨어짐", "버프가 20% 아래로 떨어짐", "버프가 다 떨어짐"]
        )

    def test_covered_for_a_moment(self):
        back = ground()
        self.assertEqual(self.said((draw(back, 1.0, 0.62), 8), (draw(back, 1.0, 0.59), 4), (draw(back, 1.0, 0.62), 8)), [])


if __name__ == "__main__":
    unittest.main()
