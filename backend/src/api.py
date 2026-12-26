from fastapi import APIRouter

from src.modules.cost.router import router as cost
from src.modules.description.router import router as description
from src.modules.history.router import router as history
from src.modules.search.router import router as search
from src.modules.sound.review import router as caption_review
from src.modules.sound.router import router as sound
from src.modules.users.router import router as users
from src.modules.videos.router import router as videos
from src.modules.voice.router import router as voice

api = APIRouter(prefix="/api/v1")


@api.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


modules = (videos, users, history, description, search, voice, sound, cost)
for module in (*modules, caption_review):
    api.include_router(module)
