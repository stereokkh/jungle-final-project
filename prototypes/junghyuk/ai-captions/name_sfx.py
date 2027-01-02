"""영상 소리 전체를 짧게 잘라 Gemini에 보내 효과음 자막을 만든다.

듣고 이름을 붙이는 일은 Gemini가 한다. 얌넷(yamnet.py)은 Gemini가 잘못 들은 자막을 거르는 데만 쓰고, 답을 기다리는 동안 따로 켰다가 끈다.
막힌 요청은 실패로 남기고, 다시 실행하면 그 요청만 다시 보낸다.

무료 한도는 요청 횟수로 걸려서, 부분만 보내도 아껴지지 않는다.
대사 자막을 같이 보내므로 transcribe.py를 먼저 돌린다. <영상> 자리에 <영상이름.pcm>을 주면 램을 덜 쓴다.

python name_sfx.py <영상> --plan      보내지 않고 조각 수와 길이만 본다
python name_sfx.py <영상> --limit 1   요청 1번만 보내 본다
python name_sfx.py <영상>             전부 보내고 효과음 자막 목록을 저장한다
python name_sfx.py <영상> --fast      대사까지 합쳐 30초 안이 목표인 설정으로 보낸다. 결과는 다른 파일에 저장한다
python name_sfx.py <영상> --stream    요청 1번만 보내고, 답이 오는 대로 앞부분부터 자막을 저장한다. 끊기면 다시 실행할 때 남은 조각만 보낸다

키, 보내도 되는 영상, 답 저장, 다시 보내기는 gemini.py에 있다.
문서: https://ai.google.dev/gemini-api/docs/audio (2026-12-22 확인)
"""

import argparse
import json
import math
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

import gemini as G
from gemini import MAY_SEND, GeminiError, ask, read_key  # find_place.py도 여기서 가져다 쓴다

sys.dont_write_bytecode = True  # 팀 저장소 폴더에 파일을 남기지 않는다
import labels as L  # noqa: E402

HERE = Path(__file__).parent
FREE = ("gemini-helium", "gemini-3.5-flash-lite", "gemini-4-hydrogen")  # 무료 등급이 있는 모델만 (요금 페이지 2026-12-22)
SHORT, LONG = 4, 8  # 조각 길이(초). 길면 짧은 소리가 묻히고 시각이 흐려진다
REQUESTS = 3  # 영상 하나를 나눠 보내는 횟수. 무료 한도는 하루 20번이다
THINK = "high"
PATIENCE = 900  # 답을 기다리는 가장 긴 시간(초). 구글이 붐빌 때 요청 하나에 298초가 걸렸고 300초에서 두 번 끊겼다 (2026-12-23)
FAST = 5, "low"  # --fast일 때의 REQUESTS와 THINK. gemini-helium 무료 한도가 1분에 5번이라 더 나누면 막혀서 오히려 늦다
QUIET = -6  # 그 영상의 보통 대사보다 이만큼(dB) 넘게 작은 소리는 자막으로 내지 않는다. 드라마 한 편으로 정한 임시값
CALM_MS = 2000  # 앞뒤 이만큼 안에 대사가 없으면 작아도 낸다. 조용한 장면에서는 작은 소리도 들리고, 뒤의 대사가 그 소리를 가리킬 수 있다
UNHEARD = 0.01  # 얌넷이 그 시각에 같은 묶음으로 준 점수가 이보다 낮으면 자막으로 내지 않는다. 드라마 한 편으로 정한 임시값
WIN, HOP = 15600, 7800  # 얌넷이 한 번에 듣는 길이와 다음으로 넘어가는 길이(소리 칸 수)

