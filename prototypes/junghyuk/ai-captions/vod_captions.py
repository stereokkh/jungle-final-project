"""VOD용 자막. 시간이 걸려도 덜 놓치고 덜 틀리게 만든다. 느린 모델이 TAKES번 듣고 찾은 소리를, 빠른 모델이 하나씩 다시 들어 확인한 것만 낸다.

python demo/server.py 영상.mp4 --title "제목" --maker 이_파일의_위치

느린 모델은 들을 때마다 조금씩 다른 소리를 놓친다. 그래서 세 번의 답을 모은다. 틀린 것은 세 번 다 똑같이 틀리기도 해서, 귀가 다른 빠른 모델에게
"여기서 이 소리가 나는가"를 콕 집어 묻는다. 빠른 모델이 스스로 찾은 소리는 내지 않는다. 같은 귀로 다시 들으면 똑같이 틀려서 확인할 수 없기 때문이다.
나머지(대사, 합치기, 답하는 방식)는 demo_captions.py와 같다. 몇 초 만에 만들려면 demo_captions.py를 쓴다.
느린 모델의 무료 한도는 하루 20번이고 한 편에 9번을 보낸다. 그래서 하루에 두 편이다. 구글이 바쁘다고 거절한 것도 횟수에 들어간다.
"""

import json
import re
import statistics
import time
from pathlib import Path

import demo_captions as D

N, Q, G = D.Q.N, D.Q, D.Q.G

TAKES, APART = 3, 65  # 느린 모델이 듣는 횟수와 그 사이(초). 1분에 5번까지라 한 번에 3개씩 띄워 보낸다
YES = 0.75  # 콕 집어 물었을 때 "그 소리가 난다"고 한 확률의 평균이 이 이상이면 낸다. 드라마 한 편으로 정한 임시값
VIEWS = tuple((before, after, late) for late in (0, 150) for before, after in ((300, 1500), (500, None), (1500, None)))  # 확인할 때 들려주는 자리(ms): 시작 앞 before부터, 시작 뒤 after까지(None이면 소리 끝에서 before 뒤까지). late만큼 옮겨 한 번 더 듣는다
LONGEST = 8000  # 확인할 때 들려주는 가장 긴 소리(ms)
NEAR = 1000  # 같은 소리로 보는 거리(ms)
# 숨소리 앞에 꾸미는 말이 둘이면 앞의 감정 말을 뗀다. 숨소리만으로 감정을 짐작한 말은 들어 보니 거의 맞지 않았다. shortcut: 저장된 답에 나온 말만 안다, 새 말이 나오면 더한다
FEEL = re.compile(r"^(겁에 질려|긴장\S*( 듯)?|놀라\S*|떨리며|\S+ 듯|\S+고) (?!한?숨)")
TRIES, REST = 2, 120  # 느린 모델의 답이 빠졌을 때 다시 묻는 횟수와 그 전에 쉬는 시간(초)


def near(a: dict, b: dict) -> bool:
    return a["group"] == b["group"] and a["startMs"] < b["endMs"] + NEAR and b["startMs"] < a["endMs"] + NEAR


def plain(text: str) -> str:
    """"긴장해서 떨리는 숨소리"를 "떨리는 숨소리"로 줄인다."""
    return FEEL.sub("", text.replace("헉 하고 ", "")) if "숨" in text else text


def gather(takes: list[list[dict]]) -> list[dict]:
    """느린 모델의 답 여러 벌을 하나로 모은다. 같은 소리는 한 줄로 만들고 시각은 가운데값을 쓴다."""
    same: list[list[dict]] = []
    for r in (r for take in takes for r in take if r["show"] and r["group"] != "none"):
        rows = next((rows for rows in same if near(rows[0], r)), None)
        if rows is None:
            same.append(rows := [])
        rows.append(r)
    out = []
    for rows in same:
        start, end = (int(statistics.median(r[k] for r in rows)) for k in ("startMs", "endMs"))
        out.append(rows[0] | {"startMs": start, "endMs": max(end, start + 500), "text": plain(rows[0]["text"])})
    return sorted(out, key=lambda r: r["startMs"])


