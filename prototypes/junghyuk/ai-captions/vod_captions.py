"""VOD용 자막. 효과음이 대사와 비슷한 때에 나온다. 드라마 한 편(6분 23초)에 효과음이 5~6초 걸린다.

python demo/server.py demo-drama.mp4 --title "제목" --maker 이_파일의_위치

효과음은 quick_sfx.py로 찾는다. 빠른 모델에게 세 번 나눠 묻는 방법이다. 일부가 실패하면 1분 한도가 빈 뒤 한 번 더 묻고, 그래도 하나도 못 받으면
대사만 내지 않고 까닭을 알린다. 대사만 나오면 보는 사람은 소리가 없었던 것으로 알기 때문이다. 긴 대사를 끊을 자리(line_odds.py)도 여기서 묻는다.

느린 방법은 "python vod_captions.py --slow"로 남겨 두었다. 느린 모델이 TAKES번 듣고 찾은 소리를, 빠른 모델이 하나씩 다시 들어 확인한 것만 낸다.
드라마 한 편에 7분 28초가 걸렸는데, 지금 내는 소리 종류로 세면 찾은 중요한 소리의 수가 빠른 방법과 같았다(2026-12-24, 세 편에서 11개 중 8개).
느린 모델의 무료 한도는 하루 20번이고 한 편에 9번을 보낸다. 구글이 바쁘다고 거절한 것도 횟수에 들어간다.
"""

import json
import re
import statistics
import sys
import time
from pathlib import Path

import demo_captions as D
import line_odds as O

N, Q, G = D.Q.N, D.Q, D.Q.G

SPARE = 2000  # 쿵 소리를 되묻는 몫. make가 세지 않는 토큰이라 끊을 자리를 묻기 전에 빼 둔다
PART = 11 * 60_000  # 한 번에 묻는 영상의 길이(ms). 드라마 6분 23초의 1단계가 토큰 26,145개라, 1분 한도 50,000개에 11분이 들어간다. 더 길면 나눠서 1분씩 기다린다
LIVE_PART = 90_000  # 라이브가 켜져 있을 때 한 번에 묻는 길이(ms). 라이브가 1분에 24번을 다 보내도 첫 단계의 한도를 넘지 않는다. 10분 영상이 1분에서 약 7분으로 늦어진다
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


SILENT = "빠른 모델이 확인에 답하지 않은 소리가 있습니다. 1분 뒤 다시 눌러 주세요. 느린 모델의 답은 저장되어 있습니다."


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
        raise SystemExit(SILENT)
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


def better_lines(path: Path, key: str, spent: int = 0) -> None:
    """대사의 단어 파일에 끊을 자리의 확률을 더해 둔다. 실패해도 자막은 낱말 규칙으로 나온다."""
    try:
        words, bad = O.add(json.loads(path.read_text(encoding="utf-8")), key, spent)
        path.write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:
        bad = [str(e) or type(e).__name__]
    for e in dict.fromkeys(bad):
        print(f"끊을 자리를 묻지 못한 문장이 있음: {e}", flush=True)


