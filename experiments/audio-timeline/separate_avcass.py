"""영상 소리를 AV-CASS(소리만 보는 판)로 대사, 음악, 효과음으로 나눈다.

https://github.com/pantheon5100/AVCASS (MIT)의 추론 부분을 옮긴 것이다. 화면은 쓰지 않는다.
잡음에서 시작해 여러 번 고쳐 소리를 만들어 내는 방식이라 느리다. 논문은 128번 고친다.

    python separate_avcass.py 영상.mp4 -o 폴더 --steps 4
"""

import argparse
import sys
import time
import wave
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / ".cache" / "deps-avcass"))
MODEL = ROOT / ".cache" / "models" / "av-cass" / "ao_cass_checkpoint.pt"
RATE, SIZE, STEMS = 16000, 130816, ("speech", "sfx", "music")  # 모델이 내놓는 순서
FFT = dict(n_fft=510, hop_length=256, win_length=510, center=True)
FACTOR = 0.15


def scale(n, device):
    return torch.tensor([[2.2, 1.3], [2.2, 1.6], [2.2, 1.6]], device=device)[:n].reshape(1, n, 2, 1, 1)


def to_spec(wav):
    """(1, 표본) → (1, 2, 256, 512). 크기는 제곱근으로 눌러 넣는다."""
    x = torch.stft(wav, window=torch.hann_window(510, device=wav.device), return_complex=True, **FFT)
    x = torch.polar(x.abs().sqrt(), x.angle()) * FACTOR
    return (torch.view_as_real(x).permute(0, 3, 1, 2)[:, None] / scale(1, wav.device)).clamp(-1, 1)[:, 0]


def to_wav(spec):
    """(1, 6, 256, 512) → (3, 표본)"""
    x = spec.reshape(1, 3, 2, *spec.shape[-2:]).clamp(-1, 1) * scale(3, spec.device)
    x = torch.view_as_complex(x[0].permute(0, 2, 3, 1).contiguous()) / FACTOR
    x = torch.polar(x.abs() ** 2, x.angle())
    return torch.istft(x, window=torch.hann_window(510, device=spec.device), **FFT)


def load_model(device):
    from diffusers import UNet2DModel

    with torch.serialization.safe_globals([argparse.Namespace]):
        state = torch.load(MODEL, map_location="cpu", weights_only=True, mmap=True)["ema"]
    model = UNet2DModel(sample_size=(128, 256), in_channels=8, out_channels=6, attention_head_dim=8,
                        block_out_channels=(128, 128, 256, 256))
    model.load_state_dict({k.removeprefix("model."): v for k, v in state.items()})
    return model.to(device).eval()


def separate(model, wav, steps, seed=0):
    device = next(model.parameters()).device
    length = len(wav)
    wav = np.pad(wav, (0, max(0, SIZE - length)))
    starts = sorted({min(i, len(wav) - SIZE) for i in range(0, len(wav), SIZE - 256)})
    total, count = np.zeros((3, len(wav)), np.float32), np.zeros(len(wav), np.float32)
    noise = torch.Generator(device).manual_seed(seed)
    times = np.linspace(1, 0, steps + 1)
    with torch.inference_mode():
        for n, at in enumerate(starts, 1):
            t0 = time.perf_counter()
            mix = to_spec(torch.from_numpy(wav[at:at + SIZE]).to(device)[None])
            z = torch.randn(1, 6, *mix.shape[-2:], device=device, generator=noise)
            for t, after in zip(times, times[1:]):
                # 공개 코드는 float16을 쓰지만 MX450에서는 값이 깨지고 더 느렸다
                v = model(torch.cat([z, mix], 1), torch.tensor([t * 1000], device=device, dtype=torch.float32)).sample
                z = z + v * float(t - after)
            part = to_wav(z).cpu().numpy()
            if not np.isfinite(part).all():
                raise RuntimeError(f"{n}번째 조각의 계산이 깨졌습니다.")
            total[:, at:at + SIZE] += part
            count[at:at + SIZE] += 1
            print(f"{n}/{len(starts)} 조각, {time.perf_counter() - t0:.0f}초", flush=True)
    return dict(zip(STEMS, (total / count)[:, :length]))


def main():
    import timeline

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--steps", type=int, default=4)
    a = p.parse_args()
    wav = timeline.load_audio(a.file)
    result = separate(load_model(torch.device("cuda" if torch.cuda.is_available() else "cpu")), wav, a.steps)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for stem, y in result.items():
        with wave.open(str(out / f"{stem}.wav"), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    left = wav - sum(result.values())
    print(f"셋을 더한 것과 원본의 차이 {np.sqrt((left ** 2).mean() / (wav ** 2).mean()):.1%} → {out}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
