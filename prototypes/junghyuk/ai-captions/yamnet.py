"""얌넷이 창마다 묶음별로 준 점수를 JSON으로 적어 낸다. name_sfx.py가 켜고, 끝나면 꺼져서 램을 비운다.

python yamnet.py <영상이름.pcm>
python yamnet.py --split    모델 파일을 둘로 나눈다. 처음 한 번만 하면 되고, 하지 않아도 돌아간다

너무 조용해서 듣지 않은 창은 0이 아니라 null이다. 듣지 않은 것과 소리가 없는 것은 다르다.
"""

import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import onnxruntime as ort

sys.dont_write_bytecode = True  # 팀 저장소 폴더에 파일을 남기지 않는다
import classify as C  # noqa: E402
import labels as L  # noqa: E402

WORKERS = min(4, os.cpu_count() or 1)  # 창을 나눠 듣는 갈래 수. CPU가 하나면 나누지 않는다. 창마다 따로 계산해서 점수는 같다
DATA = Path(os.environ.get("CAPTION_DATA") or Path(__file__).parent / ".cache")  # 모델을 두는 곳. .cache는 git에 올라가지 않는다
MODEL = DATA / "yamnet_wave15600.onnx"
SPLIT = DATA / "yamnet" / "split.onnx"  # 가중치를 옆의 split.bin으로 뺀 것. 여는 순간의 램이 17MB 적다


def check() -> None:
    with MODEL.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != C.MODEL_SHA256:
            raise ValueError("얌넷 모델 파일이 기대한 파일과 다릅니다.")


def split() -> None:
    check()
    SPLIT.parent.mkdir(parents=True, exist_ok=True)
    o = ort.SessionOptions()
    o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL  # 계산은 그대로 두고 저장하는 모양만 바꾼다
    o.optimized_model_filepath = str(SPLIT)
    o.add_session_config_entry("session.optimized_model_external_initializers_file_name", SPLIT.with_suffix(".bin").name)
    o.add_session_config_entry("session.optimized_model_external_initializers_min_size_in_bytes", "1024")
    ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"])


def load() -> ort.InferenceSession:
    if not SPLIT.exists():
        check()
    o = ort.SessionOptions()
    o.enable_cpu_mem_arena = o.enable_mem_pattern = False  # 미리 잡아 두는 램을 끈다
    o.intra_op_num_threads = 1  # CPU가 하나인 서버에서 여러 갈래로 나누면 16초까지 늘어난다
    return ort.InferenceSession(str(SPLIT if SPLIT.exists() else MODEL), o, providers=["CPUExecutionProvider"])


GROUPS = {g: sorted(ids) for g, (_, ids) in L.GROUPS.items()}


def window(model: ort.InferenceSession, pcm: bytes) -> dict[str, float] | None:
    """창 하나(0.975초)의 묶음별 점수. 너무 조용하면 None"""
    wav = np.frombuffer(pcm, "<i2").astype(np.float32) / 32768
    if np.sqrt(np.mean(wav**2)) < C.MIN_RMS:
        return None
    row = model.run(["scores"], {model.get_inputs()[0].name: wav})[0][0]
    return {g: round(float(row[ids].max()), 4) for g, ids in GROUPS.items()}


def listen(sound: Path) -> dict[str, list]:
    model = load()
    count = max(0, (sound.stat().st_size // 2 - C.WIN) // C.HOP + 1)
    rows: list = [None] * count  # 창마다 1줄. 너무 조용하면 None

    def hear(first: int) -> None:
        with sound.open("rb") as f:
            for i in range(first, count, WORKERS):
                f.seek(i * C.HOP * 2)
                rows[i] = window(model, f.read(C.WIN * 2))

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(hear, range(WORKERS)))  # list로 받아야 갈래에서 난 오류가 드러난다
    return {g: [row and row[g] for row in rows] for g in GROUPS}


if __name__ == "__main__":
    if sys.argv[1] == "--split":
        split()
    else:
        print(json.dumps(listen(Path(sys.argv[1]))))
