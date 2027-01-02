"""시험 서버의 자막 버튼이 부르는 프로그램. Gemini로 대사와 효과음을 같이 만들어 한 파일로 합친다. 배경음악은 아직 없다.

python demo/server.py demo-drama.mp4 --title "제목" --maker 이_파일의_위치

받는 줄: {"id": 영상번호, "video": 영상, "out": 결과.json, "category": 분류(없어도 됨)} / 답하는 줄: "@@ok" 또는 "@@이유"
영상의 소리가 구글로 간다(CAPTION_AI가 bedrock이면 AWS로 간다). gemini.py의 MAY_SEND에 없는 영상은 보내지 않고 이유를 답한다.
"""

import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import line_breaks as B
import quick_sfx as Q
import transcribe as W
from dialogue import settle
from sound import BAD_VIDEO, NO_SOUND

SLOW = None  # 있으면 대사 다음에 이것으로 효과음을 만든다. vod_captions.py의 느린 방법이 쓴다
SOUNDS, AFTER = None, None  # vod_captions.py가 바꾼다. 효과음을 만드는 것(없으면 Q.make)과, 대사와 효과음이 다 된 뒤에 할 일(단어 파일, 효과음)
W.G.DATA /= "demo"  # 채점에 쓰는 대사 파일(영상이름.transcribe.json)을 덮어쓰지 않게 따로 둔다. 키와 저장된 답은 그대로 같이 쓴다

SHAKY = "AI가 만든 자막 (검수 전, 잘못 들은 곳이 많을 수 있음)"  # 영상 아래에 뜨는 글. 듣지 못하는 사람은 틀린 자막을 알아채기 어려워서 미리 알린다


# to_json과 save는 영상-자막뽑기/extract.py와 같다. 거기서 부르면 av와 numpy가 따라와 램을 19MB 더 쓰고, 그 폴더가 없으면 멈춘다
def to_json(video_id: str, lines: list[tuple[int, int, str]], version: int) -> dict:
    """I3 형식. "(이름) 문구"로 시작하는 줄은 말한 사람을 speaker로 뺀다."""
    cues = []
    for i, (start, end, text) in enumerate(lines, 1):
        who = re.match(r"\(([^)]+)\)\s*(.+)", text)
        cues.append({
            "id": i, "version": 1, "startMs": start, "endMs": end, "layer": 0, "cueType": "dialogue",
            "speaker": who[1] if who else None, "text": who[2] if who else text, "style": "default",
        })  # fmt: skip
    return {
        "schemaVersion": 1, "videoId": video_id, "trackId": 1, "version": version,
        "aiGenerated": True, "reviewed": False, "credit": "AI가 만든 자막 (검수 전)",
        "usedFonts": ["pretendard"], "styles": {"default": {"fontKey": "pretendard", "fontScale": 0.045}},
        "cues": cues,
    }  # fmt: skip


def save(path: Path, data: str) -> None:
    """다 쓴 뒤에 이름을 바꾼다. 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다."""
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(data, encoding="utf-8")
    temp.replace(path)


def effects(sound: Path, got: dict, category: str | None = None) -> None:
    """효과음 자막을 got에 담는다. 실패해도 대사 자막은 내보내야 해서 이유만 남긴다."""
    try:
        got |= (SOUNDS or Q.make)(sound, W.G.read_key(), category=category)
    except (Exception, SystemExit) as e:
        got["errors"] = [str(e) or type(e).__name__]
        if isinstance(e, W.G.Stop):  # 다시 해 볼 것인지까지 넘긴다
            got["stop"] = e


