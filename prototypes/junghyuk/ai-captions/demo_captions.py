"""시험 서버의 자막 버튼이 부르는 프로그램. Gemini로 대사와 효과음을 같이 만들어 한 파일로 합친다. 배경음악은 아직 없다.

python demo/server.py 영상.mp4 --title "제목" --maker 이_파일의_위치

받는 줄: {"id": 영상번호, "video": 영상, "out": 결과.json} / 답하는 줄: "@@ok" 또는 "@@이유"
영상의 소리가 구글로 간다. gemini.py의 MAY_SEND에 없는 영상은 보내지 않고 이유를 답한다.
"""

import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import quick_sfx as Q
import transcribe as W

SLOW = None  # vod_captions.py가 넣는다. 있으면 효과음을 Q 대신 이것으로 만든다
W.G.DATA /= "demo"  # 채점에 쓰는 대사 파일(영상이름.transcribe.json)을 덮어쓰지 않게 따로 둔다. 키와 저장된 답은 그대로 같이 쓴다


def effects(sound: Path, got: dict) -> None:
    """효과음 자막을 got에 담는다. 실패해도 대사 자막은 내보내야 해서 이유만 남긴다."""
    try:
        got |= Q.make(sound, W.G.read_key())
    except (Exception, SystemExit) as e:
        got["errors"] = [str(e) or type(e).__name__]


def join(track: dict, rows: list[dict]) -> dict:
    """대사 자막에 효과음 줄을 넣고 시각 순서로 번호를 다시 매긴다. 화면은 cueType을 보고 두 줄로 나눠 그린다."""
    same = {"version": 1, "layer": 0, "cueType": "sfx", "speaker": None, "style": "default"}
    cues = track["cues"] + [same | {"startMs": r["startMs"], "endMs": r["endMs"], "text": r["text"]} for r in rows]
    return track | {"cues": [c | {"id": i} for i, c in enumerate(sorted(cues, key=lambda c: c["startMs"]), 1)]}


def make(job: dict) -> None:
    video, sounds, begin = Path(job["video"]), {}, time.perf_counter()
    if video.stem not in W.G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    with tempfile.TemporaryDirectory(dir=W.G.DATA) as folder:
        # 소리는 한 번만 꺼내 같이 쓴다. 다른 프로세스에서 꺼내야 끝난 뒤 램이 비워진다
        sound = Path(folder, video.stem + ".pcm")
        out = subprocess.run([sys.executable, "-B", Path(__file__).with_name("sound.py"), video, sound], capture_output=True, encoding="utf-8", errors="replace")
        if out.returncode:
            raise SystemExit("영상에서 소리를 꺼내지 못함: " + (out.stderr.strip().splitlines() or ["까닭 모름"])[-1])
        if SLOW:  # 대사를 같이 읽혀야 해서 대사 다음에 부른다. 효과음이 실패하면 자막도 내지 않는다. 다시 누르면 남은 것만 보낸다
            W.main(sound)
            sounds = SLOW(sound)
        else:
            beside = threading.Thread(target=effects, args=(sound, sounds))
            beside.start()
            try:
                W.main(sound)
            finally:
                beside.join()
    from extract import save, to_json  # 화면이 읽는 자막 형식(I3). 부르면 램을 19MB 더 써서 얌넷이 꺼진 뒤에 부른다. Whisper는 켜지지 않는다

    words = json.loads((W.G.DATA / f"{video.stem}.transcribe.json").read_text(encoding="utf-8"))
    rows = sounds.get("rows", [])
    save(Path(job["out"]), json.dumps(join(to_json(job["id"], W.to_lines(words), 1), rows), ensure_ascii=False))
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
