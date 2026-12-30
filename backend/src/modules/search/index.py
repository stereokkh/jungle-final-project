import hashlib
import logging
import os
import re
import threading
import time
from pathlib import Path

import numpy as np
import sentencepiece

from src.db import connect
from src.modules.search.e5_small import E5Small
from src.modules.search.letters import Letters

logger = logging.getLogger("uvicorn.error")
MODEL_DIR = Path(os.environ.get("SEARCH_MODEL_DIR", "/app/model"))
MODEL = "multilingual-e5-small"  # 모델을 바꾸면 벡터를 모두 다시 계산해요
MIN_SCORE = 0.84  # 이보다 낮으면 맞는 영상이 없다고 봐요. 가짜 영상으로 정한 값이에요
LIMIT = 20
# 글자가 비슷한 정도(0~1)로 정한 값이에요. 가짜 영상과 진짜 영상의 질문으로 골랐어요.
LETTERS_OK = 0.45  # 이 이상이면 뜻 점수가 낮아도 결과에 넣어요
LETTERS_FROM, LETTERS_WEIGHT = 0.3, 0.3  # 0.3을 넘은 만큼의 0.3배를 순서에 더해요
# '등산 영상 찾아 줘'에서 '등산'만 남겨요.
ASKING = re.compile(
    r"\s*(?:(?:동?영상|비디오)[을를]?)?\s*좀?\s*"
    r"(?:(?:찾아|틀어|보여|검색해|재생해)\s?(?:줘요?|주세요))?[\s.?!]*$"
)

VIDEOS = """
SELECT v.video_id, v.title, c.name, v.tags, v.description, s.text_hash, s.vector,
       left(concat_ws(' ', v.title, c.name, array_to_string(v.tags, ' '),
                      v.description), 512) AS text
FROM videos v JOIN channels c ON c.id = v.channel_id
LEFT JOIN search_vectors s USING (video_id)
WHERE v.status = 'published'
"""
SAVE = """
INSERT INTO search_vectors (video_id, text_hash, vector) VALUES (%s, %s, %s)
ON CONFLICT (video_id) DO UPDATE
SET text_hash = EXCLUDED.text_hash, vector = EXCLUDED.vector
"""


def flat(text: str) -> str:
    return "".join(text.lower().split())


class Index:
    def __init__(self):
        self.model = self.words = self.found = None
        self.checked = 0.0
        self.refreshing = threading.Lock()
        self.computing = threading.Lock()

    def embed(self, text: str) -> np.ndarray:
        ids = self.words.encode(text.strip())[:510]
        # XLM-R 번호: <s>=0, </s>=2, <unk>=3, 나머지는 sentencepiece 번호 + 1
        ids = [0, *(i + 1 if i else 3 for i in ids), 2]
        with self.computing:  # 한 번에 하나씩. 여럿이 같이 계산하면 서로 느려져요
            return self.model.vectors([ids])[0]

    def refresh(self):
        """공개된 영상을 읽고, 벡터가 없는 것만 계산해요. 끝난 것부터 저장해요."""
        if self.model is None:
            name = str(MODEL_DIR / "sentencepiece.bpe.model")
            self.words = sentencepiece.SentencePieceProcessor(model_file=name)
            self.model = E5Small(str(MODEL_DIR / "model.safetensors"))
        vectors = []
        with connect() as conn:
            conn.autocommit = True  # 중간에 꺼져도 끝난 것은 남아요
            rows = conn.execute(VIDEOS).fetchall()
            for row in rows:
                key = f"{MODEL} {row['text']}".encode()
                digest = hashlib.sha256(key).hexdigest()
                if row["text_hash"] == digest:
                    vectors.append(np.frombuffer(row["vector"], "<f4"))
                    continue
                vectors.append(self.embed(f"passage: {row['text']}"))
                data = vectors[-1].astype("<f4").tobytes()
                conn.execute(SAVE, (row["video_id"], digest, data))
        matrix = np.array(vectors, dtype=np.float32).reshape(-1, 384)
        names = [f"{flat(row['title'])}\n{flat(row['name'])}" for row in rows]
        self.found = [row["video_id"] for row in rows], names, matrix, Letters(rows)

    def keep_fresh(self):
        """1분에 한 번, 뒤에서 새 영상을 읽어요. 실패하면 있던 것으로 찾아요."""
        if time.monotonic() - self.checked < 60 and self.checked:
            return
        if self.refreshing.acquire(blocking=False):
            self.checked = time.monotonic()
            threading.Thread(target=self._refresh, daemon=True).start()

    def _refresh(self):
        try:
            self.refresh()
        except Exception:
            logger.exception("검색을 준비하지 못했어요")
        finally:
            self.refreshing.release()

    def search(self, words: str) -> list[tuple[str, float]] | None:
        """(video_id, 점수)를 잘 맞는 순서로. 아직 준비 중이면 None."""
        self.keep_fresh()
        if self.found is None:
            return None
        ids, names, matrix, letters = self.found
        scores = matrix @ self.embed(f"query: {words}")
        # 짧은 말은 점수가 낮아요. 제목이나 채널 이름에 그대로 있으면 앞에 넣어요.
        # 한 글자('비')는 '비밀'에도 있어서 점수로만 찾아요.
        asked = ASKING.sub("", words)
        said = flat(asked)
        exact = np.array([len(said) > 1 and said in name for name in names], bool)
        # '짐장 김치'처럼 틀린 말은 글자가 비슷한 영상을 올려요.
        close = letters.scores(asked)
        order = scores + LETTERS_WEIGHT * np.maximum(0, close - LETTERS_FROM)
        wanted = exact | (close >= LETTERS_OK) | (scores >= MIN_SCORE)
        best = np.lexsort((-order, ~exact, ~wanted))[:LIMIT]
        return [(ids[i], float(scores[i])) for i in best if wanted[i]]


index = Index()
