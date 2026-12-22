from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api import api
from src.config import settings

app = FastAPI(title="jungle-final-project")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api)