PROMPT = """청각장애인을 위한 한국어 효과음 자막을 만든다. 영상 하나의 소리를 짧은 조각으로 이어서 잘랐다. 조각마다 주의 깊게 듣고 들리는 효과음을 모두 적는다.

듣기
- 실제로 들리는 소리만 적는다. 대사는 참고용이다. 대사 내용만 보고 소리를 지어내지 않는다.
- 한 조각에 소리가 여러 개면 따로 적는다. 짧고 작은 소리, 대사나 음악에 겹친 소리, 조각 끝에 나는 소리도 놓치지 않는다.
- 말소리와 계속 흐르는 배경음악은 적지 않는다. 음악이 아니라 편집으로 넣은 효과음은 적는다.
- 효과음이 없으면 sounds를 빈 목록으로 둔다. 조각 번호는 하나도 빠뜨리지 않는다.

항목 (이 순서로 정한다)
- heard: 소리 자체가 어떤지 먼저 적는다. 높낮이, 길이, 되풀이, 거친지 맑은지.
- text: 그 소리를 내는 것과 소리를 짧은 한국어 자막으로 적는다. 이름표의 말을 그대로 베끼지 말고 들은 대로 구체적으로 적는다.
- group: 이름표에서 가장 가까운 것. 맞는 것이 없으면 none.
- startSec, endSec: 그 조각의 시작을 0으로 센 초. 소리가 실제로 시작하고 끝나는 때를 0.1초 단위로 적는다. 조각 전체를 적지 않는다.
- show: 자막으로 낼지. 아래 가운데 하나라도 맞으면 true, 아니면 false.
  1) 인물이 그 소리에 반응하거나 대사에서 그 소리를 말한다.
  2) 그 소리로 장면이 바뀌거나 사건이 일어난다.
  3) 긴장이나 놀람을 주려고 넣은 효과음이다.
  4) 누가 오고 가는지, 무엇이 열리고 닫히는지 알려 준다.

이름표: """ + ", ".join(f"{k}={name}" for k, (name, _) in L.GROUPS.items())

SOUND = {
    "heard": {"type": "string"}, "text": {"type": "string"}, "group": {"type": "string", "enum": [*L.GROUPS, "none"]},
    "startSec": {"type": "number"}, "endSec": {"type": "number"}, "show": {"type": "boolean"},
}  # fmt: skip


def _object(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props)}


def _list(item: dict) -> dict:
    return {"type": "array", "items": item}


def _schema(sound: dict) -> dict:
    return _object({"clips": _list(_object({"clip": {"type": "integer"}, "sounds": _list(_object(sound))}))})


SCHEMA = _schema(SOUND)

# --stream은 자막으로 낼 소리만 적게 해서 답을 줄인다. PROMPT를 직접 고치면 저장해 둔 답을 못 쓰게 되어 따로 만든다
LIVE_SCHEMA = _schema({k: v for k, v in SOUND.items() if k not in ("heard", "show")})
LIVE_PROMPT = PROMPT
for _old, _new in (
    ("들리는 효과음을 모두 적는다.", "자막으로 낼 효과음만 적는다."),
    ("조각 번호는 하나도 빠뜨리지 않는다.", "조각 번호는 하나도 빠뜨리지 않고 순서대로 적는다.\n- JSON에 줄바꿈과 들여쓰기를 넣지 않는다."),
    ("항목 (이 순서로 정한다)\n- heard: 소리 자체가 어떤지 먼저 적는다. 높낮이, 길이, 되풀이, 거친지 맑은지.\n", "항목\n"),
    ("- show: 자막으로 낼지. 아래 가운데 하나라도 맞으면 true, 아니면 false.\n", "\n자막으로 낼 효과음 (아래 가운데 하나라도 맞는 것)\n"),
):
    assert LIVE_PROMPT.count(_old) == 1, _old
    LIVE_PROMPT = LIVE_PROMPT.replace(_old, _new)


def __getattr__(name: str):
    """find_place.py와 시험이 쓰는 N.T. 부르면 numpy와 모델 도구까지 따라와서, 찾을 때만 부른다."""
    if name == "T":
        import train_sfx

        return train_sfx
    raise AttributeError(name)


def read_srt(path: Path) -> list[dict]:
    lines = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").replace("\r", "").strip()):
        if not block:  # 말이 없는 영상의 빈 파일
            continue
        t = [int(x) for x in re.findall(r"\d+", block.split("-->")[0])[-4:] + re.findall(r"\d+", block.split("-->")[1])[:4]]
        a, b = ((h * 3600 + m * 60 + s) * 1000 + ms for h, m, s, ms in (t[:4], t[4:]))
        lines.append({"startMs": a, "endMs": b, "text": " ".join(block.split("\n")[2:])})
    return lines


