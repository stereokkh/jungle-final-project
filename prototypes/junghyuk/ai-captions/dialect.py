"""사투리로 말하는 영상의 대사만 다시 받아쓴다. 처음 자막이 나온 뒤 다듬을 때 돈다.

python dialect.py 영상 자막.json 단어.json

받아쓰기 모델은 사투리를 표준말로 바꿔 적는다("내한테" → "나한테"). 말투를 알려 줄 칸이 없어서, 지시를 줄 수 있는 모델에 소리를 다시 들려준다.
그 모델은 단어의 시각을 주지 않으므로, 처음 받아쓴 말과 글자를 맞춰 시각과 말한 사람을 옮긴다. 하나라도 실패하면 처음 자막을 그대로 둔다.

처음 보는 드라마 한 편에서 화면 자막과 맞는 글자가 67.9%에서 73.8%로 올랐다. 경상도 말을 쓰는 드라마 한 작품의 두 편으로만 쟀다 (2026-12-31)
"""

import json
import re
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

import demo_captions as D
import gemini as G
import line_breaks as B
import transcribe as W
from name_sfx import _text

MODEL = "gemini-4-hydrogen"  # 무료 한도는 하루 20번이다. gemini-3.5-flash-lite는 처음 받아쓴 것보다 13%포인트 나빴다
PIECE_SEC, MOST = 150, 4  # 한 번에 들려주는 길이와 한 영상에서 보내는 횟수. 10분이 넘는 영상은 하루 한도를 지키려고 다시 받아쓰지 않는다
PATIENCE = 270  # 90~150초를 받아쓰는 데 87~182초가 걸렸고 250초 안에 안 온 적도 있어 한 번 더 보낸다. 두 번을 합쳐 다듬는 단계 하나의 한도 600초 안에 끝나야 한다
SAME = 0.6  # 처음 받아쓴 글과 이만큼도 겹치지 않으면 지어낸 글로 보고 쓰지 않는다. 잰 두 편은 0.8이 넘었다
KINDS, EACH = 2, 8  # 서로 다른 사투리 말이 2개 이상, 천 단어에 8개 이상. 저장된 87편에서 사투리 두 편만 걸렸다
WORDS = set("너거 너거들 니가 니는 니도 니한테 내한테 내보고 니보고 오빠야 언니야 엄마야 누부야 행님아 아지매 가시나 머스마 단디 억수로 문디 쪼매 쪼매만 마카 얼라 할매 할배 긍께 아따 거시기 시방 하영 무사".split())
ENDS = re.compile(r"(했다매|한다매|카더라|카노|카나|캤|했제|됐제|봤제|맞제|있제|없제|아이가|아이다|아입니|합니더|습니더|심더|[가-힣]노|[가-힣]이고(?=\?)|는갑다|인갑다|당께|부렀|해부러|와이라|와그라|하이소|보이소|가이소|주이소|우짜|우야|뭐꼬|머꼬|누고|는교|교예|데예|라예|네예)[?.!,~…]*$")
PLAIN = re.compile(r"(카지노|피아노|미노|루노|우노)[?.!,~…]*$")
SAY = """한국어 영상의 소리입니다. 들리는 말을 처음부터 끝까지 한 마디도 빠뜨리지 않고 받아쓰세요. 소리를 듣지 못하는 사람이 볼 자막입니다.
- 들린 그대로 적습니다. 다듬거나 요약하지 않습니다. 말하지 않은 것을 지어내지 않습니다.
- 사람이 바뀌거나 말이 끊기면 줄을 바꿉니다. at은 그 줄이 시작하는 초입니다.
- 사투리를 씁니다. 표준말로 바꾸지 말고 말끝과 토씨까지 사투리 그대로 적습니다."""
LINES = {"type": "object", "properties": {"lines": {"type": "array", "items": {"type": "object", "properties": {"at": {"type": "number"}, "text": {"type": "string"}}, "required": ["at", "text"]}}}, "required": ["lines"]}


def bare(text: str) -> str:
    return re.sub(r"\W", "", text)


def local(words: list[dict]) -> list[str]:
    """사투리로 보이는 말들. 표준말에도 쓰는 말은 세지 않는다. 예: ["니가", "이겼노?", "피아노"] → ["니가", "이겼노"]"""
    return [b for w in words if (b := bare(w["text"])) in WORDS or (len(b) > 1 and ENDS.search(w["text"]) and not PLAIN.search(w["text"]))]


def is_local(words: list[dict]) -> bool:
    found = local(words)
    return len(set(found)) >= KINDS and len(found) * 1000 >= EACH * len(words)


def read(reply: dict) -> list[str]:
    """줄이 마침표·물음표·느낌표 없이 끝나면 마침표를 붙인다. 없으면 다음 사람의 말과 한 줄로 붙는다. 예: "잡았다", "근데 왜?" → "잡았다.", "근데 왜?"가 된다."""
    try:
        lines = [[t for t in line["text"].split() if bare(t)] for line in json.loads(_text(reply))["lines"]]
        return [t if i < len(line) - 1 or t.endswith((".", "?", "!")) else t.rstrip(",") + "." for line in lines for i, t in enumerate(line)]
    except (KeyError, TypeError, ValueError, AttributeError):
        raise G.GeminiError("다시 받아쓴 답을 읽을 수 없음") from None


