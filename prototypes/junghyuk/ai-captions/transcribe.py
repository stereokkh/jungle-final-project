"""영상의 대사를 Gemini Transcribe 1에 보내 자막을 만든다. 단어마다 시작과 끝, 말한 사람이 붙는다.
빨리 받으려고 소리를 최대 6개로 나눠 같이 보내고 답을 합친다.

python transcribe.py <영상 또는 영상이름.pcm>

서버 램이 작아서 numpy와 모델을 부르지 않는다. 키, 보내도 되는 영상, 답 저장, 다시 보내기는 gemini.py에 있다.
"""

import json
import math
import sys
import time
from collections.abc import Iterable
from itertools import groupby
from pathlib import Path

import gemini as G

MODEL = "gemini-transcribe-1"  # 무료 등급이 있는 받아쓰기 모델 (요금 페이지 2026-12-22)

PARTS, PART_SEC, NEAR_SEC = 6, 30, 8  # 최대 몇 개로 나눌지, 한 조각의 최소 길이, 나눌 자리에서 앞뒤로 조용한 곳을 찾는 폭

# 줄 나누기 기준과 split_lines, to_srt는 영상-자막뽑기/extract.py와 같다. 거기서 부르면 numpy까지 따라와서 옮겨 적었다.
# 둘이 달라지면 test_transcribe.py가 알려 준다.
MAX_CHARS, MAX_SEC, GAP_SEC = 40, 6.0, 0.8
END_MS, CHAR_MS = 500, 150  # 줄 끝은 마지막 단어의 시작 + 0.5초 + 글자마다 0.15초를 넘지 않는다
LEAST_MS = 1000  # 이보다 짧은 줄은 다음 줄이 나오기 전까지 늘린다. 짧으면 읽을 수 없다
# 뒤에 오는 "야", "아"가 부르는 말이 아니라 따로 하는 말일 때가 많은 낱말. "근데 야, 이거"를 "근데야"로 붙이지 않는다
ALONE = {"근데", "그런데", "그래서", "그러니까", "그리고", "그럼", "지금", "그냥", "좀", "어", "아", "야", "자", "네", "예"}
GHOST_MS = 100  # 말이 없는 소리에 구글이 지어낸 말은 40~80ms였다 (2026-12-23, 만든 소리 12개)


def build(sound: G.Clip) -> dict:
    # shortcut: 소리를 요청에 바로 넣어 20MB까지, 한 조각에 약 7분 40초(영상으로 약 45분)가 한도다. 더 긴 영상은 파일 올리기(Files API)로 바꾼다
    return {
        "model": MODEL, "store": False, "input": [{"type": "audio", "data": sound, "mime_type": "audio/wav"}],
        "generation_config": {"transcription_config": {
            "language_codes": ["ko-KR"], "mode": {"type": "verbatim", "diarization_mode": "speaker", "timestamp_granularities": ["word"]},
        }},
    }  # fmt: skip


