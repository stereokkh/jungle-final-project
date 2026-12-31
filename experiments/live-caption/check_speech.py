"""영상 소리 전체로 지어낸 말, 놓친 말, 버퍼가 문장을 자른 곳을 센다. 재생 속도를 기다리지 않는다.

기준은 소리 전체를 한꺼번에 들었을 때 찾은 말 구간이다. 사람이 만든 정답은 아니다.
실행: python check_speech.py 영상.mp4
"""

import sys
from itertools import pairwise

from models import audio_timeline, korean_listener
from pieces import OPTIONS, SR, Listener
from rules import END, GAP, Cutter


def covered(one, others):
    return sum(max(0, min(one[1], o[1]) - max(one[0], o[0])) for o in others) / (one[1] - one[0])


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    from faster_whisper.vad import get_speech_timestamps

    wav = audio_timeline().load_audio(sys.argv[1])
    length = len(wav) / SR
    listener, cutter, found, borders, have = Listener(wav, korean_listener()), Cutter(), [], [], 0.0
    while have < length:
        have = min(have + 0.25, length)
        found += listener.step(have, have >= length)
        if border := cutter.look(have, listener.talking, listener.last):
            borders.append(border)
    whole = [(p["start"] / SR, p["end"] / SR) for p in get_speech_timestamps(wav, OPTIONS)]
    made_up = [f for f in found if covered(f, whole) < 0.3]
    missed = [w for w in whole if covered(w, found) < 0.5]
    print(f"말 토막 {len(found)}개 (한꺼번에 들으면 {len(whole)}개), 지어낸 말 {len(made_up)}, 놓친 말 {len(missed)}")
    print("  지어낸 말:", [(round(a, 1), text) for a, _, text in made_up])
    for name, cuts in (("15초마다", [n * 15.0 for n in range(1, int(length // 15) + 1)]), ("쉬는 곳에서", borders)):
        inside = [c for c in cuts if any(a + 0.2 < c < b - 0.2 for a, b, _ in found)]
        between = [c for c in cuts if c not in inside and any(
            one[1] <= c <= two[0] and two[0] - one[1] <= GAP and not END.search(one[2]) for one, two in pairwise(found))]
        print(f"{name}: 버퍼 {len(cuts)}개, 문장이 잘린 곳 {len(inside) + len(between)}")


if __name__ == "__main__":
    main()
