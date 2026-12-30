"""16kHz 모노 소리에서 대사·효과음·음악 구간을 찾는다.

한 순간에 1등 하나만 고르지 않고 종류마다 따로 판단한다. 그래야 대사 중에 울린 초인종이 남는다.
"""

import csv
import hashlib
from pathlib import Path

import numpy as np
import onnxruntime as ort

import labels as L

SR = 16000
WIN = 15600  # YAMNet이 한 번에 듣는 길이 0.975초
HOP = 7800
MIN_RMS = 0.004  # 이보다 작은 소리는 듣지 않은 것으로 본다
SAME_SOUND_GAP_MS = 1500  # 같은 효과음이 이 안에 다시 들리면 한 소리로 본다. 사이렌 하나가 알림 세 개가 되면 안 된다
MODEL_SHA256 = "eeb6971b50009526c918a324b8816c83b266856830c375cb3181efbce0f727a3"


class Yamnet:
    def __init__(self, model_dir: Path):
        model = (model_dir / "yamnet_wave15600.onnx").read_bytes()
        if hashlib.sha256(model).hexdigest() != MODEL_SHA256:
            raise ValueError("YAMNet 모델 파일이 기대한 파일과 다릅니다.")
        with (model_dir / "yamnet_class_map.csv").open(encoding="utf-8") as f:
            self.names = [row["display_name"] for row in csv.DictReader(f)]
        self.session = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0].name

    def scores(self, wav: np.ndarray) -> np.ndarray:
        """창마다 라벨 521개의 점수. 조용한 창은 모두 0이다."""
        rows = []
        for start in range(0, max(1, len(wav) - WIN + 1), HOP):
            chunk = wav[start : start + WIN].astype(np.float32)
            chunk = np.pad(chunk, (0, WIN - len(chunk)))
            if np.sqrt(np.mean(chunk**2)) < MIN_RMS:
                rows.append(np.zeros(len(self.names), dtype=np.float32))
            else:
                rows.append(self.session.run(["scores"], {self.input: chunk})[0][0])
        return np.array(rows)


def _runs(on: np.ndarray) -> list[tuple[int, int]]:
    """참이 이어지는 [시작, 끝) 목록. 한 칸짜리 틈은 메운다."""
    on = on.copy()
    on[1:-1] |= on[:-2] & on[2:]
    edges = np.flatnonzero(np.diff(np.r_[False, on, False].astype(int)))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist(), strict=True))


def find_segments(scores: np.ndarray, names: list[str], duration_ms: int) -> list[dict]:
    """점수표를 구간 목록으로 바꾼다. 모델을 다시 돌리지 않고 기준값만 바꿔 볼 수 있다."""
    margin = (WIN - HOP) // 2

    def ms(frame: int) -> int:
        # 첫 창과 마지막 창은 영상의 처음과 끝까지 맡는다
        if frame == 0:
            return 0
        if frame == len(scores):
            return duration_ms
        return min(duration_ms, round((frame * HOP + margin) * 1000 / SR))

    keys = [("dialogue", "dialogue", L.DIALOGUE), ("bgm", "bgm", L.BGM)]
    keys += [("sfx", group, ids) for group, (_, ids) in L.GROUPS.items()]

    found = []
    for cue_type, key, ids in keys:
        ids = sorted(ids)
        part = scores[:, ids]
        low, high = L.threshold(key)
        for a, b in _runs(part.max(axis=1) >= low):
            block = part[a:b]
            label = names[ids[int(block.max(axis=0).argmax())]]
            peaks = np.sort(block.max(axis=1))
            conf = float(peaks[-1])
            # 창이 절반씩 겹쳐서 소리는 대개 창 두 개에 걸린다. 그래서 평범한 소리는 두 번째로 높은 점수를 믿는다.
            # 사이렌처럼 놓치면 위험한 소리는 한 번만 확실해도 알린다. 헛알림보다 놓치는 쪽이 더 나쁘다.
            if not (L.is_important(key, label) and conf >= high):
                conf = float(peaks[-2]) if len(peaks) > 1 else 0.0
            if conf < low:
                continue
            if cue_type != "sfx" and conf < high:
                continue  # 대사와 음악은 넓은 이름이 없어서 확실할 때만 낸다
            found.append(
                {"startMs": ms(a), "endMs": ms(b), "cueType": cue_type, "group": key, "detail": label,
                 "confidence": round(conf, 4), "sure": conf >= high}
            )  # fmt: skip
    return _join_repeats(sorted(_drop_echoes(found), key=lambda s: (s["startMs"], s["endMs"])))


def _join_repeats(segs: list[dict]) -> list[dict]:
    out: list[dict] = []
    last: dict[str, dict] = {}
    for seg in segs:
        prev = last.get(seg["group"])
        if seg["cueType"] == "sfx" and prev and seg["startMs"] - prev["endMs"] <= SAME_SOUND_GAP_MS:
            best = max(prev, seg, key=lambda s: s["confidence"])
            prev.update(best, startMs=prev["startMs"], endMs=max(prev["endMs"], seg["endMs"]))
            continue
        last[seg["group"]] = seg
        out.append(seg)
    return out


def _touch(a: dict, b: dict) -> bool:
    return min(a["endMs"], b["endMs"]) > max(a["startMs"], b["startMs"])


def _drop_echoes(segs: list[dict]) -> list[dict]:
    """같은 소리가 여러 묶음에 걸리면 하나만 남긴다. 예: 사이렌은 '탈것'에도 걸린다."""
    kept: list[dict] = []
    for seg in sorted(segs, key=lambda s: -s["confidence"]):
        if seg["cueType"] == "sfx":
            others = [k for k in kept if _touch(seg, k)]
            # 말이나 음악에 묻힌 흐릿한 효과음은 헛들은 것일 때가 많다
            if not seg["sure"] and others:
                continue
            sounds = [k["group"] for k in others if k["cueType"] == "sfx"]
            # 놓치면 안 되는 소리는 평범한 소리에 가려졌다고 버리지 않는다
            if sounds and (seg["group"] not in L.IMPORTANT_GROUPS or L.IMPORTANT_GROUPS & set(sounds)):
                continue
        kept.append(seg)
    return kept