def cut(sound: Path) -> list[tuple[int, int]]:
    """조각마다 (시작, 끝) ms. 똑같은 길이로 나눈 자리 가까이에서 0.5초가 가장 조용한 곳을 고른다."""
    loud = G.loudness(sound)
    n = max(1, min(PARTS, len(loud) // (PART_SEC * 20)))
    middle = (i * len(loud) // n for i in range(1, n))
    at = [min(range(m - NEAR_SEC * 20, m + NEAR_SEC * 20), key=lambda b: sum(loud[b - 5 : b + 5])) * 50 for m in middle]
    return list(zip([0, *at], [*at, sound.stat().st_size // 2 * 1000 // G.SR]))


def _ms(offset) -> int:
    return round(float(str(offset).rstrip("s")) * 1000)


def read_words(reply: dict) -> list[dict]:
    try:
        assert reply["status"] == "completed"
        if "steps" not in reply:  # 말이 없는 소리에는 이렇게 답한다
            return []
        notes = [a for s in reply["steps"] for c in s.get("content") or [] for a in c.get("annotations") or [] if a.get("type") == "word_info"]
        words = [{"text": a["text"].strip(), "startMs": _ms(a["start_offset"]), "endMs": _ms(a["end_offset"]), "speaker": a.get("speaker")} for a in notes]
        assert words and all(w["text"] and w["startMs"] <= w["endMs"] for w in words)
        return words
    except (AttributeError, KeyError, TypeError, ValueError, AssertionError):
        raise G.GeminiError(f"답을 읽을 수 없음 (상태 {reply.get('status') if isinstance(reply, dict) else '?'})") from None


def is_ghost(words: list[dict], i: int) -> bool:
    """지어낸 말로 볼지. 아주 짧고 앞뒤 GAP_SEC초 안에 다른 말이 없을 때만 그렇다. 진짜 "어", "응?"도 짧아서 길이만 보면 안 된다."""
    w, gap = words[i], GAP_SEC * 1000
    before = i == 0 or w["startMs"] - words[i - 1]["endMs"] >= gap
    after = i + 1 == len(words) or words[i + 1]["startMs"] - w["endMs"] >= gap
    return w["endMs"] - w["startMs"] <= GHOST_MS and before and after


def split_lines(words: list[tuple[str, float, float]]) -> list[tuple[int, int, str]]:
    """단어 (글, 시작 초, 끝 초) 목록 → 자막 줄 (시작 ms, 끝 ms, 글). 문장마다 끊고, 긴 문장은 비슷한 길이로 나눈다."""
    sentences: list[list] = [[]]
    for w in words:
        last = sentences[-1]
        if last and (last[-1][0].rstrip().endswith((".", "?", "!")) or w[1] - last[-1][2] >= GAP_SEC):
            sentences.append([])
        sentences[-1].append(w)
    lines = []
    for sentence in filter(None, sentences):
        size = sum(len(w[0]) for w in sentence)
        count = max(1, math.ceil(size / MAX_CHARS), math.ceil((sentence[-1][2] - sentence[0][1]) / MAX_SEC))
        groups: list[list] = [[] for _ in range(count)]
        seen = 0
        for w in sentence:
            groups[min(count - 1, int((seen + len(w[0]) / 2) * count / size))].append(w)
            seen += len(w[0])
        for g in filter(None, groups):
            text, start, end = "".join(w[0] for w in g).strip(), round(g[0][1] * 1000), round(g[-1][2] * 1000)
            if text and end > start:
                lines.append((start, end, text))
    for i in range(len(lines) - 1):
        start, end, text = lines[i]
        lines[i] = (start, max(start + 1, min(end, lines[i + 1][0])), text)
    return lines


def to_srt(lines: list[tuple[int, int, str]]) -> str:
    def stamp(ms: int) -> str:
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"

    return "\n".join(f"{i}\n{stamp(s)} --> {stamp(e)}\n{t}\n" for i, (s, e, t) in enumerate(lines, 1))


def calls(before: str, word: str) -> bool:
    """word가 앞말에 붙여 쓰는 "야", "아"인지. 구글은 "민아야"를 "민아"와 "야"로 나눠 보낸다. 앞말에 받침이 있으면 "아"(민식아), 없으면 "야"다."""
    bare, last = word.rstrip(".,!?~…"), before.strip()[-1:]
    return bare in ("야", "아") and "가" <= last <= "힣" and before.strip() not in ALONE and ((ord(last) - ord("가")) % 28 > 0) == (bare == "아")


def join(turn: Iterable[dict]) -> list[tuple[str, float, float]]:
    """한 사람이 이어 한 단어들을 split_lines에 넣을 모양으로 바꾼다. 단어 앞마다 빈칸을 넣되, 앞말에 붙는 "야", "아"는 앞 단어와 합친다."""
    out: list[tuple[str, float, float]] = []
    for w in turn:
        if out and calls(out[-1][0], w["text"]):
            out[-1] = (out[-1][0] + w["text"], out[-1][1], w["endMs"] / 1000)
        else:
            out.append((" " + w["text"], w["startMs"] / 1000, w["endMs"] / 1000))
    return out


def to_lines(words: list[dict]) -> list[tuple[int, int, str]]:
    """말하는 사람이 바뀌면 줄도 바꾼다.

    구글은 단어의 끝을 다음 단어가 나올 때까지 늘려 적는다. "그런가?" 한마디가 18.2초로 온 적이 있어서 줄 끝을 다시 정한다.
    """
    lines, out = [], []
    for _, turn in groupby(words, key=lambda w: w["speaker"]):
        lines += split_lines(join(turn))
    for (start, end, text), after in zip(lines, [*(s for s, _, _ in lines[1:]), math.inf]):
        last = max((w for w in words if start <= w["startMs"] < end), key=lambda w: w["startMs"])
        end = min(end, last["startMs"] + END_MS + CHAR_MS * len(last["text"]))
        out.append((start, max(end, min(start + LEAST_MS, after)), text))
    return out


def main(video: Path) -> None:
    if video.stem not in G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    key = G.read_key()
    begin = time.perf_counter()
    with G.sound_file(video) as sound:

        def one(part: tuple[int, int]) -> dict:
            try:
                return G.ask(build(G.Clip(sound, *(ms * G.SR // 1000 for ms in part))), key, read_words, limit=30, again=1)
            except G.GeminiError as e:
                return {"error": str(e)}

        parts = cut(sound)
        answers = G.together(one, parts)
    bad = [a["error"] for a in answers if "error" in a]
    if bad:  # 대사가 군데군데 빠진 자막은 만들지 않는다
        raise SystemExit(f"조각 {len(parts)}개 중 {len(bad)}개 실패, 자막을 만들지 않음. 다시 실행하면 실패한 조각만 다시 보냄 - {bad[0]}")
    words = []
    for n, ((start, _), answer) in enumerate(zip(parts, answers), 1):
        for w in read_words(answer["reply"]):  # 말한 사람 번호는 조각마다 새로 매겨져서 조각 번호를 앞에 붙인다
            words.append(w | {"startMs": w["startMs"] + start, "endMs": w["endMs"] + start, "speaker": f"{n}-{w['speaker']}"})
    ghosts = [w for i, w in enumerate(words) if is_ghost(words, i)]
    words = [w for w in words if w not in ghosts]
    out = G.DATA / f"{video.stem}.transcribe.srt"
    out.with_suffix(".json").write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    out.write_text(to_srt(to_lines(words)), encoding="utf-8")
    print(f"{time.perf_counter() - begin:.1f}초, 조각 {len(parts)}개(저장된 답 {sum('cached' in a for a in answers)}개), 단어 {len(words)}개 -> {out}")
    if ghosts:  # 진짜 말일 수도 있어서 무엇을 뺐는지 알린다
        print("지어낸 말로 보고 뺀 것:", ", ".join(f"{w['startMs'] / 1000:.1f}초 {w['text']}" for w in ghosts))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