def body(clip: G.Clip) -> dict:
    return {
        "model": MODEL, "store": False,
        "input": [{"type": "text", "text": SAY}, {"type": "audio", "data": clip, "mime_type": "audio/wav"}],
        "generation_config": {"thinking_level": "low"},
        "response_format": {"type": "text", "mime_type": "application/json", "schema": LINES},
    }  # fmt: skip


def split(words: list[dict]) -> list[list[dict]]:
    """PIECE_SEC보다 짧은 묶음으로 나눈다. 묶음의 뒤쪽 절반에서 가장 길게 쉰 자리를 고른다."""
    out = []
    while words and words[-1]["startMs"] - words[0]["startMs"] > PIECE_SEC * 1000:
        at = [w["startMs"] - words[0]["startMs"] for w in words]
        spots = [i for i in range(1, len(words)) if PIECE_SEC * 500 <= at[i] <= PIECE_SEC * 1000] or [next(i for i in range(1, len(words)) if at[i] > PIECE_SEC * 500)]
        k = max(spots, key=lambda i: at[i] - at[i - 1])
        out.append(words[:k])
        words = words[k:]
    return [*out, words] if words else out


def place(old: list[dict], texts: list[str]) -> list[dict] | None:
    """새로 받아쓴 말에 처음 받아쓴 말의 시각과 말한 사람을 붙인다. 두 글이 너무 다르면 None.

    예: "나한테"(1.0초) "왜"(1.6초)와 ["내한테", "왜"] → "내한테"는 1.0초, "왜"는 1.6초. 맞는 글자가 없는 말은 앞뒤 시각 사이에 고르게 놓는다.
    """
    marks = []  # 처음 받아쓴 글자마다 (시각, 몇 번째 단어)
    for n, w in enumerate(old):
        size = len(bare(w["text"]))
        marks += [(w["startMs"] + min(max(w["endMs"] - w["startMs"], 0), W.CHAR_MS * size) * k // size, n) for k in range(size)]
    new = "".join(map(bare, texts))
    same = SequenceMatcher(None, "".join(bare(w["text"]) for w in old), new, autojunk=False)
    if not marks or same.ratio() < SAME:
        return None
    met = [(b + k, *marks[a + k]) for a, b, n in same.get_matching_blocks() if n > 1 for k in range(n)]
    if not met:
        return None
    out, at = [], 0
    for text in texts:
        left = next((m for m in reversed(met) if m[0] <= at), met[0])
        right = next((m for m in met if m[0] >= at), met[-1])
        start = left[1] + (right[1] - left[1]) * (at - left[0]) // (right[0] - left[0]) if right[0] > left[0] else left[1]
        near = left if at - left[0] <= right[0] - at else right
        start = max(start, out[-1]["startMs"] + 1) if out else start
        out.append({"text": text, "startMs": start, "endMs": start, "speaker": old[near[2]]["speaker"]})
        at += len(bare(text))
    for w, after in zip(out, [*(w["startMs"] for w in out[1:]), old[-1]["endMs"]]):
        w["endMs"] = max(w["startMs"], after)
    return out


def main() -> None:
    video, path, said = map(Path, sys.argv[1:4])
    if video.stem not in G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    words, begin = json.loads(said.read_text(encoding="utf-8")), time.perf_counter()
    if not is_local(words):
        return print("사투리로 보이지 않음")
    runs = split(words)
    if len(runs) > MOST:
        return print(f"사투리지만 길어서 그대로 둠: {len(runs)}조각")
    key, track = G.read_key(), json.loads(path.read_text(encoding="utf-8"))
    with G.sound_file(video) as sound:
        last = sound.stat().st_size // 2
        stops = [*(r[0]["startMs"] * G.SR // 1000 for r in runs[1:]), last]

        def one(pair: tuple[list[dict], int]) -> list[dict] | None | str:
            run, stop = pair
            start = max(0, run[0]["startMs"] - 500) * G.SR // 1000
            end = min(stop, max(run[-1]["startMs"] + 3000, min(run[-1]["endMs"], run[-1]["startMs"] + 5000)) * G.SR // 1000)
            clip = G.Clip(sound, start, max(start + 1, min(last, end)))
            try:
                return place(run, read(G.ask(body(clip), key, read, limit=PATIENCE, again=1)["reply"]))
            except G.GeminiError as e:
                return str(e)

        got = G.together(one, list(zip(runs, stops)))
        loud = G.loudness(sound, B.RATE)
    if bad := [g for g in got if isinstance(g, str)]:
        return print(f"답을 받지 못해 그대로 둠: {bad[0]}")
    if None in got:
        return print("다시 받아쓴 글이 처음 글과 너무 달라 그대로 둠")
    fresh = B.find_stops(loud, [w for run in got for w in run])
    cues = D.talk(track["videoId"], W.smooth(fresh))["cues"]
    rest = [c for c in track["cues"] if c["cueType"] != "dialogue"]
    track["cues"] = [c | {"id": i} for i, c in enumerate(sorted(rest + cues, key=lambda c: c["startMs"]), 1)]
    D.save(said, json.dumps(fresh, ensure_ascii=False, indent=1))
    D.save(path, json.dumps(track, ensure_ascii=False))
    print(f"사투리로 다시 받아씀: 단어 {len(words)}개 → {len(fresh)}개, 요청 {len(runs)}번, {time.perf_counter() - begin:.0f}초. 근거: {', '.join(dict.fromkeys(local(words)))}")


if __name__ == "__main__":
    main()
