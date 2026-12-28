"""오타가 있거나 잘못 들은 말을 글자가 비슷한 정도로 찾아요. 뜻(벡터)은 보지 않아요."""

import re
import unicodedata
from itertools import pairwise

import numpy as np

WORD = re.compile(r"[0-9a-z]+|[가-힣]+")
PARTICLE = re.compile(
    r"(?<=[가-힣]{2})(?:에서|으로|부터|까지|하고|이랑|은|는|이|가|을|를|의|에|로|와|과|도|만|랑)$"
)
# 큰 것부터 적어요. 한 낱말이 여러 곳에 있으면 앞의 것을 써요.
WEIGHTS = {"title": 1.0, "name": 0.8, "tags": 0.7, "description": 0.35}
CANDIDATES = 60  # 말한 낱말마다 자세히 비교할 낱말 수
ROUGH = 0.25  # 자모 3개씩 묶은 것이 이만큼 겹쳐야 자세히 비교해요
SIMILAR = 0.6  # 자모 10개 중 4개까지 달라도 비슷한 말로 봐요


def split_words(text: str) -> list[str]:
    return [PARTICLE.sub("", word) for word in WORD.findall(text.lower())]


def jamo(text: str) -> str:
    """'김'을 'ㄱㅣㅁ'으로 나눠요. '짐장'과 '김장'은 여섯 개 중 하나만 달라요."""
    return unicodedata.normalize("NFD", text)


def triples(word: str) -> set[str]:
    letters = f"^{jamo(word)}$"
    return {letters[i : i + 3] for i in range(len(letters) - 2)}


def edits(a: str, b: str) -> int:
    """a를 b로 바꾸려면 넣거나 빼거나 바꿔야 하는 글자 수(편집 거리)."""
    row = list(range(len(b) + 1))
    for i, c in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, d in enumerate(b, 1):
            before, row[j] = (
                row[j],
                min(row[j] + 1, row[j - 1] + 1, before + (c != d)),
            )
    return row[-1]


class Letters:
    """영상에 나온 낱말의 사전이에요. 영상 목록이 바뀌면 새로 만들어요."""

    def __init__(self, videos: list[dict]):
        self.count = len(videos)
        self.found_in: dict[str, dict[int, float]] = {}  # 낱말 → {영상 자리: 무게}
        for i, video in enumerate(videos):
            for field, weight in WEIGHTS.items():
                text = video[field] or ""
                words = split_words(text if isinstance(text, str) else " ".join(text))
                if field != "description":  # '홈트레이닝'으로 '홈 트레이닝'을 찾아요
                    words += [a + b for a, b in pairwise(words)]
                for word in words:
                    self.found_in.setdefault(word, {}).setdefault(i, weight)
        self.words = list(self.found_in)
        self.sizes = np.array([len(triples(word)) for word in self.words])
        with_triple: dict[str, list[int]] = {}
        for i, word in enumerate(self.words):
            for triple in triples(word):
                with_triple.setdefault(triple, []).append(i)
        self.with_triple = {t: np.array(i, np.int32) for t, i in with_triple.items()}

    def similar(self, said: str) -> dict[str, float]:
        """비슷한 사전 낱말과 비슷한 정도(같으면 1)."""
        parts = triples(said)
        lists = [self.with_triple[t] for t in parts if t in self.with_triple]
        if not lists:
            return {}
        shared = np.bincount(np.concatenate(lists), minlength=len(self.words))
        rough = 2 * shared / (self.sizes + len(parts))
        near = np.argsort(-rough, kind="stable")[:CANDIDATES]
        said = jamo(said)
        scores = {}
        for i in near[rough[near] >= ROUGH]:
            word = jamo(self.words[i])
            scores[self.words[i]] = 1 - edits(said, word) / max(len(said), len(word))
        return {word: score for word, score in scores.items() if score >= SIMILAR}

    def scores(self, text: str) -> np.ndarray:
        """영상마다 0~1. 낱말이 모두 제목에 있으면 1. 드문 낱말을 크게 쳐요."""
        total, full = np.zeros(self.count, np.float32), 0.0
        said = split_words(text)
        said = [word for word in said if len(word) > 1 or word.isdigit()]
        for word in said + [a + b for a, b in pairwise(said)]:
            near = self.similar(word)
            best = np.zeros(self.count, np.float32)
            for known, score in near.items():
                for i, weight in self.found_in[known].items():
                    best[i] = max(best[i], score * weight)
            closest = max(near, key=near.get, default=None)
            videos = len(self.found_in[closest]) if closest else 1
            rare = np.log(1 + self.count / videos)
            total += rare * best
            full += rare
        return total / full if full else total
