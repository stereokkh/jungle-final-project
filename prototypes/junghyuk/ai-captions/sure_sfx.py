"""소리 전용 모델(ATST-F)이 크게 확신한 소리를 자막에 더한다. 이 모델이 거의 못 들은 줄은 빼고, 남은 줄은 소리가 난 때에 맞춰 시작을 옮긴다. 박수와 환호는 이어지는 동안 한 줄로 계속 띄운다.

python sure_sfx.py <영상> <자막.json> [분류]
python sure_sfx.py --get    모델 파일을 받는다. 처음 한 번만 한다

왜: 구글에 "이 소리가 나는가"를 물으면 말이나 음악과 겹친 웃음, 울음, 박수를 자주 "아니다"라고 한다. 이 모델은 그런 소리를 더 많이 들었다.
처음 자막을 늦추지 않게 caption_job.py의 다듬기에서 따로 켜고, 끝나면 꺼져서 램을 비운다. 묻지 않고 이 컴퓨터에서만 셈한다.
모델 파일이 없으면 아무것도 하지 않는다. 파일(atst_w8.onnx 87MB, atst_mel.npz)은 커서 git에 넣지 않고 팀 저장소의 릴리스에 두었다. 서버 이미지를 만들 때 받아 CAPTION_MODEL 폴더에 둔다.
자막에 넣기에는 약하게 들은 곳은 자막 옆에 후보 파일로 남긴다. maybe_sfx.py가 이어서 AI에게 묻는다. 음악 점수도 파일로 남겨 music_bars.py가 쓴다.
출처(지우지 말 것): ATST-Frame, Audio-WestlakeU/audiossl, 모델 CC BY 4.0 / PretrainedSED, Florian Schmid, MIT. 숫자를 1바이트로 줄이고 28가지 소리만 내게 바꿨다.
https://github.com/Audio-WestlakeU/audiossl https://github.com/fschmid56/PretrainedSED (확인 2026-12-28)
옆의 atst_light.onnx는 같은 모델의 큰 곱셈 50곳을 정수로 하게 바꾼 것이다(make_light.py). 숫자는 담지 않고 atst_w8.onnx에서 읽는다. 지우면 전처럼 atst_w8.onnx를 그대로 쓴다.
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
LIGHT = Path(__file__).with_name("atst_light.onnx")  # CPU를 66~79% 덜 쓴다(1분 소리에 ARM 12.7초 → 4.3초). 진짜 영상 30편의 효과음 44줄 중 43줄이 그대로였다 (2027-01-01)
RELEASE = "https://github.com/stereokkh/jungle-final-project/releases/download/captions-model-1/"
SHA256 = {MODEL: "209f455c7125f9c35c82f4fc00d6651bba1367706f291365b522fee556650c31", MEL: "d87a30bae13270c0afd20bcaa4210ef6202a583e63aa6dbea4eb6ae9232565de"}
GROUPS = ("laugh", "scream", "clap", "cry", "body", "door", "siren", "cheer", "knock", "break", "horn", "dog", "cat", "toll", "rain", "wave", "fire", "flow", "thunder", "cracker", "boom", "phone", "alarm", "cough", "sneeze", "music", "ding", "wet")  # ding(띵, 띵동, 차임)과 wet(변기, 수도꼭지, 개울, 폭포, 첨벙)은 maybe_sfx.py의 후보에만 쓴다 (2026-12-29). 모델이 내는 점수의 차례. clap은 박수와 환호 가운데 큰 값, cheer는 환호만이다. knock과 그 뒤는 옛 모델 파일에는 없다. thunder부터는 maybe_sfx.py가 AI에게 물을 후보를 모으는 데만 쓰고, music은 음악 막대에 쓴다
# 이 점수 이상이면 낸다. 녹음을 섞은 소리 12벌에서 정했고, 웃음과 문은 실제 영상의 결과를 본 뒤 올렸다. 새 영상으로는 확인하지 않은 임시값이다 (2026-12-28)
# 숨소리(body)는 말하는 사이의 숨까지 모두 들어 내지 않는다
SURE = {"laugh": 0.4, "scream": 0.1, "clap": 0.1, "cry": 0.15, "door": 0.2, "siren": 0.05, "knock": 0.3}  # 노크는 56편에서 0.1을 넘은 곳이 둘(0.43, 0.61)뿐이고 둘 다 진짜였다 (2026-12-29)
# 28가지를 재서 고른 6가지의 기준값 (2026-12-29, 결과.md). 종, 비, 파도(toll, rain, wave)는 모델이 점수를 내지만 쓰지 않는다. 진짜 영상에서 음악과 비행기 소리를 그렇게 잘못 들었다
SURE |= {"break": 0.1, "horn": 0.3, "dog": 0.25, "cat": 0.1, "fire": 0.15, "flow": 0.3}
# 배경 소리. 사건이 아니라 장면의 분위기라서, 다른 효과음이 앞뒤 QUIET 안에 없을 때만 잠깐 띄운다. 그래야 효과음이 하나도 없는 영상이 줄고, 많은 영상은 더 복잡해지지 않는다
SCENE = {"fire", "flow"}
QUIET, AGAIN, GLANCE = 15000, 60000, 4000  # 다른 효과음과 떨어져야 하는 시간, 같은 배경 소리를 다시 적기까지의 시간, 떠 있는 가장 긴 시간(ms)
SPLASH, AGAIN_WET = 16000, 10000  # 물소리가 이만큼(ms)보다 짧으면 물 따르기나 변기 같은 사건으로 보고, 다른 효과음이 가까이 있어도 띄운다. 이 시간 안에 다시 난 물은 이어진 것으로 보고 길이를 잰다. 사용자의 결정 (2026-12-29). 따르기는 5.2초 이하, 변기는 15.3초, 계곡과 비는 30초 이상이었다
SHARD = 2000  # 깨지는 소리는 짧지만, 글자가 부서지는 움직임을 다 보여 주려고 이만큼(ms)은 띄운다
TEXT = {"laugh": "웃음소리", "scream": "비명", "clap": "박수 소리", "cry": "흐느끼는 소리", "door": Q.DOOR, "siren": "사이렌 소리", "knock": "노크 소리"}
TEXT |= {"break": "깨지는 소리", "horn": "경적 소리", "dog": "개 짖는 소리", "cat": "고양이 소리", "fire": "불타는 소리", "flow": "물소리"}
WEAK = 1.5  # 점수가 기준의 이만큼이 안 되면 unsure를 붙여 검수할 때 먼저 보게 한다. 새 줄 104개 중 33개에 붙고, 틀림이 의심된 14개 중 8개가 그 안에 있었다. 지우면 맞는 줄 24개도 잃어 지우지 않는다 (2026-12-28)
CELL = 40  # 점수 한 칸의 길이(ms)
BACK = 1500  # 자막 안에서는 전혀 못 들었고 바로 앞 이 시간(ms) 안에서 확신했으면, 소리가 끝난 뒤에 뜬 자막으로 보고 소리가 난 때로 옮긴다 (2026-12-29)
TALK = 1000  # 숨소리의 앞뒤 이 시간(ms) 안에 말이 이어지면 말하는 사이의 숨으로 보고 뺀다. 사용자의 요청 (2026-12-29)
EARLY = 500  # 소리보다 이만큼(ms) 넘게 먼저 뜬 줄은 소리가 시작하는 때로 늦춘다 (2026-12-29)
DEAF = 0.05  # 구글이 낸 줄을 이 모델이 이만큼도 못 들었으면 뺀다. 표에 없던 34줄에서 고른 임시값이다 (2026-12-29)
GAP, LEAST = 12, 8  # 이만큼(약 0.5초)까지 끊긴 것은 잇고, 이보다 짧게(0.32초) 난 것은 버린다
LOW, LEAD = 0.5, 2000  # 소리는 작게 시작해 커진다. 찾은 자리에서 기준의 절반을 넘는 데까지 2초 안에서 시작을 앞으로 되짚는다. 본 영상의 틀린 줄은 9 그대로고, 처음 보는 영상은 19/37 → 20/37이었다 (2026-12-28)
REST = 37  # 박수와 환호는 이만큼(약 1.5초)까지 잦아들어도 이어진 것으로 보고 자막을 끄지 않는다. 사용자의 요청 (2026-12-28)
CHEER = 4000  # 스포츠에서는 환호를 이만큼(ms)까지만 띄운다. 관중 소리가 끊이지 않아 줄 하나가 영상 내내 떠 있었다. 박수는 그대로다. 사용자의 결정 (2026-12-30)
SEG, HOP = 10 * G.SR, 5 * G.SR  # 10초씩 듣고 가운데 5초의 점수만 쓴다. 가장자리는 앞뒤를 못 들어 점수가 흔들린다
KNOWN = {text: group for _, names in Q.NAMES.values() for _, text, group in names} | {"감탄": "laugh", "비명": "scream", Q.DOOR: "door"} | {TEXT[g]: g for g in ("break", "horn", "dog", "cat", *SCENE)}


HEARD = ("laugh", "cry", "body", "horn", "dog", "cat", "door", "break", "fire")  # 소리 난 동안(heard)을 함께 적는 소리. 움직임을 소리에 맞출 때 쓴다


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
    if LIGHT.exists():
        o.add_session_config_entry("session.model_external_initializers_file_folder_path", str(MODEL.resolve().parent))
        return ort.InferenceSession(LIGHT.read_bytes(), o, providers=["CPUExecutionProvider"])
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


def kept(sound: Path) -> Path:
    """미리 들어 둔 점수를 두는 곳. 소리 파일 옆이라 소리와 함께 지워진다"""
    return sound.with_suffix(".heat.npy")


def hear(sound: Path) -> None:
    """점수만 미리 적어 둔다. caption_job.py가 대사 받아쓰기를 기다리는 동안 부른다. 하는 일의 양은 같고 때만 당겨진다"""
    temp = sound.with_suffix(".heat.tmp")
    with temp.open("wb") as f:
        np.save(f, listen(sound))
    temp.replace(kept(sound))  # 다 적은 것만 쓰게 한다


def onset(p, group: str, ms: int, lead: int = LEAD, least: float | None = None) -> int:
    """ms에서 앞으로 되짚은 시작. 예: 웃음 점수가 0.1, 0.25, 0.3, 0.5이고 기준이 0.4면 0.5가 아니라 0.25인 칸(기준의 절반은 0.2)"""
    score, low = p[:, GROUPS.index(group)], (least or SURE[group]) * LOW
    i = first = min(ms // CELL, len(score) - 1)
    stop = max(0, i - lead // CELL)
    while i > stop and first - i <= GAP:
        i -= 1
        if score[i] >= low:
            first = i
    return first * CELL


def unheard(cues: list[dict], p) -> list[dict]:
    """앞뒤 0.5초까지 봐도 이 모델이 거의 못 들은 줄을 뺀다. 소리가 언제 났는지 맞춰 볼 수 없는 줄이다. 숨소리처럼 이 모델로 정하지 않는 소리와 점수가 없는 자리는 남긴다"""
    keep = []
    for c in cues:
        group = KNOWN.get(c["text"]) if c["cueType"] == "sfx" else None
        if group in SURE and GROUPS.index(group) < p.shape[1]:
            near = p[max(0, c["startMs"] // CELL - GAP) : c["endMs"] // CELL + GAP, GROUPS.index(group)]
            if len(near) and near.max() < DEAF:
                continue
        keep.append(c)
    return keep


def talking(cues: list[dict]) -> list[dict]:
    """말하는 사이의 숨을 뺀다. 한숨처럼 말이 멎은 곳의 숨은 남긴다. 구글의 "한숨"은 들숨일 때가 많아 이름으로는 가르지 않는다

    예: 말이 9.8초에 끝나고 숨소리가 10초, 다음 말이 10.4초면 → 뺌. 다음 말이 12초면 → 남김
    """
    words = [w for c in cues if c["cueType"] == "dialogue" for w in c.get("words") or [c]]  # 자막은 말이 끝난 뒤에도 떠 있어서 단어의 시각을 쓴다

    def between(at: int) -> bool:
        return any(w["startMs"] < at and at - w["endMs"] <= TALK for w in words) and any(at <= w["startMs"] <= at + TALK for w in words)

    return [c for c in cues if not (c["cueType"] == "sfx" and c["text"] == "숨소리" and between(c["startMs"]))]


def back(c: dict, p, group: str, before: int) -> bool:
    """소리가 끝난 뒤에 뜬 줄을 소리가 난 때로 옮긴다. 떠 있는 시간은 그대로다. 예: 비명이 228.5~229.2초인데 자막이 229.65~230.65초면 → 228.52~229.52초"""
    score, i = p[:, GROUPS.index(group)], c["startMs"] // CELL
    a = max(0, i - BACK // CELL, -(-before // CELL))  # 앞 효과음이 떠 있던 때의 소리는 그 줄의 것이다
    sure = a + np.flatnonzero(score[a:i] >= SURE[group])
    if len(sure) < LEAST or score[i : c["endMs"] // CELL + 1].max(initial=0) >= DEAF:
        return False
    start = max(before, onset(p, group, int(sure[-1]) * CELL))
    c["startMs"], c["endMs"] = start, start + c["endMs"] - c["startMs"]
    return True


def late(c: dict, p, group: str) -> bool:
    """소리보다 먼저 뜬 줄을 소리가 시작하는 때로 늦춘다. 예: 웃음이 5초부터인데 자막이 3.5~7초면 → 5~7초"""
    score = p[c["startMs"] // CELL : c["endMs"] // CELL + 1, GROUPS.index(group)]
    if not (score >= SURE[group]).any():
        return False
    start = (c["startMs"] // CELL + int(np.flatnonzero(score >= SURE[group] * LOW)[0])) * CELL
    if start - c["startMs"] <= EARLY:
        return False
    c["startMs"] = start
    c["endMs"] = max(c["endMs"], c["startMs"] + Q.LEAST)
    return True


def pull(cues: list[dict], p) -> int:
    """이미 있는 효과음의 시작을 소리가 난 때로 옮긴다. 이 모델도 확신한 소리만 고치고, 앞 효과음과는 겹치지 않게 한다. 옮긴 수를 준다"""
    count, before = 0, 0
    for c in sorted((c for c in cues if c["cueType"] == "sfx"), key=lambda c: c["startMs"]):
        group = KNOWN.get(c["text"], "")
        if group in SURE and GROUPS.index(group) < p.shape[1]:
            i = c["startMs"] // CELL
            sure = np.flatnonzero(p[i : i + 1000 // CELL, GROUPS.index(group)] >= SURE[group])
            start = max(before, onset(p, group, (i + int(sure[0])) * CELL, LEAD + 1000)) if len(sure) else c["startMs"]
            if start < c["startMs"]:
                c["startMs"], count = start, count + 1
            elif (not len(sure) and back(c, p, group, before)) or late(c, p, group):
                count += 1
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


def brief(cues: list[dict], category: str | None) -> list[dict]:
    """스포츠면 환호 줄을 CHEER까지만 남긴다. hold가 이은 뒤에 불러야 한 번 이어진 환호가 여러 줄로 나뉘지 않는다. 예: 환호 10~95초 → 10~14초"""
    for c in cues if category == "스포츠" else []:
        if c["cueType"] == "sfx" and c["text"] == "환호 소리" and c["endMs"] > c["startMs"] + CHEER:
            c["endMs"] = c["startMs"] + CHEER
            if "heard" in c:
                c["heard"] = [[a, min(b, c["endMs"])] for a, b in c["heard"] if a < c["endMs"]]
    return cues


def knocks(p):
    """칸마다 노크로 들었는지. 두드리는 사이와 앞뒤 0.5초까지 넓힌다"""
    if p.shape[1] <= GROUPS.index("knock"):
        return np.zeros(len(p), bool)
    return np.convolve(p[:, GROUPS.index("knock")] >= SURE["knock"], np.ones(2 * GAP + 1), "same") > 0


def least(sure: dict, rule: Q.Rule) -> dict:
    """영상의 분류에 맞춘 기준값. 예: 게임이면 흐느낌만 0.15 → 0.5"""
    return sure | {"cry": max(sure["cry"], rule.sob)}


def sounds(p, sure: dict | None = None) -> list[dict]:
    """점수 → 소리마다 {group, text, startMs, endMs, sure}. 예: 웃음이 0.4를 넘은 칸 50~80 → 2.0~3.24초의 웃음소리"""
    rows, knock = [], knocks(p)
    for group, least in (sure or SURE).items():
        before = 0
        if p.shape[1] <= GROUPS.index(group):
            continue
        score = p[:, GROUPS.index(group)]
        if group == "door":
            score = np.where(knock, 0, score)  # door에는 노크도 들어 있다. 같은 소리를 두 이름으로 내지 않는다
        on = np.flatnonzero(score >= least)
        for run in np.split(on, np.flatnonzero(np.diff(on) > GAP) + 1):
            if not len(run) or run[-1] - run[0] + 1 < LEAST:
                continue
            a, b = int(run[0]), int(run[-1]) + 1
            cheer = group == "clap" and p.shape[1] > 7 and p[a:b, 7].max() >= score[a:b].max()
            rows.append({"group": group, "text": "환호 소리" if cheer else TEXT[group], "startMs": max(before, onset(p, group, a * CELL, least=least)), "endMs": max(b * CELL, a * CELL + (SHARD if group == "break" else Q.LEAST)), "sure": float(score[a:b].max()) / least})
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


def splashes(rows: list[dict]) -> set[int]:
    """짧은 물소리인 줄의 startMs. 비는 짧아도 배경이다

    예: 물이 10~13초에 한 번 → {10000}. 10~18초, 20~30초 → 이어서 20초라 없음
    """
    out, run = set(), []
    for r in sorted((r for r in rows if r["group"] == "flow" and not r.get("rain")), key=lambda r: r["startMs"]) + [None]:
        if run and (r is None or r["startMs"] - max(x.get("last", x["endMs"]) for x in run) > AGAIN_WET):
            if max(x.get("last", x["endMs"]) for x in run) - run[0]["startMs"] <= SPLASH:
                out |= {x["startMs"] for x in run}
            run = []
        run.append(r)
    return out


def scene(cues: list[dict], rows: list[dict]) -> list[dict]:
    """배경 소리 가운데 띄울 것. 다른 효과음 가까이에 있거나 방금 적은 것은 뺀다. 짧은 물소리는 다른 효과음과 거의 같은 때에 시작할 때만 뺀다

    예: 물소리가 10~80초, 100~120초에 나고 다른 효과음이 없으면 → 10~14초 한 줄(100초는 앞줄에서 90초 뒤라 한 번 더 적는다). 12초에 웃음이 있으면 → 10초 줄은 뺌
    """
    keep, last, short = [], {}, splashes(rows)
    for r in sorted(rows, key=lambda r: r["startMs"]):
        end = min(r["endMs"], r["startMs"] + GLANCE)
        if r["group"] == "flow" and not r.get("rain") and r["startMs"] in short:
            near = any(abs(c["startMs"] - r["startMs"]) <= Q.APART for c in cues + keep)
        else:
            near = any(c["startMs"] - QUIET < end and r["startMs"] < c["endMs"] + QUIET for c in cues + keep)
        told = any((c.get("group") or KNOWN.get(c["text"])) == r["group"] and abs(c["startMs"] - r["startMs"]) < AGAIN for c in cues)  # 앞 단계가 이미 적었다
        if not near and not told and r["startMs"] - last.get(r["group"], -AGAIN) >= AGAIN:
            keep.append(r | {"endMs": end})
            last[r["group"]] = r["startMs"]
    return keep


def heard(c: dict, p) -> list[list[int]]:
    """줄 안에서 이 모델이 그 소리를 들은 동안들([시작, 끝], ms). 웃음 줄에는 말소리가 섞여 있어서, 말에 맞춰 글자가 튀지 않게 clap_beats.py가 쓴다"""
    group, a = KNOWN[c["text"]], c["startMs"] // CELL
    on = a + np.flatnonzero(p[a : c["endMs"] // CELL + 1, GROUPS.index(group)] >= SURE.get(group, 0.2) * LOW)  # 숨소리(body)는 줄을 정하는 데는 쓰지 않아 SURE에 없다
    return [[max(c["startMs"], int(r[0]) * CELL), min(c["endMs"], (int(r[-1]) + 1) * CELL)] for r in np.split(on, np.flatnonzero(np.diff(on) > GAP) + 1) if len(r)]


def add(track: dict, p, rule: Q.Rule) -> list[dict]:
    """못 들은 줄을 빼고, 때를 맞추고, 줄을 더하고, 번호를 다시 매긴다. 더한 줄을 준다"""
    track["cues"] = talking(unheard(track["cues"], p))
    knock = knocks(p)
    for c in track["cues"]:  # 구글이 노크를 문소리로 적은 줄은 이름만 고친다
        if c["cueType"] == "sfx" and KNOWN.get(c["text"]) == "door" and knock[c["startMs"] // CELL : c["endMs"] // CELL].any():
            c["text"] = TEXT["knock"]
    pull(track["cues"], p)
    old = [c | {"group": KNOWN.get(c["text"], "")} for c in track["cues"] if c["cueType"] == "sfx"]
    if Q.A.ON:
        import own_sfx  # 서로 부르므로 여기서 연다

        got, back = own_sfx.sounds(p, rule), SCENE | {"rain"}
    else:
        got, back = sounds(p, least(SURE, rule)), SCENE
    rows = fresh(old, [r for r in got if r["group"] not in back])
    rows = sorted(rows + scene(old + rows, [r for r in got if r["group"] in back]), key=lambda r: r["startMs"])
    same = {"version": 1, "layer": 0, "cueType": "sfx", "speaker": None, "style": "default"}
    for r in Q.cards([r | {"important": True} if Q.important(r) else r for r in rows], rule):
        track["cues"].append(same | {k: r[k] for k in ("startMs", "endMs", "text", "important") if k in r} | ({"unsure": True} if r["sure"] < WEAK else {}))
    track["cues"] = hold(track["cues"], p)
    for i, c in enumerate(track["cues"], 1):
        c["id"] = i
        if c["cueType"] == "sfx" and KNOWN.get(c["text"]) in HEARD:
            c["heard"] = heard(c, p)
    return rows


def get() -> None:
    """모델 파일을 받는다. 코드에 적힌 값과 다르면 두지 않고 멈춘다"""
    import hashlib
    from urllib.request import urlopen

    FOLDER.mkdir(parents=True, exist_ok=True)
    for path, right in SHA256.items():
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == right:
            continue
        with urlopen(RELEASE + path.name, timeout=60) as reply:
            data = reply.read()
        if hashlib.sha256(data).hexdigest() != right:
            raise SystemExit(f"{path.name}이 코드에 적힌 파일과 다릅니다.")
        path.write_bytes(data)
    print("모델 파일이 있음")


def main() -> None:
    video, path = map(Path, sys.argv[1:3])
    category = sys.argv[3] if len(sys.argv) > 3 else None
    rule = Q.rule_of(category)
    if not rule.sounds:
        return print("효과음을 내지 않는 분류")
    if not (MODEL.exists() and MEL.exists()):
        return print("모델 파일이 없어 건너뜀")
    track = json.loads(path.read_text(encoding="utf-8"))
    with G.sound_file(video) as sound:
        p = np.load(kept(sound)) if kept(sound).exists() else listen(sound)
    rows = add(track, p, rule)
    import maybe_sfx as X  # 서로 부르므로 여기서 연다

    if p.shape[1] > GROUPS.index("music"):
        path.with_name(path.name + ".tunes").write_text(json.dumps([round(float(x), 3) for x in p[:, GROUPS.index("music")]]), encoding="utf-8")
    doubts = X.missing(X.doubts(p), track["cues"])  # 환호를 줄이기 전에 고른다. 줄인 뒤에 고르면 빈자리의 환호를 다시 묻는다
    X.side(path).write_text(json.dumps(doubts), encoding="utf-8")
    brief(track["cues"], category)
    temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
    temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)
    print(f"더한 소리 {len(rows)}개:", ", ".join(f"{r['startMs'] / 1000:.1f}초 {r['text']}{' (확인 필요)' if r['sure'] < WEAK else ''}" for r in rows))


if __name__ == "__main__":
    get() if sys.argv[1:] == ["--get"] else hear(Path(sys.argv[2])) if sys.argv[1] == "--hear" else main()
