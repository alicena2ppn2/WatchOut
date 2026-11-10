from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import evaluation, events, jobs, labels, metrics, reports, videos
from app.config import settings

# DB 스키마는 Alembic으로 관리한다: `alembic upgrade head` (backend/README.md 참고)
app = FastAPI(title="WatchOut! API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(videos.router)
app.include_router(jobs.router)
app.include_router(events.router)
app.include_router(reports.router)
app.include_router(metrics.router)
app.include_router(labels.router)
app.include_router(evaluation.router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}
