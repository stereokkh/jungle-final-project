"""Hugging Face 형식의 whisper-small 계열 모델을 faster-whisper 형식으로 바꾼다.

python convert_whisper.py 원본폴더 새폴더
torch와 transformers 없이 돌도록 가중치 파일을 직접 읽는다. 낱말 목록은 이미 받아 둔 faster-whisper-small 것을 쓴다.
"""

import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from ctranslate2.converters import utils
from ctranslate2.specs import common_spec, whisper_spec
from faster_whisper.utils import download_model


def read_safetensors(path):
    raw = np.memmap(path, np.uint8, "r")
    size = int(raw[:8].view("<u8")[0])
    head = json.loads(raw[8:8 + size].tobytes())
    kinds = {"F32": np.float32, "F16": np.float16}
    out = {}
    for name, x in head.items():
        if name != "__metadata__":
            a, b = x["data_offsets"]
            data = raw[8 + size + a:8 + size + b].tobytes()
            out[name] = np.frombuffer(data, kinds[x["dtype"]]).reshape(x["shape"]).astype(np.float32)
    return out


def build(w, cfg):
    used = set()

    def get(name):
        used.add(name)
        return w[name]

    def linear(spec, name):
        spec.weight = get(name + ".weight")
        if name + ".bias" in w:
            spec.bias = get(name + ".bias")

    def norm(spec, name):
        spec.gamma, spec.beta = get(name + ".weight"), get(name + ".bias")

    def attention(spec, name, own):
        q, k, v = (common_spec.LinearSpec() for _ in range(3))
        for part, letter in ((q, "q"), (k, "k"), (v, "v")):
            linear(part, f"{name}.{letter}_proj")
            if f"{name}.{letter}_proj.bias" not in w:
                part.bias = np.zeros(part.weight.shape[0], np.float32)  # Whisper의 k에는 bias가 없다
        groups = [[q, k, v]] if own else [[q], [k, v]]
        for target, parts in zip(spec.linear, groups):
            utils.fuse_linear(target, parts)
        linear(spec.linear[-1], f"{name}.out_proj")

    spec = whisper_spec.WhisperSpec(cfg.encoder_layers, cfg.encoder_attention_heads,
                                    cfg.decoder_layers, cfg.decoder_attention_heads)
    for side, name in ((spec.encoder, "model.encoder"), (spec.decoder, "model.decoder")):
        side.position_encodings.encodings = get(name + ".embed_positions.weight")
        norm(side.layer_norm, name + ".layer_norm")
        for i, layer in enumerate(side.layer):
            here = f"{name}.layers.{i}"
            attention(layer.self_attention, here + ".self_attn", True)
            norm(layer.self_attention.layer_norm, here + ".self_attn_layer_norm")
            if side is spec.decoder:
                attention(layer.attention, here + ".encoder_attn", False)
                norm(layer.attention.layer_norm, here + ".encoder_attn_layer_norm")
            linear(layer.ffn.linear_0, here + ".fc1")
            linear(layer.ffn.linear_1, here + ".fc2")
            norm(layer.ffn.layer_norm, here + ".final_layer_norm")
    linear(spec.encoder.conv1, "model.encoder.conv1")
    linear(spec.encoder.conv2, "model.encoder.conv2")
    spec.decoder.embeddings.weight = get("model.decoder.embed_tokens.weight")
    spec.decoder.scale_embeddings = False
    spec.decoder.projection.weight = spec.decoder.embeddings.weight
    left = set(w) - used - {"proj_out.weight"}
    if left:
        raise ValueError(f"옮기지 못한 가중치: {sorted(left)[:5]}")
    return spec


def main(source, target):
    source, target = Path(source), Path(target)
    if target.exists():
        raise SystemExit(f"이미 있습니다: {target}")
    cfg = SimpleNamespace(**json.loads((source / "config.json").read_text(encoding="utf-8")))
    gen = json.loads((source / "generation_config.json").read_text(encoding="utf-8"))
    base = Path(download_model("small", local_files_only=True))
    words = (base / "vocabulary.txt").read_text(encoding="utf-8").split("\n")
    words = words[:-1] if words[-1] == "" else words
    old = json.loads((base / "config.json").read_text(encoding="utf-8"))
    if not len(words) == cfg.vocab_size == 51865 or cfg.d_model != 768:
        raise SystemExit("whisper-small 다국어 모델이 아닙니다.")
    spec = build(read_safetensors(source / "model.safetensors"), cfg)
    spec.register_vocabulary(words)
    spec.config.suppress_ids = gen.get("suppress_tokens") or old["suppress_ids"]
    spec.config.suppress_ids_begin = gen.get("begin_suppress_tokens") or old["suppress_ids_begin"]
    spec.config.alignment_heads = gen.get("alignment_heads") or old["alignment_heads"]
    spec.config.lang_ids = old["lang_ids"]
    spec.validate()
    spec.optimize(quantization="float16")
    target.mkdir(parents=True)
    spec.save(str(target))
    shutil.copy(base / "tokenizer.json", target)
    print("저장:", target)


if __name__ == "__main__":
    main(*sys.argv[1:])
