"""영상 소리를 대사, 음악, 효과음 세 개의 WAV로 나눈다 (Bandit v2).

모델 구조는 https://github.com/kwatcharasupat/bandit-v2 (Apache-2.0)를 추론에 필요한 만큼만 옮긴 것이다.
PyTorch가 필요해서 frame-select의 파이썬으로 돌린다.

    python separate.py 영상.mp4 -o 폴더
"""

import argparse
import sys
import time
import wave
from pathlib import Path

import numpy as np
import torch
from torch import nn

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / ".cache" / "models" / "bandit-v2" / "checkpoint-multi.ckpt"
RATE, NFFT, HOP, BANDS, EMB, RNN, MLP, LAYERS = 48000, 2048, 512, 64, 128, 256, 512, 16
STEMS = ("speech", "music", "sfx")


def bands():
    """겹치는 주파수 대역 64개와 겹친 곳을 고르게 나누는 무게."""
    df, top = RATE / NFFT, NFFT // 2 + 1
    center = np.geomspace(df, RATE / 2, BANDS)
    ratio = 2 ** (np.log2(RATE / 2 / df) / BANDS)
    low, high = np.floor(center / ratio / df).astype(int), np.ceil(center * ratio / df).astype(int)
    grid = np.zeros((BANDS, top))
    for i in range(BANDS):
        grid[i, low[i]:high[i] + 1] = 1
    grid[0, :low[0]] = 1
    grid[-1, high[-1] + 1:] = 1
    share = grid / grid.sum(0)
    out = []
    for i in range(BANDS):
        on = np.nonzero(grid[i])[0]
        out.append((on[0], on[-1] + 1, torch.tensor(share[i, on[0]:on[-1] + 1], dtype=torch.float32)))
    return out


class Residual(nn.Module):
    def __init__(self):
        super().__init__()
        self.norm = nn.LayerNorm(EMB)
        self.rnn = nn.GRU(EMB, RNN, batch_first=True, bidirectional=True)
        self.fc = nn.Linear(2 * RNN, EMB)

    def forward(self, z):
        a, b, c, d = z.shape
        return z + self.fc(self.rnn(self.norm(z).reshape(a * b, c, d))[0].reshape(a, b, c, -1))


class Bandit(nn.Module):
    def __init__(self):
        super().__init__()
        self.bands = bands()
        self.enter = nn.ModuleList(nn.Sequential(nn.LayerNorm(2 * (e - s)), nn.Linear(2 * (e - s), EMB))
                                   for s, e, _ in self.bands)
        self.body = nn.ModuleList(Residual() for _ in range(LAYERS))
        self.leave = nn.ModuleDict({stem: nn.ModuleList(
            nn.Sequential(nn.LayerNorm(EMB), nn.Sequential(nn.Linear(EMB, MLP), nn.Tanh()),
                          nn.Sequential(nn.Linear(MLP, 4 * (e - s)), nn.GLU(-1)))
            for s, e, _ in self.bands) for stem in STEMS})
        self.register_buffer("window", torch.hann_window(NFFT), persistent=False)

    def forward(self, wav):
        """(묶음, 표본) → 이름별 (묶음, 표본)"""
        scale = self.window.square().sum().sqrt()
        x = torch.stft(wav, NFFT, HOP, window=self.window, pad_mode="reflect", return_complex=True) / scale
        x = x.transpose(1, 2)  # 묶음, 시간, 주파수
        z = torch.stack([f(torch.view_as_real(x[:, :, s:e]).flatten(2)) for f, (s, e, _) in zip(self.enter, self.bands)], 1)
        for layer in self.body:  # 시간 방향과 대역 방향을 번갈아 본다
            z = layer(z).transpose(1, 2)
        out = {}
        for stem, heads in self.leave.items():
            mask = torch.zeros_like(x)
            for i, (head, (s, e, share)) in enumerate(zip(heads, self.bands)):
                m = head(z[:, i]).unflatten(-1, (e - s, 2)).float().contiguous()
                mask[:, :, s:e] += torch.view_as_complex(m) * share.to(x.device)
            out[stem] = torch.istft((x * mask).transpose(1, 2) * scale, NFFT, HOP, window=self.window, length=wav.shape[-1])
        return out


def convert(state):
    """공개 파일의 이름표를 위 구조의 이름표로 바꾼다."""
    out = {}
    for key, value in state.items():
        p = [x for x in key.split(".") if x not in ("model", "_orig_mod")]
        if p[0] == "band_split":  # band_split.norm_fc_modules.3.combined.0.weight
            out[".".join(["enter", p[2], *p[4:]])] = value
        elif p[0] == "tf_model":  # tf_model.seqband.6.rnn.weight_ih_l0 (홀수 칸은 축 바꾸기라 비어 있다)
            out[".".join(["body", str(int(p[2]) // 2), *p[3:]])] = value
        elif p[0] == "mask_estim" and p[4:5] == ["combined"]:
            out[".".join(["leave", p[1], p[3], *p[5:]])] = value
    return out


def load_model(device):
    data = torch.load(MODEL, map_location="cpu", weights_only=True, mmap=True)
    model = Bandit()
    model.load_state_dict(convert(data.get("state_dict", data)))  # 하나라도 안 맞으면 여기서 멈춘다
    return model.to(device).eval()


def separate(model, wav, chunk=8.0, overlap=2):
    """긴 소리를 조각내 돌리고 서로 겹치게 이어 붙인다."""
    device = next(model.parameters()).device
    size = int(chunk * RATE)
    step = size // overlap
    padded = np.pad(wav, (size, size + step))
    total = {s: np.zeros(len(padded), np.float32) for s in STEMS}
    window = np.hanning(size + 1)[:-1].astype(np.float32) * 2 / overlap
    with torch.inference_mode():
        for at in range(0, len(padded) - size + 1, step):
            part = padded[at:at + size]
            if not part.any():
                continue
            for stem, y in model(torch.from_numpy(part.copy())[None].to(device)).items():
                total[stem][at:at + size] += y[0].float().cpu().numpy() * window
    return {s: y[size:size + len(wav)] for s, y in total.items()}


def load_audio(path):
    import av

    parts = []
    with av.open(str(path)) as box:
        if not box.streams.audio:
            raise ValueError("소리가 없는 파일입니다.")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=RATE)
        for frame in [*box.decode(audio=0), None]:
            parts += [f.to_ndarray().reshape(-1) for f in resampler.resample(frame)]
    return np.concatenate(parts).astype(np.float32)


def save(path, wav):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(wav, -1, 1) * 32767).astype("<i2").tobytes())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--cpu", action="store_true")
    a = p.parse_args()
    device = "cuda" if torch.cuda.is_available() and not a.cpu else "cpu"
    wav = load_audio(a.file)
    model = load_model(device)
    t0 = time.perf_counter()
    result = separate(model, wav)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for stem, y in result.items():
        save(out / f"{stem}.wav", y)
    left = wav - sum(result.values())
    print(f"{len(wav) / RATE:.1f}초 소리, 나누기 {time.perf_counter() - t0:.1f}초 ({device}), "
          f"셋을 더한 것과 원본의 차이 {np.sqrt((left ** 2).mean() / (wav ** 2).mean()):.1%} → {out}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
