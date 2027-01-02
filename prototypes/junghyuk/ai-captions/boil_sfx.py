"""물이나 국이 끓는 소리를 찾아 "물소리" 줄을 더한다. 이미 있는 줄은 고치지 않는다.

python boil_sfx.py <영상> <자막.json> [분류]

왜: sure_sfx.py의 모델은 끓는 소리를 물소리로 듣지 못한다(찌개가 끓는 장면에서 0.01). 얌넷은 듣지만 볶는 소리나 잡음도 끓는 소리라고 한다.
그래서 얌넷으로는 의심되는 곳만 모으고, 그때의 화면과 소리를 AI에게 보내 끓는다고 할 때만 더한다(AWS의 Claude는 화면만 본다). 튀어나올 "보글보글"은 뒤의 word_motion.py가 붙인다.
"""

import json
import sys
from pathlib import Path

import maybe_sfx as X
import name_sfx as N
import quick_sfx as Q
import word_motion as M

COOK = 0.3  # 얌넷의 점수가 이 이상이면 묻는다
JOIN = 6  # 3초 안에 다시 들리면 한 자리로 본다(창의 수)
MOST = 20  # 한 영상에서 묻는 가장 많은 수
STEP, LONG = N.HOP / 16, N.WIN // 16  # 얌넷 창 사이의 시간과 창 하나의 길이(ms)


def doubts(cook: list[float | None]) -> list[dict]:
    """점수 → 의심되는 자리. at은 가장 크게 들린 때다. 예: 창 10~12가 0.4, 0.7, 0.4 → 4.9~6.8초, at 5.8초"""
    runs: list[list[int]] = []
    for i, p in enumerate(cook):
        if p is not None and p >= COOK:
            if runs and i - runs[-1][-1] <= JOIN:
                runs[-1].append(i)
            else:
                runs.append([i])
    out = []
    for r in runs:
        top, end = max(r, key=lambda i: cook[i]), int(r[-1] * STEP) + LONG
        out.append({"startMs": int(r[0] * STEP), "endMs": min(end, int(r[0] * STEP) + X.LONG), "last": end, "score": cook[top], "at": int(top * STEP) + LONG // 2, "family": "water"})
    return out


def main() -> None:
    video, path = map(Path, sys.argv[1:3])
    rule = Q.rule_of(sys.argv[3] if len(sys.argv) > 3 else None)
    if not rule.sounds:
        return print("효과음을 내지 않는 분류")
    if video.stem not in Q.G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    track, got = json.loads(path.read_text(encoding="utf-8")), {"asked": 0, "tokens": 0, "errors": []}
    with Q.G.sound_file(video) as sound:
        yam = N.listen(sound) or {}
        rows = [] if not yam or Q.meal(yam) else X.missing(doubts(yam["cook"]), track["cues"])[:MOST]
        if not rows:
            return print("물을 후보가 없음")
        M.time.sleep(Q.rest())  # 앞 단계가 쓴 1분 한도가 비워질 때까지
        answers = M.sender(Q.G.read_key(), got)(M.Later(((r["at"],) for r in rows), lambda at: M.wet(M.frame(video, at), Q._clip(sound, max(0, at - 1000), at + 1000))))
    new = X.add(track["cues"], [(r, "water") for r, a in zip(rows, answers) if M.splash(a) == "보글보글"], rule)
    if new:
        temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
        temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)
    print(f"끓는 소리 후보 {len(rows)}곳 중 {len(new)}줄 더함:", ", ".join(f"{r['startMs'] / 1000:.1f}초" for r in new))
    for e in dict.fromkeys(got["errors"]):
        print("  실패", got["errors"].count(e), e)


if __name__ == "__main__":
    main()
