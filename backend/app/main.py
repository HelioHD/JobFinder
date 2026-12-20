from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.applications import router as applicationsRouter
from app.api.courses import router as coursesRouter
from app.api.dashboard import router as dashboardRouter
from app.api.exports import router as exportsRouter
from app.api.filters import router as filtersRouter
from app.api.jobs import router as jobsRouter
from app.api.linkedin import router as linkedinRouter
from app.api.outbox import router as outboxRouter
from app.api.profile import router as profileRouter
from app.api.resume import router as resumeRouter
from app.api.scores import router as scoresRouter
from app.api.settings import router as settingsRouter
from app.bootstrap import init
from app.config import getSettings
from app.scrapers.base import registry
from app.services import outbox_service, resume_review, scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

settings = getSettings()
init()


@asynccontextmanager
async def lifespan(_: FastAPI):  # noqa: ANN201
    resume_review.failInterrupted()
    outbox_service.releaseInterrupted()
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown()


app = FastAPI(
    title="JobFinder API",
    description="Busca de vagas multi-fonte com filtros customizáveis e alertas por e-mail.",
    version="0.17.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.corsOrigins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "version": app.version,
        "emailConfigured": settings.emailConfigured,
        "schedulerRunning": scheduler.scheduler.running,
        "registeredSources": [source.id.value for source in registry.infoList()],
    }


app.include_router(jobsRouter)
app.include_router(filtersRouter)
app.include_router(settingsRouter)
app.include_router(coursesRouter)
app.include_router(profileRouter)
app.include_router(scoresRouter)
app.include_router(linkedinRouter)
app.include_router(resumeRouter)
app.include_router(applicationsRouter)
app.include_router(outboxRouter)
app.include_router(dashboardRouter)
app.include_router(exportsRouter)
