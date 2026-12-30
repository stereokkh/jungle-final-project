"""샘플 드라마 두 편을 1초마다 읽어 눈으로 옮긴 정답과 비교한다: python ocr_check.py"""

import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import screen_text
from ocr import Reader

SAMPLES = screen_text.ROOT.parent / "narration-editor" / "data" / "samples"
CHAT = ["깡도진", "Track 01.mp3", "오후 3:45"]
# {영상: [(그 글자가 떠 있는 초, 글자들)]}. 채널 로고와 나타나는 중인 글자는 뺐다
TRUTH = {
    "드라마": [
        ([6], ["시흥을 연주하는 청춘", "리플레이", "EP05", "Track1. 데모 테이프"]),
        ([29], ["옛날 파일들이 다 여기 있었네?"]),
        ([48, 50, 51, 52, 53], CHAT),
        ([50, 51, 52, 53], ["야! 이거 기억나냐? ㅋㅋㅋ", "개 유치함 주의!!"]),
        ([50], ["야 이거 기억나냐?"]),
        ([54, 55], ["거북섬 경관브릿지"]),
        ([58, 59], ["이놈의 가로등은 몇 년째 안 켜지는 거야? 이거"]),
    ],
    "처음 보는 드라마 구간": [
        ([0], ["나 내일 출근해야 돼"]),
        ([1], ["야야 끊지마"]),
        ([2], ["끊지 마"]),
        ([3], ["우리 내일모레 잠깐 보자"]),
        ([5], ["점심때"]),
        ([9], ["봐서..."]),
        ([11, 12], ["오케이! 내일모레 봐"]),
        ([28, 29, 30], ["어? 불 들어왔네"]),
        ([33, 34], ["청년협업마을"]),
        ([34], ["YOUTH COOPERATION TOWN"]),
        ([38, 39, 40], ["근데 이거 멜로디만 들으면"]),
        ([41, 42], ["지금 들어도 꽤 괜찮지 않아?"]),
        ([43, 44], ["그치? 편곡만 싹 다시 하면"]),
        ([45, 46], ["이번에 너네 회사 영상 BGM으로 쓸만할걸?"]),
        ([48, 49], ["아~ 근데 어쿠스틱으로만 가기엔"]),
    ],
}


def errors(want, got):
    """want를 got 안의 가장 비슷한 자리와 맞췄을 때 틀린 글자 수. 띄어쓰기와 문장 부호는 보지 않는다."""
    row = [0] * (len(got) + 1)
    for i, a in enumerate(want, 1):
        before, row = row, [i]
        for j, b in enumerate(got, 1):
            row.append(min(before[j] + 1, row[-1] + 1, before[j - 1] + (a != b)))
    return min(row)


def check(name):
    reader, want, out = Reader(), defaultdict(list), []
    for seconds, texts in TRUTH[name]:
        for s in seconds:
            want[s] += texts
    for t, image in screen_text.frames(SAMPLES / f"{name}.mp4", 1):
        if texts := want.get(int(t + 1e-3)):
            got = [n["text"] for n in reader.read(image)]
            for text in texts:
                w = screen_text.letters(text)
                out.append((errors(w, screen_text.letters("".join(got))), len(w), f"{name} {t:.0f}초  {text}  ←  {got}"))
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with ThreadPoolExecutor() as pool:
        rows = [r for part in pool.map(check, TRUTH) for r in part]
    for e, _, line in rows:
        if e:
            print(f"{e}자 틀림  {line}")
    wrong, total = sum(r[0] for r in rows), sum(r[1] for r in rows)
    print(f"글자 오류율 {100 * wrong / total:.1f}% ({wrong}/{total}자), 그대로 맞은 줄 {sum(not r[0] for r in rows)}/{len(rows)}")
