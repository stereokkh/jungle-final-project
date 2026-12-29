"""소리 전용 모델(ATST-F)이 크게 확신한 소리를 자막에 더한다. 이미 있는 줄은 지우거나 글을 바꾸지 않고, 늦게 시작한 것은 앞으로 당긴다. 박수와 환호는 이어지는 동안 한 줄로 계속 띄운다.

python sure_sfx.py <영상> <자막.json> [분류]

왜: 구글에 "이 소리가 나는가"를 물으면 말이나 음악과 겹친 웃음, 울음, 박수를 자주 "아니다"라고 한다. 이 모델은 그런 소리를 더 많이 들었다.
처음 자막을 늦추지 않게 caption_job.py의 다듬기에서 따로 켜고, 끝나면 꺼져서 램을 비운다. 묻지 않고 이 컴퓨터에서만 셈한다.
모델 파일이 없으면 아무것도 하지 않는다. 파일(atst_w8.onnx 87MB, atst_mel.npz)은 커서 저장소에 넣지 않았고, CAPTION_MODEL 폴더에 따로 둔다.
출처(지우지 말 것): ATST-Frame, Audio-WestlakeU/audiossl, 모델 CC BY 4.0 / PretrainedSED, Florian Schmid, MIT. 숫자를 1바이트로 줄이고 8가지 소리만 내게 바꿨다.
https://github.com/Audio-WestlakeU/audiossl https://github.com/fschmid56/PretrainedSED (확인 2026-12-28)
"""

import json
import os
import sys
from pathlib import Path

os.environ["ORT_DISABLE_TELEMETRY"] = "1"  # yamnet.py와 같은 까닭으로, 부르기 전에 끈다
import numpy as np  # noqa: E402

import quick_sfx as Q  # noqa: E402

G = Q.G
FOLDER = Path(os.environ.get("CAPTION_MODEL") or Path(__file__).parent / ".cache/yamnet")
MODEL, MEL = FOLDER / "atst_w8.onnx", FOLDER / "atst_mel.npz"
GROUPS = ("laugh", "scream", "clap", "cry", "body", "door", "siren", "cheer")  # 모델이 내는 점수의 차례. clap은 박수와 환호 가운데 큰 값, cheer는 환호만이다
# 이 점수 이상이면 낸다. 녹음을 섞은 소리 12벌에서 정했고, 웃음과 문은 실제 영상의 결과를 본 뒤 올렸다. 새 영상으로는 확인하지 않은 임시값이다 (2026-12-28)
# 숨소리(body)는 말하는 사이의 숨까지 모두 들어 내지 않는다
SURE = {"laugh": 0.4, "scream": 0.1, "clap": 0.1, "cry": 0.15, "door": 0.2, "siren": 0.05}
TEXT = {"laugh": "웃음소리", "scream": "비명", "clap": "박수 소리", "cry": "흐느끼는 소리", "door": "문소리", "siren": "사이렌 소리"}
WEAK = 1.5  # 점수가 기준의 이만큼이 안 되면 unsure를 붙여 검수할 때 먼저 보게 한다. 새 줄 104개 중 33개에 붙고, 틀림이 의심된 14개 중 8개가 그 안에 있었다. 지우면 맞는 줄 24개도 잃어 지우지 않는다 (2026-12-28)
CELL = 40  # 점수 한 칸의 길이(ms)
GAP, LEAST = 12, 8  # 이만큼(약 0.5초)까지 끊긴 것은 잇고, 이보다 짧게(0.32초) 난 것은 버린다
LOW, LEAD = 0.5, 2000  # 소리는 작게 시작해 커진다. 찾은 자리에서 기준의 절반을 넘는 데까지 2초 안에서 시작을 앞으로 되짚는다. 본 영상의 틀린 줄은 9 그대로고, 처음 보는 영상은 19/37 → 20/37이었다 (2026-12-28)
REST = 37  # 박수와 환호는 이만큼(약 1.5초)까지 잦아들어도 이어진 것으로 보고 자막을 끄지 않는다. 사용자의 요청 (2026-12-28)
SEG, HOP = 10 * G.SR, 5 * G.SR  # 10초씩 듣고 가운데 5초의 점수만 쓴다. 가장자리는 앞뒤를 못 들어 점수가 흔들린다
KNOWN = {text: group for _, names in Q.NAMES.values() for _, text, group in names} | {"감탄": "laugh", "비명": "scream"}


