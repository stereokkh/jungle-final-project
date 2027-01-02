"""구글에 묻지 않고 소리 전용 모델(ATST-F)의 점수만으로 효과음을 낸다. bedrock.py를 켰을 때 sure_sfx.py가 부른다.

기준값과 셈은 라이브 효과음에서 정한 것 그대로다. 정답이 있는 21편에서 중요한 소리 41번 중 31번(76%)을 찾았다. 구글과 함께 쓰면 35번(85%)이다.
정답에 없는 줄은 64줄 중 7줄(11%)이고, 구글과 함께 쓰면 113줄 중 33줄(29%)이다 (2026-12-30, 정답은 귀로 들은 것이 아니다).
"""

import numpy as np

import quick_sfx as Q
import sure_sfx as S

CELL = S.CELL
# 올린 영상에서는 구글에 물어 가리는 소리를, 라이브는 점수만으로 낸다. 이미 본 영상 207편(836분)에서 고르고, 나온 줄을 화면과 소리 그림으로 하나씩 봤다 (2026-12-30)
# 맞음/모름/틀림: 벨 9/4/2, 삐 8/2/0, 물 9/3/1. 띵은 진짜가 0번, 편집으로 넣은 소리가 8~16번이라 내지 않는다. 편집으로 넣은 "딩동"은 전화 점수도 높지만 띵 점수가 함께 높다
# 비는 0.4에서 맞음 1, 틀림 1(맑은 숲의 바탕 잡음)이라 더 높였다
BELL, BEEP, WET, RAIN = 0.25, 0.3, 0.4, 0.45
STREAM, FLOWING = 0.2, 5000  # 계곡처럼 약하게 들려도 이만큼(ms) 이어지면 물이다(맞음 4, 모름 1). 비는 같은 방법이 5곳 중 3곳 틀려서 하지 않는다
# 구글이 다시 가려 주지 않으므로 이 셋은 더 크게 들릴 때만 낸다. 깨지는 소리는 0.3 아래 10줄을 다른 모델 세 개도 그렇게 듣지 않았다(0.2 이하). 사이렌 0.15 이상은 4곳 모두 맞고 아래 6곳은 0곳, 박수·환호 0.25 아래 14곳은 3곳만 맞았다 (2026-12-30)
ALONE = S.SURE | {"siren": 0.15, "clap": 0.25, "break": 0.3}
# 하나씩은 약한 삐도 고르게 되풀이되면 낸다. 이미 본 275편(1136분)에서 맞는 한 곳만 나왔다 (2026-12-30)
PULSE, TIMES, APART = 0.15, 4, (1000, 5000)  # 점수, 울린 횟수, 울림 사이의 시간(ms)
REST = 3000  # 벨은 울리다 쉬기를 되풀이한다. 이만큼(ms)까지 쉰 것은 한 줄로 잇는다


def sounds(p, rule: Q.Rule = Q.Rule()) -> list[dict]:
    """점수 → 낼 줄 모두. 되풀이되는 삐는 처음 울린 때부터 잠깐만 띄운다"""
    rows = S.sounds(p, S.least(ALONE, rule)) + more(p)
    for r in rows:
        r.pop("at", None)
        if "most" in r:
            r["endMs"] = min(r["endMs"], r["startMs"] + r.pop("most"))
    return sorted(rows, key=lambda r: r["startMs"])


def more(p) -> list[dict]:
    """점수 → 벨, 삐, 물, 비 소리의 줄. 모양은 sure_sfx.sounds와 같다. 예: 전화가 0.4이고 띵이 0.1인 칸 50~80 → 2.0~3.24초의 벨 소리"""
    col, rows = lambda g: p[:, S.GROUPS.index(g)], []
    bell = np.where(col("ding") >= col("phone") / 2, 0, col("phone"))
    for group, text, score, least, gap, long in (
        ("phone", "벨 소리", bell, BELL, REST // CELL, 5),
        ("alarm", "삐 소리", col("alarm"), BEEP, REST // CELL, 5),
        ("flow", "물소리", col("wet"), WET, S.GAP, S.LEAST),
        ("flow", "물소리", col("wet"), STREAM, S.GAP, FLOWING // CELL),
        ("rain", "빗소리", col("rain"), RAIN, S.GAP, S.LEAST),
    ):
        on = np.flatnonzero(score >= least)
        for r in np.split(on, np.flatnonzero(np.diff(on) > gap) + 1):
            if len(r) >= long:
                a, b = int(r[0]) * CELL, int(r[-1] + 1) * CELL
                rows.append({"group": group, "text": text, "startMs": a, "endMs": max(b, a + Q.LEAST), "sure": float(score[r].max()) / least})
    return rows + pulses(col("alarm"), col("music"))


def pulses(beep, music) -> list[dict]:
    """고르게 되풀이되는 짧은 삐 → 한 줄. 예: 0.2짜리 삐가 3초마다 네 번 → 9초 남짓한 줄 하나. at은 울린 때들이다"""
    on, rows, row = np.flatnonzero((beep >= PULSE) & (beep > music)), [], []
    each = [(int(r[0]) * CELL, int(r[-1] + 1) * CELL) for r in np.split(on, np.flatnonzero(np.diff(on) > 5) + 1) if 0 < len(r) <= 26]
    for x in [*each, None]:
        if row and (x is None or not APART[0] <= x[0] - row[-1][0] <= APART[1]):
            wait = np.diff([a for a, _ in row])
            if len(row) >= TIMES and wait.max() <= 2.5 * wait.min():
                rows.append({"group": "alarm", "text": "삐 소리", "startMs": row[0][0], "endMs": row[-1][1], "sure": 1.0, "most": S.GLANCE, "at": [a for a, _ in row]})
            row = []
        row.append(x)
    return rows
