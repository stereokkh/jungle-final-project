"""저장된 결과를 화면의 탭에 맞춰 읽어 준다. 파일을 고치지 않는다. 시각은 모두 원본 영상의 초다."""

import hashlib
import json
from pathlib import Path

from common import HEARD, lines
from finish import length_of, read, size_of, tidy
from flow import THINK
from host import vague
from mix import AFTER, BEFORE, DUCK

MIX = {"duck": DUCK, "before": BEFORE, "after": AFTER}
MUSIC = ("음악", "노래")


def bundles(folder, index):
    for b in index["buffers"]:
        yield b, read(folder / f"{b['n']:03d}" / "bundle.json", {})


def why(event, frame_t):
    late = f" ({event['frame_t']:.1f}초 그림)" if abs(event.get("frame_t", frame_t) - frame_t) > 0.05 else ""
    return {"kind": event["kind"], "what": event["what"] + late, "area": event.get("detail", {}).get("name", "")}


def frames(folder, index):
    """VLM에 넘긴 그림 묶음. 앞에서 보낸 그림과 건너뛴 묶음에서 넘어온 그림도 그 요청에 실제로 들어갔으므로 함께 준다."""
    on, out, sent = (folder / "asked.json").is_file(), [], {}  # sent: 보낸 그림의 종류와 이유. 다시 보낼 때는 그림만 적혀 있다
    for b, full in bundles(folder, index):
        n = f"{b['n']:03d}"
        given = [(f, "") for f in full.get("frames", [])]
        given += [(f, "passed") for f in (full.get("carried") or {}).get("frames", [])]
        given += [(sent.get(f["file"], {}) | f, "again") for p in full.get("context") or [] for f in p["frames"]]
        if full.get("before"):
            given.append((sent.get(full["before"]["file"], {}) | full["before"], "again"))
        sent |= {f["file"]: f for f, _ in given}
        pics = []
        for f, came in sorted(given, key=lambda x: x[0]["t"]):
            reasons = [why(e, f["t"]) for e in f.get("why", [])]
            areas = list(dict.fromkeys(r["area"] for r in reasons if r["kind"] == "pixel"))
            kind = "base" if f.get("base", True) else "roi" if areas else "object"
            pics.append({"t": f["t"], "file": f"{n}/{f['file']}", "kind": kind, "came": came,
                         "areas": areas, "why": reasons})
        answer = read(folder / n / "answer.json")
        asked = b.get("asked", False)
        state = "skip" if not asked else "off" if not on and answer is None else "unsent" if answer and answer.get("unsent") else "error" if answer and "error" in answer else "given" if answer else "lost"
        out.append({"n": b["n"], "start": min([b["start"], *(p["t"] for p in pics)]), "end": b["end"], "own": b["start"], "sent": b.get("sent", b["end"]),
                    "state": state, "why": b.get("skip") or (answer or {}).get("error", ""), "cut": b.get("cut", ""), "slots": b.get("slots", []),
                    "chars": b.get("chars", 0), "frames": pics,
                    "dropped": [{"t": d["why"]["t"], "what": d["why"]["what"], "reason": d["reason"]} for d in full.get("dropped", [])]})
    return {"batches": out}


def kind_of(sound):
    group = sound.get("group") or sound["text"].split(",")[0].strip()
    return "music" if group in MUSIC else "effect"


def audio(folder, index):
    """말, 소리, 글로 받아쓰지 못한 목소리. 긴 소리는 묶음마다 나뉘어 저장되므로 맞닿은 것을 잇는다. 서로 겹치는 것은 그대로 둔다."""
    rows, open_, voices = [], {}, []
    for b, full in bundles(folder, index):
        for s in full.get("speech", []):
            rows.append({"kind": "speech", "start": s["start"], "end": s["end"], "text": s["text"], "who": s.get("who", ""), "in": [b["n"]]})
        for s in sorted(full.get("sounds", []), key=lambda s: s["start"]):
            before = open_.get(s["text"])
            if before and s["start"] - before["end"] <= 0.05 and b["n"] not in before["in"]:
                before["end"] = max(before["end"], s["end"])
                before["in"].append(b["n"])
                continue
            one = {"kind": kind_of(s), "start": s["start"], "end": s["end"], "text": s["text"], "in": [b["n"]]}
            if "score" in s:
                one["score"] = s["score"]
            rows.append(one)
            open_[s["text"]] = one
        for v in full.get("voices", []):
            before = voices[-1] if voices else None
            if before and v["start"] <= before["end"] + 0.05:
                before["end"] = max(before["end"], v["end"])
                before["in"] += [b["n"]] if b["n"] not in before["in"] else []
            else:
                voices.append({"kind": "other", "start": v["start"], "end": v["end"], "text": "목소리가 들렸지만 받아쓰지 못함", "in": [b["n"]]})
    # 묶음을 넘길 때 아직 말하는 중이던 목소리는 다음 묶음에서 글이 된다. 글이 된 부분은 뺀다
    said = sorted((r["start"], r["end"]) for r in rows if r["kind"] == "speech")
    for v in voices:
        at = v["start"]
        for a, z in [*((a, z) for a, z in said if z > v["start"] and a < v["end"]), (v["end"], v["end"])]:
            if a - at >= 0.3:
                rows.append({**v, "start": at, "end": a})
            at = max(at, z)
    rows.sort(key=lambda r: (r["start"], r["end"]))
    return {"rows": [{**r, "start": round(r["start"], 2), "end": round(r["end"], 2)} for r in rows]}


