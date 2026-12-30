"""화면 자막에 말이 이미 다 적혀 있는 대사 줄에 "onScreen": true를 붙인다. 화면은 이 줄을 그리지 않고, 대본과 자막 파일에는 그대로 둔다.

python screen_text.py <영상> <자막.json>

줄이 나오는 동안의 화면 4~6장을 한 장으로 붙여 줄과 함께 구글에 보낸다. 화면 자막이 요약이거나 없으면 붙이지 않는다.
앞줄과 뒷줄이 모두 화면에 없으면 그 줄에도 붙이지 않는다. 제작자는 말을 다 적는 구간과 요약만 적는 구간을 나눠 쓴다.
답이 없거나 실패한 줄에도 붙이지 않는다. 그래서 요청이 실패해도 자막이 하나 더 보일 뿐, 말이 빠지지 않는다.
한 요청에 한 줄만 묻는다. 세 줄을 한 장에 붙이면 요청은 3분의 1이지만, 내야 할 줄의 확률이 0.707까지 올라 문턱에 가까워진다.
효과음 만들기와 같은 모델을 쓰므로 자막을 다 만든 다음에 돌린다. 같이 돌리면 1분 토큰 한도를 넘는다.
"""

import base64
import json
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import numpy as np

import quick_sfx as Q

SURE = 0.75  # "말이 화면 자막에 다 있다"는 확률이 이 이상이면 붙인다
NEAR = 0.5  # 앞줄이나 뒷줄 가운데 하나는 확률이 이 이상이어야 붙인다. 요약 자막이 말과 거의 같은 줄 2개를 잘못 숨겨서 넣었다. 여섯 영상에서 이웃이 이 이상인 내야 할 68줄의 가장 높은 확률은 0.47이다
WIDE = 480  # 사진 한 칸의 너비
ONE = 1600  # 요청 하나가 쓰는 토큰을 넉넉히 잡은 값. 한 줄이 평균 1,325이고, 그중 사진이 1,080~1,100이다
ASK = (
    'Every name, number, verb and negation in this spoken line is written in the subtitles that the video\'s editor put on these frames: "{}" '
    "The subtitles of several frames may add up to the line, missing filler words are fine, and small spelling differences are fine because the line comes from speech recognition. "
    "It is false when the subtitles only summarize, reword or cover part of the line, or when the words are only in a document, notes being typed, a chat, a game menu, a table, a sign or a logo."
)


def times(start: int, end: int) -> list[float]:
    """화면을 뽑을 때(초). 한 줄 동안 화면 자막이 두세 번 바뀌므로 고르게 4장, 4초가 넘으면 6장을 뽑는다."""
    n = 6 if end - start > 4000 else 4
    a, z = start + 50, max(start + 60, end - 50)
    return [(a + (z - a) * k / (n - 1)) / 1000 for k in range(n)]


def png(tiles: list[np.ndarray]) -> bytes:
    """화면들을 두 칸씩 붙인 사진 한 장."""
    import av

    img = np.vstack([np.hstack(tiles[k : k + 2]) for k in range(0, len(tiles), 2)])
    c = av.CodecContext.create("png", "w")
    c.width, c.height, c.pix_fmt, c.time_base = img.shape[1], img.shape[0], "rgb24", 1
    return b"".join(bytes(p) for p in [*c.encode(av.VideoFrame.from_ndarray(img, "rgb24")), *c.encode(None)])


def photos(video: Path, cues: list[dict]) -> Iterator[tuple[dict, bytes]]:
    """줄마다 (줄, 사진). 영상은 앞에서부터 한 번만 훑고, 램에는 지금 모으는 줄의 화면만 둔다."""
    import av

    want = sorted((t, i, k) for i, c in enumerate(cues) for k, t in enumerate(times(c["startMs"], c["endMs"])))
    tiles, n = {}, 0
    with av.open(str(video)) as box:
        # 그냥 두면 코어 수만큼 스레드를 켜서 램이 169MB가 된다. 2개면 134MB다 (코어 16개인 PC에서 잼)
        box.streams.video[0].codec_context.thread_count, box.streams.video[0].codec_context.thread_type = 2, "AUTO"
        zero = (box.start_time or 0) / av.time_base  # 0초부터 시작하지 않는 파일이 있다
        for f in box.decode(video=0):
            small = None
            while n < len(want) and f.time - zero >= want[n][0] - 0.02:
                _, i, k = want[n]
                if small is None:
                    small = photo(f, WIDE)
                tiles.setdefault(i, {})[k] = small
                n += 1
                if len(tiles[i]) == len(times(cues[i]["startMs"], cues[i]["endMs"])):
                    yield cues[i], png([x for _, x in sorted(tiles.pop(i).items())])
            if n == len(want):
                return


