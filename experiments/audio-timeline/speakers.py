"""말한 구간들을 목소리가 비슷한 것끼리 묶는다.

전화 목소리는 음역이 좁아서 같은 사람도 덜 비슷하게 나온다. 그래서 원래 목소리끼리 견준 값과
둘 다 전화 음역으로 자른 뒤 견준 값을 평균한다.
"""

import numpy as np

SAME = 0.24  # 묶음 안의 모든 짝이 이보다 비슷해야 같은 사람으로 본다
SHORT = 0.7  # 이보다 짧은 말은 목소리가 불확실해서 묶음을 정한 뒤에 붙인다


def phone_band(wav, rate=16000):
    f = np.fft.rfft(wav)
    hz = np.fft.rfftfreq(len(wav), 1 / rate)
    f[(hz < 300) | (hz > 3400)] = 0
    return np.fft.irfft(f, len(wav)).astype(np.float32)


def similarity(clips, embed):
    out = 0
    for change in (lambda x: x, phone_band):
        e = np.array([embed(change(c)) for c in clips])
        e /= np.linalg.norm(e, axis=1, keepdims=True) + 1e-9
        out = out + e @ e.T / 2
    return out


def group(sim, lengths, count=None, same=SAME):
    """구간마다 화자 번호. count를 주면 그 수가 될 때까지 묶는다."""
    solid = [i for i, n in enumerate(lengths) if n >= SHORT]
    if len(solid) < (count or 1):
        solid = list(range(len(lengths)))
    groups = [[i] for i in solid]
    while len(groups) > (count or 1):
        score, a, b = max((sim[np.ix_(groups[a], groups[b])].min(), a, b)
                          for a in range(len(groups)) for b in range(a))
        if not count and score < same:
            break
        groups[b] += groups.pop(a)
    label = {i: k for k, g in enumerate(groups) for i in g}
    for i in range(len(lengths)):
        if i not in label:
            label[i] = int(np.argmax([sim[i, g].mean() for g in groups]))
    return [label[i] for i in range(len(lengths))]
