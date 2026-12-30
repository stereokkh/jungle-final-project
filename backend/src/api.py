from fastapi import APIRouter

from src.modules.community.comments import router as comments
from src.modules.community.reactions import router as reactions
from src.modules.cost.router import router as cost
from src.modules.description.router import router as description
from src.modules.history.router import router as history
from src.modules.live.router import router as live
from src.modules.search.router import router as search
from src.modules.sound.review import router as caption_review
from src.modules.sound.router import router as sound
from src.modules.stats.router import router as stats
from src.modules.upload.router import router as upload
from src.modules.users.router import router as users
from src.modules.videos.router import router as videos
from src.modules.voice.router import router as voice

api = APIRouter(prefix="/api/v1")


@api.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


for module in (videos, description, search, voice, sound):
    api.include_router(module)

# 비밀번호나 토큰을 쓰는 API. LOGIN_ENABLED=true일 때만 main.py가 열어요.
login_api = APIRouter(prefix="/api/v1")
for module in (
    users,
    history,
    cost,
    stats,
    upload,
    caption_review,
    reactions,
    comments,
    live,
):
    login_api.include_router(module)
