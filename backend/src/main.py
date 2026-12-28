from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api import api, login_api
from src.config import settings
from src.errors import add_error_handlers
from src.modules.stats.record import count_calls, saving

app = FastAPI(title="jungle-final-project", lifespan=saving)
add_error_handlers(app)  # CORS보다 먼저 넣어야 500에도 CORS 머리글이 붙어요
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.middleware("http")(count_calls)  # 마지막에 넣어야 모든 응답을 세요
app.include_router(api)
if settings.login_enabled:
    app.include_router(login_api)
