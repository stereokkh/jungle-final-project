"""검색 정답률을 재요. 시험지(dev.json)의 말로 검색하고 정답이 몇 번째인지 봐요.

python tests/search-eval/run.py http://localhost:8000
answers가 비어 있으면 결과가 하나도 없어야 정답이에요(없는 회차).
정답 영상이 그 서버에 없으면 점수에서 빼고 따로 알려 줘요.
"""

import json
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen


def get(path: str) -> dict:
    with urlopen(f"{sys.argv[1].rstrip('/')}/api/v1{path}", timeout=30) as reply:
        return json.load(reply)


def exists(video_id: str) -> bool:
    try:
        get(f"/videos/{video_id}")
    except HTTPError as error:
        if error.code == 404:
            return False
        raise
    return True


scores: dict[str, list[tuple[bool, bool]]] = {}
for question in json.loads(Path(__file__).with_name("dev.json").read_text("utf-8")):
    q, answers = question["q"], question["answers"]
    if answers and not any(exists(answer) for answer in answers):
        print(f"[뺌] {q}: 정답 영상이 이 서버에 없어요")
        continue
    items = get(f"/search?q={quote(q)}")["items"]
    hits = [item["video_id"] in answers for item in items] if answers else [not items]
    scores.setdefault(question["kind"], []).append((any(hits[:1]), any(hits[:3])))
    if not any(hits[:1]):
        place = hits.index(True) + 1 if True in hits else "없음"
        first = f"{items[0]['title'][:30]} ({items[0]['score']})" if items else "없음"
        print(f"[틀림] {q}: 정답 순위 {place}, 1번 결과 {first}")

scores["전체"] = [score for kind in scores.values() for score in kind]
for kind, rows in scores.items():
    top1, top3 = (sum(column) for column in zip(*rows, strict=True))
    print(f"{kind}: {len(rows)}개 중 1번이 정답 {top1}개, 3번 안에 정답 {top3}개")
