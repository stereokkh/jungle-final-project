"""방송별 채팅방. 지금 보고 있는 사람에게 새 채팅을 보내요."""

from asyncio import Queue
from collections import defaultdict

WAITING = 100  # 한 사람에게 밀릴 수 있는 채팅 수

# shortcut: 이 서버 프로그램 하나의 메모리에만 있어요.
# API를 두 개 이상 켜면 PostgreSQL의 LISTEN/NOTIFY로 서로 알려야 해요.
rooms: defaultdict[str, set[Queue]] = defaultdict(set)


def viewers(live_id: str) -> int:
    return len(rooms.get(live_id, ()))


def join(live_id: str) -> Queue:
    queue = Queue(WAITING)
    rooms[live_id].add(queue)
    return queue


def leave(live_id: str, queue: Queue) -> None:
    rooms[live_id].discard(queue)
    if not rooms[live_id]:
        del rooms[live_id]


def send(live_id: str, chat_id: int, text: str) -> None:
    for queue in rooms.get(live_id, ()):
        if queue.full():
            # 너무 느린 사람은 끊어요. 다시 연결하면 최근 채팅부터 받아요.
            while not queue.empty():
                queue.get_nowait()
            queue.put_nowait(None)
        else:
            queue.put_nowait((chat_id, text))
