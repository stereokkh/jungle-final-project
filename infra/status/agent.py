"""서버의 상태를 1분마다 DB에 적어요. 메인 서버와 라이브 서버에서 하나씩 돌아요.

현황 화면(/admin.html)이 이 기록을 읽어요. 메인 서버에서는 디스코드 현황 메시지도 고쳐요.
API와 따로 돌아서, API가 죽어도 디스코드에서 알 수 있어요.
"""

import os
import re
import shutil
import signal
import sys
import time
from pathlib import Path
from urllib.request import urlopen

SERVER = os.environ["SERVER"]  # main 또는 live
PROC = Path(os.environ.get("PROC", "/proc"))
EVENTS = Path(os.environ.get("EVENTS", "/rec/events"))  # 방송 조각이 생길 때마다 한 줄 늘어요
SAVE = """
INSERT INTO server_stats
    (server, at, cpu, memory, disk, sent_bytes, received_bytes, broadcasts, booted_at, api_ok)
VALUES (%s, date_trunc('minute', now()), %s, %s, %s, %s, %s, %s,
        now() - make_interval(secs => %s), %s)
ON CONFLICT (server, at) DO NOTHING
"""
FORGET = "DELETE FROM server_stats WHERE server = 'live' AND at > now() - interval '3 minutes'"


def cpu_times():
    """(일한 시간, 전체 시간). 두 번 재서 빼면 그사이의 사용률이 나와요."""
    times = [int(n) for n in (PROC / "stat").read_text().splitlines()[0].split()[1:9]]
    return sum(times) - times[3] - times[4], sum(times)


def network():
    """(받은 바이트, 보낸 바이트). 인터넷에 연결된 장치만 세요."""
    routes = [line.split() for line in (PROC / "net/route").read_text().splitlines()[1:]]
    device = next(r[0] for r in routes if r[1] == "00000000")
    text = (PROC / "net/dev").read_text()
    numbers = re.search(rf"^\s*{re.escape(device)}:(.*)$", text, re.M)[1].split()
    return int(numbers[0]), int(numbers[8])


def memory():
    kb = dict(re.findall(r"^(\w+):\s+(\d+)", (PROC / "meminfo").read_text(), re.M))
    return round(100 - int(kb["MemAvailable"]) / int(kb["MemTotal"]) * 100)


def broadcasts(now):
    """최근 15초 안에 조각이 나온 방송의 수."""
    if not EVENTS.exists():
        return 0
    with EVENTS.open("rb") as file:
        file.seek(max(0, EVENTS.stat().st_size - 100_000))
        text = file.read().decode(errors="ignore")
    parts = re.findall(r"^seg live/(\S+) \S*/(\d+)-\d+\.ts", text, re.M)
    return len({name for name, began in parts if now - int(began) < 15})


def api_ok():
    try:
        with urlopen(os.environ.get("API", "http://localhost") + "/api/v1/health", timeout=5) as reply:
            return reply.status == 200
    except OSError:
        return False


def secret(name):
    """'database-url' → 환경 변수 DATABASE_URL, 없으면 AWS에 넣어 둔 값."""
    if value := os.environ.get(name.upper().replace("-", "_")):
        return value
    import boto3

    ssm = boto3.client("ssm", region_name="ap-northeast-2")
    return ssm.get_parameter(Name=f"/audivia/{name}", WithDecryption=True)["Parameter"]["Value"]


def step(name, work):
    """하나가 실패해도 나머지는 해요. 글에 비밀 주소가 나올 수 있어서 종류만 남겨요."""
    try:
        work()
    except Exception as error:
        code = getattr(error, "code", "")
        print(time.strftime("%H:%M"), f"{name} 실패:", type(error).__name__, code)


def save(row):
    from src.config import settings
    from src.db import connect

    # 비밀번호가 바뀌어도 이어지게 매번 다시 읽어요.
    settings.database_url = secret("database-url")
    with connect() as conn:
        conn.execute(SAVE, row)


def leave(*_):
    """라이브 서버가 꺼질 때 마지막 기록을 지워요. 안 그러면 현황이 3분쯤 늦게 꺼짐으로 바뀌어요."""
    from src.db import connect

    def forget():
        with connect() as conn:
            conn.execute(FORGET)

    step("끄는 기록", forget)
    sys.exit()


def show():
    from src.modules.stats.discord import publish

    publish(secret("discord-status"))


def main():
    if SERVER == "live":
        signal.signal(signal.SIGTERM, leave)
    before, sent_before = cpu_times(), network()
    # 막 켜진 라이브 서버는 첫 기록을 바로 보내서 현황이 빨리 켜짐으로 바뀌어요.
    first = 5 if SERVER == "live" else 0
    while True:
        time.sleep(first or 60 - time.time() % 60)
        first = 0
        after, sent = cpu_times(), network()
        cpu = round((after[0] - before[0]) / max(after[1] - before[1], 1) * 100)
        received, out = (max(0, a - b) for a, b in zip(sent, sent_before))
        before, sent_before = after, sent
        disk = shutil.disk_usage("/")
        uptime = float((PROC / "uptime").read_text().split()[0])
        row = [SERVER, cpu, memory(), round(disk.used / disk.total * 100)]
        row += [out, received, broadcasts(time.time()), uptime, api_ok() if SERVER == "main" else None]
        step("상태 기록", lambda: save(row))
        if SERVER == "main":
            step("디스코드", show)


if __name__ == "__main__":
    main()