def swift(sound: Path, key: str, category: str | None = None) -> dict:
    """소리 → 효과음 자막. 답이 하나라도 빠지면 1분 한도가 빈 뒤 그 부분을 처음부터 한 번 더 묻고, 덜 빠진 쪽을 쓴다."""
    if not Q.rule_of(category).sounds:
        print(f"{category} 영상이라 대사만 냅니다", flush=True)
        return {"rows": [], "errors": [], "spent": 0}
    if Q.A.ON:  # 구글에 묻지 않는다. 효과음은 다듬을 때 sure_sfx.py가 더하고, 여기서는 먹방인지만 본다
        return {"rows": [], "errors": [], "spent": 0, "meal": Q.meal(N.listen(sound) or {})}
    slots, rows, errors, yam, got, meal = Q.cut(G.loudness(sound)), [], [], None, {}, False
    while slots:
        long = LIVE_PART if Q.on_air() else PART - slots[0][0] % PART
        part = [s for s in slots if s[0] < slots[0][0] + long]
        slots = slots[len(part) :]
        tries = []
        while len(tries) < 2 and not (tries and (not tries[-1]["errors"] or any(G.DAILY.search(e) for e in tries[-1]["errors"]))):  # 하루 한도는 기다려도 비지 않는다
            time.sleep(Q.rest())  # 바로 앞에 다른 영상을 만들었으면 한도가 빌 때까지 기다린다. 그냥 보내면 거절되어 효과음이 빠진다
            tries.append(Q.make(sound, key, part, yam, category))  # 얌넷은 첫 번째에 구글과 함께 한 번만 돌린다
            yam = tries[-1]["yam"] or yam
        got = min(tries, key=lambda t: len(t["errors"]))
        if len(got["errors"]) >= got["asked"]:
            raise G.stop_for(f"효과음을 듣지 못했습니다. 1분 뒤 다시 눌러 주세요: {got['errors'][0]}", got["errors"])
        rows += got["rows"]
        errors += got["errors"]
        if yam and Q.meal(yam):
            print("먹방이라 대사만 냅니다", flush=True)
            meal = True
            break  # 뒷부분도 묻지 않는다
        got = tries[-1]  # 한도는 마지막에 보낸 것부터 센다
    return {"rows": rows, "errors": errors, "spent": got["tokens"][Q.SHARP] if got else 0, "meal": meal}


def finish(path: Path, sounds: dict) -> None:
    """대사와 효과음이 다 된 뒤에 부른다. 효과음을 못 만들었으면 멈추고, 만들었으면 남은 1분 한도로 끊을 자리를 묻는다."""
    if "rows" not in sounds:
        raise sounds.get("stop") or SystemExit(sounds["errors"][0])
    if not Q.A.ON:  # Bedrock 버전은 낱말 규칙으로 끊는다
        better_lines(path, N.read_key(), sounds["spent"] + SPARE)


def make(sound: Path) -> dict:
    srt = G.DATA / f"{sound.stem}.transcribe.srt"
    speech, words, key = N.read_srt(srt), json.loads(srt.with_suffix(".json").read_text(encoding="utf-8")), N.read_key()
    *takes, yam, _ = G.together(lambda work: work(), [lambda take=take: find(sound, speech, key, take) for take in range(TAKES)] + [lambda: N.listen(sound), lambda: better_lines(srt.with_suffix(".json"), key)])
    bad, takes = [t for t in takes if isinstance(t, str)], [t for t in takes if not isinstance(t, str)]
    if not takes:
        raise SystemExit(bad[0])
    if bad:  # 한 벌만으로도 드라마의 중요한 소리 11개 중 8개를 찾는다. 하루 한도가 다 찼다고 자막을 못 내는 것보다 낫다
        print(f"느린 모델의 답 {TAKES}벌 중 {len(takes)}벌로 만듦: {bad[0]}", flush=True)
    for take in takes:
        N.hide_quiet(take, sound, words)
        N.hide_unheard(take, yam or {})  # 얌넷이 멈추면 이 거르기만 빠진다. 빠른 모델의 확인은 그대로 한다
    rows = confirm(sound, Q.only(gather(takes)), key)  # 내지 않을 소리는 확인도 묻지 않는다
    if any(r["group"] in Q.DOUBT for r in rows):
        time.sleep(Q.rest())  # 바로 앞의 확인이 1분 한도를 많이 썼다
    rows, failed = Q.really(sound, rows, key, time.perf_counter() + Q.TOTAL)
    if failed:
        raise SystemExit(SILENT)
    return {"rows": rows}


if __name__ == "__main__":
    if "--slow" in sys.argv:
        D.SLOW = make
    else:
        D.SOUNDS, D.AFTER = swift, finish
    D.serve()