def cut_all(sound: Path) -> list[dict]:
    """영상 전체를 SHORT~LONG초로 자른다. 소리 한가운데가 잘리지 않게 그 사이에서 가장 조용한 곳을 고른다."""
    loud = G.loudness(sound)
    total, clips, a = round(sound.stat().st_size // 2 * 1000 / G.SR), [], 0
    while total - a * 50 > LONG * 1000:
        b = min(range(a + SHORT * 20, a + LONG * 20), key=loud.__getitem__)
        clips.append({"startMs": a * 50, "endMs": b * 50})
        a = b
    return [*clips, {"startMs": a * 50, "endMs": total}]


def join(rows: list[dict], clips: list[dict]) -> list[dict]:
    """조각 경계에서 둘로 나뉜 같은 소리를 하나로 잇는다."""
    cuts = [c["endMs"] for c in clips]
    out: list[dict] = []
    for r in sorted(rows, key=lambda r: (r["startMs"], r["endMs"])):
        same = [o for o in out if o["group"] == r["group"] and (r["group"] != "none" or o["text"] == r["text"])]
        old = next((o for o in same if any(abs(o["endMs"] - c) <= 300 and abs(r["startMs"] - c) <= 300 for c in cuts)), None)
        if old:
            old["endMs"], old["show"] = max(old["endMs"], r["endMs"]), old["show"] or r["show"]
        else:
            out.append(dict(r))
    return out


def hide_quiet(rows: list[dict], sound: Path, words: list[dict], loud: list[float] | None = None) -> list[dict]:
    """대사 가까이에서 난 훨씬 작은 소리를 숨기고(show=False) 숨긴 것을 준다. 되살릴 수 있게 지우지 않고 quiet로 표시한다."""
    db = [10 * math.log10(max(x, 1)) for x in loud or G.loudness(sound)]
    # Gemini는 단어 끝을 다음 단어까지 늘려 적어서 0.5초까지만 말로 본다
    talk = {i for w in words for i in range(w["startMs"] // 50, min(w["endMs"], w["startMs"] + 500) // 50 + 1) if i < len(db)}
    if not talk:  # 비교할 대사가 없다
        return []
    usual, hidden = statistics.median(db[i] for i in talk), []
    for r in rows:
        here = range(max(0, r["startMs"] - 100) // 50, min(len(db), (r["endMs"] + 100) // 50 + 1))
        clean = [db[i] for i in here if i not in talk]
        # 반 넘게 말에 가려졌거나 잴 틈이 0.15초가 안 되면 크기를 믿을 수 없어 그대로 둔다
        near = any(i in talk for i in range((r["startMs"] - CALM_MS) // 50, (r["endMs"] + CALM_MS) // 50 + 1))
        if r["show"] and near and len(clean) >= max(3, len(here) / 2) and max(clean) - usual < QUIET:
            r["show"], r["quiet"] = False, True
            hidden.append(r)
    return hidden


def listen(sound: Path) -> dict | None:
    """얌넷이 창마다 묶음별로 준 점수. 돌리지 못하면 None을 주고 거르지 않는다. Gemini의 답까지 버리지 않기 위함이다."""
    done = subprocess.run([sys.executable, "-B", Path(__file__).with_name("yamnet.py"), sound, "--keep"], capture_output=True, encoding="utf-8", errors="replace")
    if done.returncode:
        print(f"얌넷을 돌리지 못해 거르지 않음: {done.stderr.strip()[-300:]}")
        return None
    return json.loads(done.stdout)


def hide_unheard(rows: list[dict], heard: dict) -> list[dict]:
    """얌넷은 전혀 듣지 못한 자막을 숨기고(show=False) 숨긴 것을 준다. 되살릴 수 있게 지우지 않고 unheard로 표시한다."""
    hidden = []
    for r in rows:
        # Gemini가 적은 시각이 조금 어긋날 수 있어서 바로 앞에서 끝난 창까지 본다
        first, last = (r["startMs"] * G.SR // 1000 - WIN) // HOP, r["endMs"] * G.SR // 1000 // HOP
        # 너무 조용해서 얌넷이 듣지 않은 창(None)과 이름표에 없는 소리(none)는 판단할 수 없어 그대로 둔다
        at = [x for x in heard.get(r["group"], [])[max(0, first) : last + 1] if x is not None]
        if r["show"] and at and max(at) < UNHEARD:
            r["show"], r["unheard"] = False, True
            hidden.append(r)
    return hidden


def _clock(ms: int) -> str:
    return f"{ms // 60000}:{ms % 60000 / 1000:04.1f}"


def build(sound: Path, places: list[dict], first: int, speech: list[dict], model: str) -> dict:
    """요청 하나"""
    talk = "\n".join(f"{_clock(s['startMs'])} {s['text']}" for s in speech)
    parts = [{"type": "text", "text": f"{PROMPT}\n\n영상 전체의 대사 (시각은 영상 기준):\n{talk or '없음'}"}]
    for n, p in enumerate(places, first):
        parts.append({"type": "text", "text": f"조각 {n}: 영상 {_clock(p['startMs'])}~{_clock(p['endMs'])}, 길이 {(p['endMs'] - p['startMs']) / 1000:.1f}초"})
        clip = G.Clip(sound, p["startMs"] * G.SR // 1000, min(p["endMs"] * G.SR // 1000, sound.stat().st_size // 2))
        parts.append({"type": "audio", "data": clip, "mime_type": "audio/wav"})
    return {
        "model": model, "input": parts, "store": False, "generation_config": {"thinking_level": THINK},
        "response_format": {"type": "text", "mime_type": "application/json", "schema": SCHEMA},
    }  # fmt: skip


def build_live(*args) -> dict:
    """build와 같은 소리와 대사를 보내되, 낼 소리만 짧게 답하고 다 만들기 전부터 이어서 보내게 한다."""
    body = build(*args)
    body["input"][0]["text"] = body["input"][0]["text"].replace(PROMPT, LIVE_PROMPT)
    return body | {"stream": True, "generation_config": {"thinking_level": "low"}, "response_format": body["response_format"] | {"schema": LIVE_SCHEMA}}


def _text(reply: dict) -> str:
    return "".join(c["text"] for s in reply["steps"] if s["type"] == "model_output" for c in s["content"] if c["type"] == "text")


def _check(clips: list[dict]) -> None:
    for c in clips:
        for s in c["sounds"]:
            assert isinstance(c["clip"], int) and s["group"] in SOUND["group"]["enum"] and s["text"].strip() and isinstance(s["heard"], str)
            float(s["startSec"]), float(s["endSec"]), bool(s["show"])


def finished(text: str, first: int, last: int) -> list[dict]:
    """덜 온 답의 앞에서부터 다 온 조각만. 모양이 틀렸거나 번호가 first부터 last까지 커지는 순서가 아닌 조각이 나오면 거기서 멈춘다."""
    out, at = [], text.find("[") + 1
    try:
        while at:
            c, at = json.JSONDecoder().raw_decode(text, re.compile(r"[\s,]*").match(text, at).end())
            c = {"clip": c["clip"], "sounds": [{"heard": "", "show": True} | s for s in c["sounds"]]}  # 낼 소리만 적게 했으므로 모두 낸다
            _check([c])
            assert first <= c["clip"] <= last
            out.append(c)
            first = c["clip"] + 1
    except (KeyError, TypeError, ValueError, AssertionError):  # 덜 온 조각도 여기로 온다
        pass
    return out


def read_reply(reply: dict) -> list[dict]:
    try:
        clips = json.loads(_text(reply))["clips"]
        _check(clips)
        return clips
    except (KeyError, TypeError, ValueError, AssertionError):
        raise GeminiError(f"답을 읽을 수 없음 (상태 {reply.get('status') if isinstance(reply, dict) else '?'})") from None


def to_captions(clips: list[dict], places: list[dict], first: int) -> tuple[list[dict], list[int]]:
    """(자막, Gemini가 빠뜨린 조각 번호). 조각 안의 초를 영상 시각으로 바꾸고 조각 밖으로 나가면 자른다."""
    by = {n: p for n, p in enumerate(places, first)}
    out = []
    for c in clips:
        p = by.get(c["clip"])
        for s in c["sounds"] if p else []:
            a, b = round(float(s["startSec"]) * 1000), round(float(s["endSec"]) * 1000)
            time_ = "조각"
            if a > p["endMs"] - p["startMs"] and p["startMs"] <= a <= p["endMs"]:  # 영상 시각으로 답했다
                a, b, time_ = a - p["startMs"], b - p["startMs"], "영상"
            a, b = (min(p["endMs"], max(p["startMs"], p["startMs"] + t)) for t in (a, b))
            if b <= a:  # 시각이 이상하면 조각 전체로 두고 표시한다
                a, b, time_ = p["startMs"], p["endMs"], "모름"
            out.append({"startMs": a, "endMs": b, "cueType": "sfx", "group": s["group"], "text": s["text"].strip(), "heard": s["heard"], "show": s["show"], "source": "gemini", "time": time_})
    return out, sorted(set(by) - {c["clip"] for c in clips})


def name_all(sound: Path, places: list[dict], speech: list[dict], key: str, model: str, limit: int | None = None, take: int = 0) -> dict:
    """묶음마다 Gemini에 묻는다. 실패한 묶음은 자막 없이 error만 남긴다. 여러 번 들을 때는 take를 바꿔야 저장해 둔 답이 아니라 새 답을 받는다."""
    size = -(-len(places) // REQUESTS)
    starts = list(range(0, len(places), size))[:limit]

    def one(i: int) -> dict:
        part = places[i : i + size]
        body = build(sound, part, i + 1, speech, model)
        body["input"][0]["text"] += "\n" * take
        try:
            answer = ask(body, key, read_reply, limit=PATIENCE)
            rows, missing = to_captions(read_reply(answer["reply"]), part, i + 1)
            return {"rows": rows, "missing": missing, "seconds": answer["seconds"], "cached": answer.get("cached", False), "usage": answer["reply"].get("usage")}
        except GeminiError as e:
            return {"rows": [], "missing": [], "error": str(e)}

    begin = time.perf_counter()
    done = G.together(one, starts)
    return {"wall": time.perf_counter() - begin, "batches": done, "rows": join([r for d in done for r in d["rows"]], places)}


def name_live(sound: Path, places: list[dict], speech: list[dict], key: str, model: str, show) -> tuple[list[dict], str | None]:
    """(받은 조각들, 다 받지 못한 까닭). 답에서 조각이 하나 끝날 때마다 show(그때까지의 조각들)를 부른다.

    저장된 답이 끊긴 것이면 그 뒤 조각부터 묻는다. 한 번 돌릴 때 새로 보내는 요청은 1번뿐이다.
    """
    clips: list[dict] = []
    first, last = 1, len(places)

    def read(reply: dict) -> list[dict]:
        part = finished(_text(reply), first, last)
        if not part:
            raise GeminiError(f"답을 읽을 수 없음 (상태 {reply['status']})")
        return part

    while first <= last:
        try:
            answer = ask(build_live(sound, places[first - 1 :], first, speech, model), key, read, lambda text: show(clips + finished(text, first, last)))
        except GeminiError as e:
            return clips, str(e)
        clips += read(answer["reply"])
        first = clips[-1]["clip"] + 1
        if first <= last and not answer.get("cached"):
            return clips, f"조각 {first}부터 오지 않음 (상태 {answer['reply']['status']})"
    return clips, None


def live(o: argparse.Namespace, key: str, sound: Path, places: list[dict], speech: list[dict], words: list[dict]) -> None:
    """답이 오는 대로 그때까지의 자막을 파일에 저장한다. 다 받기 전에는 whole이 false다."""
    out = HERE / f"{o.video.stem}_{o.model}_전체_이어받기.json"
    loud, heard, count, begin = G.loudness(sound), [], 0, time.perf_counter()

    def save(clips: list[dict], whole: bool = False) -> list[dict]:
        rows = join(to_captions(clips, places, 1)[0], places)
        hide_quiet(rows, sound, words, loud)
        if heard and heard[0]:  # 얌넷이 아직 듣는 중이면 다음에 저장할 때 거른다
            hide_unheard(rows, heard[0])
        data = {"video": o.video.stem, "model": o.model, "whole": whole, "yamnet": bool(heard and heard[0]), "wall": time.perf_counter() - begin, "rows": rows}
        half = out.with_suffix(".tmp")  # 화면이 덜 쓴 파일을 읽지 않게 다 쓴 뒤에 바꾼다
        half.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        half.replace(out)
        return rows

    def show(clips: list[dict]) -> None:
        nonlocal count
        if len(clips) == count:
            return
        count = len(clips)
        try:
            rows = save(clips)
        except OSError:  # 파일이 잠깐 잠겨도 답은 계속 받는다. 다음 조각 때 다시 저장한다
            return
        print(f"{time.perf_counter() - begin:5.1f}초: 영상 {_clock(places[clips[-1]['clip'] - 1]['endMs'])}까지 자막 {sum(r['show'] for r in rows)}개", flush=True)

    (clips, why), _ = G.together(lambda work: work(), (lambda: name_live(sound, places, speech, key, o.model, show), lambda: heard.append(listen(sound))))
    rows = save(clips, why is None)
    lost = sorted({*range(1, clips[-1]["clip"] + 1 if clips else 1)} - {c["clip"] for c in clips})
    print(f"빠뜨린 조각 {lost or '없음'}, 자막으로 낼 것 {sum(r['show'] for r in rows)}개, 거른 것 {sum(not r['show'] for r in rows)}개 -> {out.name}")
    if why:
        print(f"다 받지 못함. 다시 실행하면 남은 조각만 보냄 - {why}")


def main() -> None:
    global REQUESTS, THINK
    a = argparse.ArgumentParser()
    a.add_argument("video", type=Path)
    a.add_argument("--plan", action="store_true")
    a.add_argument("--limit", type=int)
    a.add_argument("--fast", action="store_true")
    a.add_argument("--stream", action="store_true")
    a.add_argument("--model", choices=FREE, default=FREE[0])
    o = a.parse_args()
    if o.video.stem not in MAY_SEND:
        raise SystemExit(f"{o.video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    if o.stream and (o.fast or o.limit is not None):
        a.error("--stream은 요청이 늘 1번이라 --fast나 --limit과 같이 쓰지 않습니다.")
    if o.fast:
        REQUESTS, THINK = FAST
    key = None if o.plan else read_key()
    with G.sound_file(o.video) as sound:
        run(o, key, sound)


def run(o: argparse.Namespace, key: str | None, sound: Path) -> None:
    begin = time.perf_counter()
    srt = G.DATA / f"{o.video.stem}.transcribe.srt"
    if not (srt.exists() and srt.with_suffix(".json").exists()):  # 대사 없이 보내면 무료 횟수만 쓰고 다른 결과가 나온다
        raise SystemExit(f"대사 자막이 없습니다. 먼저 돌리세요: python transcribe.py {o.video}")
    speech = read_srt(srt)
    places = cut_all(sound)
    longs = [(p["endMs"] - p["startMs"]) / 1000 for p in places]
    print(f"준비 {time.perf_counter() - begin:.1f}초. 조각 {len(places)}개({min(longs):.1f}~{max(longs):.1f}초), 보낼 소리 {sum(longs):.0f}초, 요청 {1 if o.stream else REQUESTS}번, 대사 {len(speech)}줄")
    if o.plan:
        return
    words = json.loads(srt.with_suffix(".json").read_text(encoding="utf-8"))
    if o.stream:
        return live(o, key, sound, places, speech, words)
    got, heard = G.together(lambda work: work(), (lambda: name_all(sound, places, speech, key, o.model, o.limit), lambda: listen(sound)))
    for n, b in enumerate(got["batches"], 1):
        print(f"요청 {n}:", f"실패, 다시 실행하면 이 요청만 다시 보냄 - {b['error']}" if "error" in b else f"{b['seconds']:.1f}초{' (저장된 답)' if b['cached'] else ''}, 빠뜨린 조각 {b['missing'] or '없음'}")
    times = [r.get("time") for r in got["rows"]]
    print(f"시각을 영상 기준으로 답해 바꾼 것 {times.count('영상')}개, 시각을 몰라 조각 전체로 둔 것 {times.count('모름')}개")
    hidden = hide_quiet(got["rows"], sound, words)
    print(f"작아서 숨긴 것 {len(hidden)}개", *(f"{_clock(r['startMs'])} {r['text']}" for r in hidden), sep="\n  ")
    if heard:
        hidden = hide_unheard(got["rows"], heard)
        print(f"얌넷이 듣지 못해 숨긴 것 {len(hidden)}개", *(f"{_clock(r['startMs'])} {r['text']}" for r in hidden), sep="\n  ")
    whole = o.limit is None and all("error" not in b for b in got["batches"])
    # 실패가 섞인 결과가 앞서 잘 나온 결과를 덮어쓰지 않게 이름을 나눈다
    part = "_빠름" * o.fast + ("_일부" if o.limit is not None else "" if whole else "_실패있음")
    out = HERE / f"{o.video.stem}_{o.model}_전체{part}.json"
    out.write_text(json.dumps({"video": o.video.stem, "model": o.model, "whole": whole, "yamnet": bool(heard), "wall": got["wall"], "rows": got["rows"]}, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"Gemini {got['wall']:.1f}초, 효과음 {len(got['rows'])}개, 자막으로 낼 것 {sum(r['show'] for r in got['rows'])}개 -> {out.name}")


if __name__ == "__main__":
    main()