def mel(x, bank, look):
    """10초의 소리 → 모델이 받는 그림(높낮이 64줄, 0.01초 간격). 학습할 때와 같은 셈이라야 한다"""
    part = np.lib.stride_tricks.sliding_window_view(np.pad(x, 512, mode="reflect"), 1024)[::160] * look
    loud = 10 * np.log10(np.maximum(np.abs(np.fft.rfft(part).astype("complex64")) ** 2 @ bank, 1e-10))
    loud = np.maximum(loud, loud.max() - 80).clip(-50, 80)
    return ((loud + 79.6482) / (50.6842 + 79.6482) * 2 - 1).T[None, None].astype("float32")


def load():
    import onnxruntime as ort

    o = ort.SessionOptions()
    o.enable_cpu_mem_arena = o.enable_mem_pattern = False
    o.intra_op_num_threads = 1
    o.add_session_config_entry("session.disable_prepacking", "1")
    # ConstantFolding을 켜 두면 1바이트로 줄여 둔 숫자를 여는 순간 4바이트로 되돌려 램이 다시 는다
    return ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"], disabled_optimizers=["ConstantFolding"])


def listen(sound: Path):
    """0.04초마다 GROUPS의 점수. 소리는 10초씩만 읽는다"""
    model, z = load(), np.load(MEL)
    bank, look, count, out = z["fb"], z["win"], sound.stat().st_size // 2, []
    with sound.open("rb") as f:
        for a in range(-HOP // 2, count, HOP):
            f.seek(max(0, a) * 2)
            x = np.frombuffer(f.read((SEG + min(0, a)) * 2), "<i2").astype("float32") / 32768
            x = np.pad(x, (max(0, -a), 0))
            x = np.pad(x, (0, SEG - len(x)))
            out.append(model.run(None, {"mel": mel(x, bank, look)})[0][0, 62:187])
    return np.concatenate(out)[: count * 1000 // G.SR // CELL + 1]


def onset(p, group: str, ms: int, lead: int = LEAD) -> int:
    """ms에서 앞으로 되짚은 시작. 예: 웃음 점수가 0.1, 0.25, 0.3, 0.5이고 기준이 0.4면 0.5가 아니라 0.25인 칸(기준의 절반은 0.2)"""
    score, low = p[:, GROUPS.index(group)], SURE[group] * LOW
    i = first = min(ms // CELL, len(score) - 1)
    stop = max(0, i - lead // CELL)
    while i > stop and first - i <= GAP:
        i -= 1
        if score[i] >= low:
            first = i
    return first * CELL


def pull(cues: list[dict], p) -> int:
    """이미 있는 효과음 가운데 늦게 시작한 줄을 앞으로 당긴다. 시작 1초 안에서 이 모델도 확신한 소리만 고치고, 앞 효과음과는 겹치지 않게 한다. 당긴 수를 준다"""
    count, before = 0, 0
    for c in sorted((c for c in cues if c["cueType"] == "sfx"), key=lambda c: c["startMs"]):
        group = KNOWN.get(c["text"], "")
        if group in SURE:
            i = c["startMs"] // CELL
            sure = np.flatnonzero(p[i : i + 1000 // CELL, GROUPS.index(group)] >= SURE[group])
            start = max(before, onset(p, group, (i + int(sure[0])) * CELL, LEAD + 1000)) if len(sure) else c["startMs"]
            if start < c["startMs"]:
                c["startMs"], count = start, count + 1
        before = max(before, c["endMs"])
    return count


def hold(cues: list[dict], p) -> list[dict]:
    """박수와 환호 줄을 소리가 이어지는 동안 계속 띄운다. 그 안에서 같은 글로 다시 나온 줄은 앞줄에 합친다. 다른 글(박수 → 환호)이 나오면 거기서 바뀐다

    예: 박수가 1~20초에 이어지고 자막이 1~3초, 9~11초에 있으면 → 1~20초 한 줄
    """
    on = np.flatnonzero(p[:, GROUPS.index("clap")] >= SURE["clap"] * LOW)
    runs = [(int(r[0]) * CELL, (int(r[-1]) + 1) * CELL) for r in np.split(on, np.flatnonzero(np.diff(on) > REST) + 1) if len(r)]
    keep, last = [], None
    for c in sorted(cues, key=lambda c: c["startMs"]):
        if c["cueType"] != "sfx" or KNOWN.get(c["text"]) != "clap":
            keep.append(c)
            continue
        end = max([c["endMs"]] + [b for a, b in runs if a < c["endMs"] and c["startMs"] < b])
        if last and c["startMs"] < last["endMs"] and c["text"] == last["text"]:
            last["endMs"] = max(last["endMs"], end)
            if not c.get("unsure"):
                last.pop("unsure", None)  # 하나라도 뚜렷이 들었으면 확인하지 않아도 된다
            continue
        if last and c["startMs"] < last["endMs"]:
            last["endMs"] = max(c["startMs"], last["startMs"] + Q.LEAST)
        c["endMs"], last = end, c
        keep.append(c)
    return keep


def sounds(p) -> list[dict]:
    """점수 → 소리마다 {group, text, startMs, endMs, sure}. 예: 웃음이 0.4를 넘은 칸 50~80 → 2.0~3.24초의 웃음소리"""
    rows = []
    for group, least in SURE.items():
        before = 0
        score = p[:, GROUPS.index(group)]
        on = np.flatnonzero(score >= least)
        for run in np.split(on, np.flatnonzero(np.diff(on) > GAP) + 1):
            if not len(run) or run[-1] - run[0] + 1 < LEAST:
                continue
            a, b = int(run[0]), int(run[-1]) + 1
            cheer = group == "clap" and p.shape[1] > 7 and p[a:b, 7].max() >= score[a:b].max()
            rows.append({"group": group, "text": "환호 소리" if cheer else TEXT[group], "startMs": max(before, onset(p, group, a * CELL)), "endMs": max(b * CELL, a * CELL + Q.LEAST), "sure": float(score[a:b].max()) / least})
            before = rows[-1]["endMs"]
    return sorted(rows, key=lambda r: r["startMs"])


def fresh(old: list[dict], new: list[dict]) -> list[dict]:
    """더할 줄. old와 같은 소리가 겹치거나, 다른 효과음과 거의 같은 때에 시작하면 뺀다. 새 줄끼리는 기준을 더 크게 넘은 것이 남는다"""
    keep: list[dict] = []
    for r in sorted(new, key=lambda r: -r["sure"]):
        busy = any(abs(r["startMs"] - k["startMs"]) <= Q.APART or (r["group"] == k["group"] and r["startMs"] < k["endMs"] + 300 and k["startMs"] < r["endMs"] + 300) for k in old + keep)
        if not busy:
            keep.append(r)
    return sorted(keep, key=lambda r: r["startMs"])


def add(track: dict, p, rule: Q.Rule) -> list[dict]:
    """자막에 줄을 더하고 번호를 다시 매긴다. 더한 줄을 준다"""
    pull(track["cues"], p)
    old = [c | {"group": KNOWN.get(c["text"], "")} for c in track["cues"] if c["cueType"] == "sfx"]
    rows = fresh(old, sounds(p))
    same = {"version": 1, "layer": 0, "cueType": "sfx", "speaker": None, "style": "default"}
    for r in Q.cards([r | {"important": True} if Q.important(r) else r for r in rows], rule):
        track["cues"].append(same | {k: r[k] for k in ("startMs", "endMs", "text", "important") if k in r} | ({"unsure": True} if r["sure"] < WEAK else {}))
    track["cues"] = hold(track["cues"], p)
    for i, c in enumerate(track["cues"], 1):
        c["id"] = i
    return rows


def main() -> None:
    video, path = map(Path, sys.argv[1:3])
    rule = Q.rule_of(sys.argv[3] if len(sys.argv) > 3 else None)
    if not rule.sounds:
        return print("효과음을 내지 않는 분류")
    if not (MODEL.exists() and MEL.exists()):
        return print("모델 파일이 없어 건너뜀")
    track = json.loads(path.read_text(encoding="utf-8"))
    with G.sound_file(video) as sound:
        rows = add(track, listen(sound), rule)
    temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
    temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)
    print(f"더한 소리 {len(rows)}개:", ", ".join(f"{r['startMs'] / 1000:.1f}초 {r['text']}{' (확인 필요)' if r['sure'] < WEAK else ''}" for r in rows))


if __name__ == "__main__":
    main()