def photo(f, wide: int):
    """화면 한 장을 너비 wide의 그림으로. 휴대전화로 돌려 찍은 영상은 누운 그림에 "이만큼 돌려서 보여 줘"라는 값만 붙어 있어서, 여기서 바로 세운다."""
    import numpy as np

    turn = round((getattr(f, "rotation", 0) or 0) / 90) % 4  # 90도 단위. 값이 양수면 시계 반대 방향이다
    w, h = (f.height, f.width) if turn % 2 else (f.width, f.height)
    high = wide * h // w // 2 * 2
    flat = f.reformat(*((high, wide) if turn % 2 else (wide, high)), "rgb24").to_ndarray()
    return np.ascontiguousarray(np.rot90(flat, turn))


def question(text: str, photo: bytes) -> dict:
    lead = f'Frames from a Korean video, in order from left to right and top to bottom, taken while one line is spoken. The line was written down by speech recognition: "{text}"'
    return {
        "model": Q.SHARP,
        "input": [{"type": "text", "text": lead}, {"type": "image", "data": base64.b64encode(photo).decode(), "mime_type": "image/png"}],
        "questions": {"all": {"type": "noul", "instructions": ASK.format(text)}},
    }


def onscreen(sure: list[float]) -> list[bool]:
    """줄마다 숨겨도 되는지. 말이 화면에 다 있고, 앞줄이나 뒷줄도 화면에 있을 때만 숨긴다."""
    side = [0, *sure, 0]
    return [p >= SURE and max(side[i], side[i + 2]) >= NEAR for i, p in enumerate(sure)]


def mark(video: Path, track: dict, key: str) -> dict:
    """대사 줄에 표시를 붙인다. {"asked", "marked", "tokens", "errors"}를 돌려준다."""
    talk = sorted((c for c in track["cues"] if c["cueType"] == "dialogue"), key=lambda c: c["startMs"])
    for c in talk:
        c.pop("onScreen", None)
    got, used, sure = {"asked": 0, "marked": 0, "tokens": 0, "errors": []}, [], {}
    for cue, photo in photos(video, talk):
        while sum(n for at, n in used if at > time.monotonic() - 60) > Q.BUDGET - ONE:
            time.sleep(0.5)
        at = time.monotonic()
        d = Q.send(question(cue["text"], photo), key, time.perf_counter() + 2 * Q.WAIT)
        reply = d.get("reply", {})
        n = reply.get("usage", {}).get("total_tokens", ONE)
        used.append((at, n))
        got["asked"] += 1 + d.get("again", 0)
        got["tokens"] += n
        sure[id(cue)] = reply.get("answers", {}).get("all", {}).get("noul", 0)
        if "error" in d:
            got["errors"].append(d["error"])
    # 겹친 줄은 사진이 늦게 모일 수 있어서, 답을 다 받은 뒤에 줄 순서대로 이웃을 본다. 답이 없는 줄은 0이다
    for cue, hide in zip(talk, onscreen([sure.get(id(c), 0) for c in talk])):
        if hide:
            cue["onScreen"] = True
            got["marked"] += 1
    return got


def main() -> None:
    video, path = map(Path, sys.argv[1:3])
    if video.stem not in Q.G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    begin, track = time.perf_counter(), json.loads(path.read_text(encoding="utf-8"))
    lines = sum(c["cueType"] == "dialogue" for c in track["cues"])
    Q.note(Q.SHARP, lines)  # 보내기 전에 적는다. 중간에 꺼져도 오늘 쓴 횟수가 장부에 남는다
    got = mark(video, track, Q.G.read_key())
    temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
    temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)
    print(f"대사 {lines}줄 중 {got['marked']}줄이 화면에 이미 있음. 요청 {got['asked']}번, 토큰 {got['tokens']}, {time.perf_counter() - begin:.0f}초")
    for e in dict.fromkeys(got["errors"]):
        print("  실패", got["errors"].count(e), e)


if __name__ == "__main__":
    main()
