"""짧은 시간에 너무 많이 하는 요청을 막아요."""

import time
from ipaddress import IPv6Address, ip_address
from threading import Lock
from typing import Annotated

from fastapi import Depends, Request

from src.errors import ApiError

# shortcut: API 서버가 한 대일 때만 정확해요. 여러 대가 되면 DB에 적어요.
MAX_KEYS = 10_000  # 넘으면 가장 오래 쓰지 않은 것부터 잊어요
times: dict[tuple, list[float]] = {}
lock = Lock()


def limit(key: tuple, most: int, seconds: int, message: str) -> None:
    """key가 seconds초 안에 most번을 넘으면 429를 보내요."""
    now = time.monotonic()
    # 읽고 적는 것을 묶어야, 한꺼번에 보내도 most번을 넘지 못해요.
    with lock:
        recent = [t for t in times.pop(key, []) if t > now - seconds]
        blocked = len(recent) >= most
        times[key] = recent if blocked else [*recent, now]
        if len(times) > MAX_KEYS:
            del times[next(iter(times))]
    if blocked:
        raise ApiError(429, "too_many_requests", message)


def forget(key: tuple) -> None:
    """방금 센 한 번을 빼요."""
    with lock:
        if times.get(key):
            times[key].pop()


def viewer_ip(request: Request) -> str | None:
    """접속한 사람의 주소. CloudFront를 거치지 않으면(개발용 서버) None이에요."""
    # Caddy가 넣어 줘요(infra/https-on-server.sh).
    # 앞쪽 값은 보낸 사람이 지어낼 수 있고, 맨 뒤는 CloudFront가 적어요.
    sent = request.headers.get("x-viewer-ip", "").rpartition(",")[2].strip()
    try:
        ip = ip_address(sent)
    except ValueError:
        return None
    # IPv6는 한 집이 주소를 아주 많이 가져서 앞 64비트로 묶어요.
    if isinstance(ip, IPv6Address):
        return str(IPv6Address(int(ip) >> 64 << 64))
    return str(ip)


ViewerIp = Annotated[str | None, Depends(viewer_ip)]
