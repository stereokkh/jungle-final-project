"""말을 다른 소리 위에 섞어, 말이 커질수록 그 소리를 얼마나 놓치는지 잰다."""
import sys
import numpy as np
import onnxruntime as ort
import sounds, timeline as T

S = T.ROOT.parent / "narration-editor/data/samples"
SPEECH = ("스릴러.mp4", 3.5, 6.6)
CASES = [("드라마.mp4", 24.4, 26.8, "키보드 소리"), ("드라마.mp4", 10.9, 12.2, "기침"),
         ("드라마.mp4", 55.0, 56.8, "벌레 소리"), ("브이로그.mp4", 35.4, 38.5, "물소리"),
         ("요리.mp4", 35.3, 38.3, "음악"), ("브이로그.mp4", 15.0, 18.0, "음악")]
sys.stdout.reconfigure(encoding="utf-8")
sess = ort.InferenceSession(str(T.MODELS / "yamnet_wave15600.onnx"), providers=["CPUExecutionProvider"])
names = sounds.load_names(T.MODELS / "yamnet_class_map.csv")
cache = {}
def cut(f, a, b):
    if f not in cache: cache[f] = T.load_audio(S / f)
    return cache[f][int(a * T.SR):int(b * T.SR)]
rms = lambda x: float(np.sqrt(np.mean(x ** 2)))
talk = cut(*SPEECH)
print("소리        말없음  말=소리  말+6dB  말+12dB")
for f, a, b, want in CASES:
    bed = cut(f, a, b); row = []
    for db in (None, 0, 6, 12):
        mix = bed if db is None else bed + np.resize(talk, len(bed)) * rms(bed) / rms(talk) * 10 ** (db / 20)
        mix = mix / max(1, np.abs(mix).max())
        got = sounds.find_sounds(sounds.yamnet_scores(mix, sess), names, len(mix) / T.SR)
        hit = [s for s in got if want in (s["label"], s["group"], *s["also"])]
        row.append(f"{max(s['score'] for s in hit):.2f}" if hit else "놓침")
    print(want, f, *row, sep="\t")

# 기준을 낮추면 살아나는가: 섞은 소리의 원래 점수와, 말만 있을 때 그 이름에 붙는 점수를 비교한다.
def top(wav, want):
    sc = sounds.yamnet_scores(wav, sess)
    for broad, bl, det in sounds.GROUPS:
        labels = det.get(want) or (bl + sum(det.values(), []) if broad == want else None)
        if labels:
            return float(sc[:, [names.index(x) for x in labels]].max())
print("\n소리        말=소리  말+6dB  말+12dB  말만")
for f, a, b, want in CASES:
    bed = cut(f, a, b); row = []
    for db in (0, 6, 12):
        mix = bed + np.resize(talk, len(bed)) * rms(bed) / rms(talk) * 10 ** (db / 20)
        row.append(f"{top(mix / max(1, np.abs(mix).max()), want):.3f}")
    print(want, f, *row, f"{top(talk, want):.3f}", sep="\t")
