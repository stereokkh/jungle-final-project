from typing import Literal

from fastapi import APIRouter, Depends, Response

from src.modules.stats import aws
from src.modules.stats.read import collect
from src.modules.users.auth import require_admin

router = APIRouter(tags=["stats"], dependencies=[Depends(require_admin)])


@router.get("/admin/stats")
def read_stats(
    response: Response, hours: Literal["1", "24", "168", "720"] = "24"
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return collect(int(hours))


@router.get("/admin/aws")
def read_aws(response: Response) -> dict:
    """AWS 비용과 전송량. 느릴 수 있어서 다른 숫자와 따로 받아요."""
    response.headers["Cache-Control"] = "no-store"
    return aws.usage()