def point(sound: Path, row: dict, view: tuple[int, int | None, int]) -> dict:
    """콕 집어 묻는 요청 하나. 자막의 묶음에 드는 소리가 그 자리에서 나는지만 묻는다."""
    before, after, late = view
    start = row["startMs"] + late
    a = max(0, start - before)
    b = min(start + after if after else row["endMs"] + before, a + LONGEST, sound.stat().st_size // 2 * 1000 // G.SR)
    kinds = [k for k, (_, names) in Q.NAMES.items() if row["group"] in {g for _, _, g in names}]
    lead = {"type": "text", "text": "A short recording from a video. Speech and background music may be present."}
    asks = {k: {"type": "noul", "instructions": f"It has the sound effect of {Q.NAMES[k][0]}, not just speech, breathing or music."} for k in kinds}
    return {"model": Q.SHARP, "input": [lead, Q._clip(sound, a, b)], "questions": asks}


def confirm(sound: Path, rows: list[dict], key: str) -> list[dict]:
    """빠른 모델이 VIEWS의 자리마다 다시 들어, "난다"의 평균이 YES 이상인 줄만 남긴다."""
    jobs = [(i, view) for i in range(len(rows)) for view in VIEWS]
    time.sleep(Q.rest())
    Q.note(Q.SHARP, len(jobs))
    heard: list[list[float]] = [[] for _ in rows]

    def lane(mine: list[tuple]) -> None:
        for i, view in mine:
            reply = Q.send(point(sound, rows[i], view), key, time.perf_counter() + Q.TOTAL).get("reply")
            if reply:
                heard[i].append(max(a["noul"] for a in reply["answers"].values()))

    G.together(lane, [jobs[::2], jobs[1::2]])  # 두 줄로 나눠 보내면 1초에 3번 안쪽이라 몰렸다고 거절되지 않는다
    if any(len(h) * 2 < len(VIEWS) for h in heard):
        raise SystemExit("빠른 모델이 확인에 답하지 않은 소리가 있습니다. 1분 뒤 다시 눌러 주세요. 느린 모델의 답은 저장되어 있습니다.")
    return [r for r, h in zip(rows, heard) if statistics.mean(h) >= YES]


def find(sound: Path, speech: list[dict], key: str, take: int) -> list[dict] | str:
    """느린 모델이 한 번 듣고 찾은 효과음, 또는 못 만든 까닭. 받은 부분은 저장되어 다시 물을 때 빠진 것만 보낸다."""
    places = N.cut_all(sound)
    time.sleep(take * APART)
    for left in range(TRIES, -1, -1):
        got = N.name_all(sound, places, speech, key, N.FREE[0], take=take)
        bad = [b["error"] for b in got["batches"] if "error" in b]
        if not bad:
            return got["rows"]
        if any("per day" in e for e in bad):
            return "느린 모델의 하루 무료 횟수를 다 썼습니다. 오후 5시에 다시 찹니다. 그때 누르면 빠진 부분만 보냅니다."
        if left:
            time.sleep(REST)
    return f"느린 모델이 답하지 않았습니다. 다시 누르면 빠진 부분만 보냅니다: {bad[0]}"


def make(sound: Path) -> dict:
    srt = G.DATA / f"{sound.stem}.transcribe.srt"
    speech, words, key = N.read_srt(srt), json.loads(srt.with_suffix(".json").read_text(encoding="utf-8")), N.read_key()
    *takes, yam = G.together(lambda work: work(), [lambda take=take: find(sound, speech, key, take) for take in range(TAKES)] + [lambda: N.listen(sound)])
    bad, takes = [t for t in takes if isinstance(t, str)], [t for t in takes if not isinstance(t, str)]
    if not takes:
        raise SystemExit(bad[0])
    if bad:  # 한 벌만으로도 드라마의 중요한 소리 11개 중 8개를 찾는다. 하루 한도가 다 찼다고 자막을 못 내는 것보다 낫다
        print(f"느린 모델의 답 {TAKES}벌 중 {len(takes)}벌로 만듦: {bad[0]}", flush=True)
    for take in takes:
        N.hide_quiet(take, sound, words)
        N.hide_unheard(take, yam or {})  # 얌넷이 멈추면 이 거르기만 빠진다. 빠른 모델의 확인은 그대로 한다
    return {"rows": confirm(sound, gather(takes), key)}


if __name__ == "__main__":
    D.SLOW = make
    D.serve()
