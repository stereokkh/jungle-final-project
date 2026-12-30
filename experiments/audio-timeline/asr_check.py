"""받아쓰기를 화면 자막과 비교해 글자 오류율을 잰다: python asr_check.py small [모델 폴더]"""

import re
import sys
import time

import timeline

# 화면 자막을 눈으로 옮겨 적었다. 첫 영상 맨 앞의 "나 내일 출근해야 돼"는 소리가 잘려 뺐다.
TRUTH = {
    "처음 보는 드라마 구간": "야야 끊지마 끊지마 우리 내일모레 잠깐 보자 점심때 봐서 오케이 내일모레 봐 끊어 어 불 들어왔네 "
                    "근데 이거 멜로디만 들으면 지금 들어도 꽤 괜찮지 않아 그치 편곡만 싹 다시 하면 "
                    "이번에 너네 회사 영상 BGM으로 쓸만할걸 아 근데 어쿠스틱으로만 가기엔",
    "드라마": "옛날 파일들이 다 여기 있었네 야 이거 기억나냐 개 유치함 주의 이놈의 가로등은 몇 년째 안 켜지는 거야 이거",
}


def letters(text):
    return re.sub(r"[^0-9a-z가-힣]", "", text.lower())


def errors(want, got):
    row = list(range(len(got) + 1))
    for i, a in enumerate(want, 1):
        before, row[0] = row[0], i
        for j, b in enumerate(got, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (a != b))
    return row[-1]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for model in sys.argv[1:]:
        wrong = total = 0
        for name, want in TRUTH.items():
            wav = timeline.load_audio(timeline.ROOT.parent / f"narration-editor/data/samples/{name}.mp4")
            t = time.perf_counter()
            words, *_ = timeline.transcribe(wav, model, "ko")
            took = time.perf_counter() - t
            got = "".join(w["text"] for w in words)
            e, n = errors(letters(want), letters(got)), len(letters(want))
            wrong, total = wrong + e, total + n
            print(f"[{name}] 틀린 글자 {e}/{n}, {took:.0f}초\n  {got.strip()}")
        print(f"== {model}: 글자 오류율 {100 * wrong / total:.1f}%\n")
