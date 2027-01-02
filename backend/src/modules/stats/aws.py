from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import boto3
from botocore.config import Config
from psycopg.types.json import Jsonb

from src.db import connect

# CloudFront 배포. 영상은 Pro 요금제(월 $15)라 한 달 50TB까지예요.
CDN = {"site": "E30ZLUSHDV0KOB", "video": "E2FTJKDOJ7K4EZ"}
# 받은 것만 바꿔요. 비용 없이 전송량만 있으면 화면이 읽지 못해서 저장하지 않아요.
SAVE = """
UPDATE aws_usage SET data = coalesce(data, '{}') || %(new)s,
       fetched_at = CASE WHEN %(costs)s THEN now() ELSE fetched_at END
WHERE data IS NOT NULL OR %(costs)s
"""


def client(name: str):
    # 비용과 CloudFront 숫자는 서울이 아니라 us-east-1에만 있어요.
    once = {"total_max_attempts": 1}
    config = Config(connect_timeout=3, read_timeout=8, retries=once)
    return boto3.client(name, region_name="us-east-1", config=config)


def read_costs(today: date) -> dict:
    """최근 31일 비용. 한 번 물어볼 때마다 $0.01이에요."""
    ask = {
        "TimePeriod": {
            "Start": str(today - timedelta(days=30)),
            "End": str(today + timedelta(days=1)),
        },
        "Granularity": "DAILY",
        "Metrics": ["UnblendedCost"],
        "GroupBy": [
            {"Type": "DIMENSION", "Key": "SERVICE"},
            {"Type": "DIMENSION", "Key": "RECORD_TYPE"},
        ],
    }
    ce = client("ce")
    days, services = defaultdict(Decimal), defaultdict(Decimal)
    month = credit = Decimal(0)
    while True:
        page = ce.get_cost_and_usage(**ask)
        for result in page["ResultsByTime"]:
            day = result["TimePeriod"]["Start"]
            days[day] += 0
            this_month = day[:7] == str(today)[:7]
            for group in result["Groups"]:
                service, kind = group["Keys"]
                usd = Decimal(group["Metrics"]["UnblendedCost"]["Amount"])
                if kind in ("Credit", "Refund"):  # 깎아 준 돈이라 음수예요
                    credit += usd if this_month else 0
                    continue
                days[day] += usd
                if this_month:
                    services[service] += usd
                    month += usd
        if not page.get("NextPageToken"):
            break
        ask["NextPageToken"] = page["NextPageToken"]
    ranked = sorted(services.items(), key=lambda item: -item[1])
    return {
        "month_usd": str(month),
        "credit_usd": str(credit),
        "days": [{"day": day, "usd": str(usd)} for day, usd in sorted(days.items())],
        "services": [{"name": name, "usd": str(usd)} for name, usd in ranked if usd],
    }


def read_traffic(today: date) -> dict:
    """이번 달 CloudFront 전송량(바이트)과 요청 수."""
    queries = [
        {
            "Id": f"{name}_{metric.lower()}",
            "MetricStat": {
                "Metric": {
                    "Namespace": "AWS/CloudFront",
                    "MetricName": metric,
                    "Dimensions": [
                        {"Name": "DistributionId", "Value": distribution},
                        {"Name": "Region", "Value": "Global"},
                    ],
                },
                "Period": 86400,
                "Stat": "Sum",
            },
        }
        for name, distribution in CDN.items()
        for metric in ("BytesDownloaded", "Requests")
    ]
    start = datetime(today.year, today.month, 1, tzinfo=UTC)
    found = client("cloudwatch").get_metric_data(
        MetricDataQueries=queries, StartTime=start, EndTime=datetime.now(UTC)
    )
    return {r["Id"]: int(sum(r["Values"])) for r in found["MetricDataResults"]}


def usage() -> dict:
    """저장해 둔 값을 줘요. 전송량은 1시간, 비용은 하루가 지나면 다시 물어봐요."""
    with connect() as conn:
        # 여러 명이 동시에 열어도 한 명만 물어보게, 먼저 시각을 적은 쪽만 진행해요.
        mine = conn.execute(
            """UPDATE aws_usage SET tried_at = now()
               WHERE tried_at < now() - interval '1 hour'
               RETURNING fetched_at IS NULL
                      OR fetched_at < now() - interval '1 day' AS costs"""
        ).fetchone()
    error = None
    if mine:
        today = datetime.now(UTC).date()
        new = {}
        try:
            new["traffic"] = read_traffic(today)
            if mine["costs"]:
                new |= read_costs(today)
        except Exception as failure:
            error = type(failure).__name__
        if new:  # 비용이 실패해도 전송량은 저장해요
            with connect() as conn:
                conn.execute(SAVE, {"new": Jsonb(new), "costs": "month_usd" in new})
    with connect() as conn:
        row = conn.execute("SELECT fetched_at, data FROM aws_usage").fetchone()
    return {**(row or {"fetched_at": None, "data": None}), "error": error}
