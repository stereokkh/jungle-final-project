import psycopg
from psycopg.rows import dict_row

from src.config import settings


def connect() -> psycopg.Connection:
    """DB에 연결해요. `with connect() as conn:`으로 쓰고, 결과는 dict로 나와요."""
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL이 없어요")
    # shortcut: 부를 때마다 새로 연결해요. 1/11 부하 테스트 전에 연결 풀로 바꿔요.
    try:
        return psycopg.connect(
            settings.database_url,
            connect_timeout=3,
            options="-c statement_timeout=3000 -c timezone=UTC",
            row_factory=dict_row,
        )
    except psycopg.Error as error:
        # 원래 오류 글에는 비밀번호가 든 주소가 나올 수 있어서 종류만 남겨요.
        name = type(error).__name__
        raise RuntimeError(f"DB에 연결하지 못했어요: {name}") from None