def join(track: dict, rows: list[dict]) -> dict:
    """대사 자막에 효과음 줄을 넣고 시각 순서로 번호를 다시 매긴다. 화면은 cueType을 보고 두 줄로 나눠 그린다.

    자막 형식(I3)의 규칙대로 줄마다 1초는 보이게 한다. 다음 줄이 바로 이어지면 두 줄이 잠깐 같이 보인다.
    """
    same = {"version": 1, "layer": 0, "cueType": "sfx", "speaker": None, "style": "default"}
    cues = track["cues"] + [same | {"startMs": r["startMs"], "endMs": r["endMs"], "text": r["text"]} | ({"important": True} if r.get("important") else {}) | ({"cueType": "bgm", "layer": 1} if r.get("group") == "music" else {}) for r in rows]  # 음악은 I3의 배경음악이다
    return track | {"cues": [c | {"id": i, "endMs": max(c["endMs"], c["startMs"] + W.LEAST_MS)} for i, c in enumerate(sorted(cues, key=lambda c: c["startMs"]), 1)]}


def talk(video_id: str, words: list[dict]) -> dict:
    """받아쓴 단어 → 대사만 있는 자막. dialect.py도 다시 받아쓴 단어로 부른다."""
    lines = W.to_lines(words)
    track = to_json(video_id, lines, 1)
    try:
        for cue, row in zip(track["cues"], B.timed(lines, words)):
            cue["words"] = row[-len(cue["text"].split()) :]  # 말한 사람을 뺀 줄은 앞의 이름을 버린다
    except ValueError as e:  # 한 글자씩 보기만 못 쓴다. 대사 자막은 그대로 낸다
        print(f"단어의 시각을 넣지 못함: {e}", flush=True)
    for cue, turn in zip(track["cues"], W.turns(words, lines)):
        if turn:
            cue["turn"] = True
    settle(track["cues"], words)
    if any(w.get("shaky") for w in words):  # bedrock.py의 heard
        track["credit"] = SHAKY
    return track


def make(job: dict) -> None:
    video, sounds, begin = Path(job["video"]), {}, time.perf_counter()
    if video.stem not in W.G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    with tempfile.TemporaryDirectory(dir=W.G.DATA) as folder:
        # 소리는 한 번만 꺼내 같이 쓴다. 다른 프로세스에서 꺼내야 끝난 뒤 램이 비워진다. job에 sound가 있으면 거기에 남겨서 다듬을 때도 쓴다
        sound = Path(job.get("sound") or Path(folder, video.stem + ".pcm"))
        out = subprocess.run([sys.executable, "-B", Path(__file__).with_name("sound.py"), video, sound], capture_output=True, encoding="utf-8", errors="replace")
        if out.returncode:
            code = {NO_SOUND: "no_audio", BAD_VIDEO: "bad_video"}.get(out.returncode)
            raise W.G.Stop("영상에서 소리를 꺼내지 못함: " + (out.stderr.strip().splitlines() or ["까닭 모름"])[-1], code or "failed", again=code is None)
        if SLOW:  # 대사를 같이 읽혀야 해서 대사 다음에 부른다. 효과음이 실패하면 자막도 내지 않는다. 다시 누르면 남은 것만 보낸다
            W.main(sound)
            sounds = SLOW(sound)
        else:
            beside = threading.Thread(target=effects, args=(sound, sounds, job.get("category")))
            beside.start()
            try:
                W.main(sound)
            finally:
                beside.join()
            if AFTER:
                AFTER(W.G.DATA / f"{video.stem}.transcribe.json", sounds)

    words = W.smooth(json.loads((W.G.DATA / f"{video.stem}.transcribe.json").read_text(encoding="utf-8")))
    rows = sounds.get("rows", [])
    track = talk(job["id"], words)
    save(Path(job["out"]), json.dumps(join(track, rows), ensure_ascii=False))
    print(f"대사와 효과음 {time.perf_counter() - begin:.1f}초, 효과음 {len(rows)}개", *(f"효과음 일부 실패: {e}" for e in dict.fromkeys(sounds.get("errors", []))), sep="\n", flush=True)


def serve() -> None:
    W.G.DATA.mkdir(exist_ok=True)
    for line in sys.stdin:
        try:
            make(json.loads(line))
            print("@@ok", flush=True)
        except (Exception, SystemExit) as e:  # transcribe.py는 보내면 안 되는 영상과 실패한 조각을 SystemExit로 알린다
            print("@@" + (" ".join(str(e).split()) or type(e).__name__), flush=True)


if __name__ == "__main__":
    serve()
