import atexit
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from src.config import settings

# 연결에 실패한 까닭에는 비밀번호가 든 주소가 나올 수 있어서 기록하지 않아요.
logging.getLogger("psycopg.pool").setLevel(logging.ERROR)

MOST = 10  # 연결 수. 넘치는 요청은 앞 요청이 끝나기를 기다려요
_pools: dict[str, ConnectionPool] = {}
_lock = Lock()


def _pool(url: str) -> ConnectionPool:
    with _lock:  # 처음에 여러 요청이 함께 와도 하나만 만들어요
        if url not in _pools:
            _pools[url] = ConnectionPool(
                url,
                min_size=1,
                max_size=MOST,
                timeout=3,
                kwargs={
                    "connect_timeout": 3,
                    "options": "-c statement_timeout=3000 -c timezone=UTC",
                    "row_factory": dict_row,
                    # 표가 바뀐 뒤 옛 준비 문장을 쓰면 오류가 나서 준비하지 않아요.
                    "prepare_threshold": None,
                },
                open=True,
            )
            atexit.register(_pools[url].close)
        return _pools[url]


def _borrow(pool: ConnectionPool) -> psycopg.Connection:
    """살아 있는 연결을 줘요. DB가 다시 켜지면 열어 둔 연결이 모두 끊겨 있어요.

    ConnectionPool의 check를 쓰면 끊긴 것마다 1초, 2초씩 쉬어서 3초를 넘겨요.
    앞에서 켠 autocommit은 풀이 되돌리지 않아서 여기서 꺼요.
    켜져 있으면 저장을 취소할 수 없어요.
    """
    for left in range(MOST, -1, -1):
        conn = pool.getconn()
        try:
            if left:  # 마지막 한 번은 확인하지 않고 줘요
                pool.check_connection(conn)
            conn.autocommit = False
            return conn
        except psycopg.Error:
            pool.putconn(conn)  # 끊긴 연결은 풀이 버리고 새로 열어요
            if not left:
                raise


@contextmanager
def connect() -> Iterator[psycopg.Connection]:
    """DB 연결을 빌려요. `with connect() as conn:`으로 쓰고, 결과는 dict로 나와요.

    끝나면 저장하고, 오류가 나면 되돌려요. 연결은 닫지 않고 다음 요청이 다시 써요.
    """
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL이 없어요")
    try:
        pool = _pool(settings.database_url)
        conn = _borrow(pool)
    except psycopg.Error as error:
        # 원래 오류 글에는 비밀번호가 든 주소가 나올 수 있어서 종류만 남겨요.
        name = type(error).__name__
        raise RuntimeError(f"DB에 연결하지 못했어요: {name}") from None
    try:
        with conn:
            yield conn
    finally:
        pool.putconn(conn)