def parted(parts, index):
    """파일로 분석한 것의 글자. prepare.py가 parts/에 뽑아 둔 것이다."""
    ocr = (index.get("custom") or {}).get("ocr")
    mark = "-" + hashlib.sha256(json.dumps(ocr, sort_keys=True).encode()).hexdigest()[:12] if ocr else ""
    return read(parts / f"texts{mark}.json")


def ocr(folder, index, parts=None):
    """화면 글자. 좌표를 남기지 않던 때의 결과는 묶음에 든 글만 준다."""
    got = read(folder / "ocr.json")
    if got and got["rows"]:
        return got
    if parts and (got := parted(parts, index)):
        size = got.get("width", 1920), got.get("height", 1080)
        return {"boxes": True, "rows": tidy(got["texts"], size, size)}
    rows = []
    for b, full in bundles(folder, index):
        for kind, some in (full.get("texts") or {}).items():
            rows += [{k: r[k] for k in ("start", "end", "text", "score", "area", "order") if k in r} for r in some]
    return {"boxes": bool(got) and not rows, "rows": sorted(rows, key=lambda r: (r["start"], r.get("order", 0)))}


def narration(folder, index):
    rows = read(folder / "narration.json")
    slots = [{"n": b["n"], **s} for b in index["buffers"] for s in b.get("slots", [])]
    if rows is None:  # 목소리를 남기지 않던 때의 결과
        rows = []
        for b in index["buffers"]:
            if a := read(folder / f"{b['n']:03d}" / "answer.json"):
                bad = a.get("error", "")
                for k, x in enumerate(lines(a) or [{"at": None, "text": ""}], 1):
                    rows.append({"n": b["n"], "k": k, "want": x["at"], "text": x["text"], "state": "failed" if bad else "heard" if x.get("heard") else "voiceless" if x["text"] else "empty",
                                 "why": bad or (HEARD if x.get("heard") else "목소리를 만들기 전의 결과입니다." if x["text"] else ""), "start": None, "end": None, "file": None,
                                 "slots": b.get("slots", []), "answer_took": a.get("took") or None, "voice_took": None, "behind": None})
    sent = {b["n"]: b.get("sent", b["end"]) for b in index["buffers"]}
    for r in rows:  # 들어가지 못한 해설도 시간순으로 늘어놓을 자리가 있어야 한다
        r["at"] = r["start"] if r["start"] is not None else r["want"] if r.get("want") is not None and any(s["start"] <= r["want"] <= s["end"] for s in r["slots"]) else r["slots"][0]["start"] if r["slots"] else sent[r["n"]]
    asked = read(folder / "asked.json", {})
    hosts = []
    if asked.get("host"):  # 진행자 사진을 넣고 분석했다
        for b in index["buffers"]:
            a = read(folder / f"{b['n']:03d}" / "answer.json") or {}
            if a.get("host"):
                hosts.append({"n": b["n"], **a["host"], "called": any(x.get("host") for x in a.get("lines") or []), "vague": vague(a)})
    used = (read(folder / "state.json", {}) or {}).get("api") or {}
    return {"rows": sorted(rows, key=lambda r: r["at"]), "slots": slots, "model": asked.get("model", ""), "guide": asked.get("guide", ""),
            "mix": MIX, "think": THINK, "on": bool(asked), "host": asked.get("host", ""), "hosts": hosts,
            "voice": (used.get("tts") or "윈도우 목소리") if used.get("on") and (used.get("tts") or used.get("voice") == "windows") else ""}


def meta(name, folder, index, state, video):
    size, long = None, 0
    if video:
        try:
            size, long = size_of(video), length_of(video)
        except Exception:  # 깨진 영상이어도 다른 결과는 보여 준다
            video = None
    return {"name": name, "duration": max([index.get("duration") or 0, long, *(b.get("sent", b["end"]) for b in index["buffers"])]), "every": index.get("every", 2),
            "video": bool(video), "file": Path(video).name if video else "", "size": size, "custom": index.get("custom"), "state": state["state"], "error": state["error"],
            "trouble": state.get("trouble", ""), "api": state.get("api") or {}}


TABS = {"frames": frames, "audio": audio, "ocr": ocr, "voice": narration}
