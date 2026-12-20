from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel

from app.models.job import Job, JobFilter, JobSource, utcNow
from app.scrapers.base import BaseScraper, ScrapeError, registry
from app.services.db import query, transaction

SOURCE_TIMEOUT_SECONDS = 150
HISTORY_WINDOW = 20
KEPT_RUNS_PER_SOURCE = 200
MAX_ERROR_CHARS = 500

HealthStatus = Literal["ok", "empty", "failing", "never", "disabled"]


class SourceRun(BaseModel):
    startedAt: datetime
    durationMs: int
    ok: bool
    jobCount: int
    error: Optional[str] = None


class SourceHealth(BaseModel):
    source: JobSource
    name: str
    enabled: bool
    status: HealthStatus
    lastRunAt: Optional[datetime] = None
    lastSuccessAt: Optional[datetime] = None
    lastJobCount: Optional[int] = None
    lastError: Optional[str] = None
    lastErrorAt: Optional[datetime] = None
    consecutiveFailures: int = 0
    runs: int = 0
    successRate: Optional[float] = None
    averageJobs: Optional[float] = None
    averageDurationMs: Optional[int] = None
    recent: list[SourceRun] = []


class ScraperOutcome(BaseModel):
    source: JobSource
    jobs: list[Job] = []
    error: Optional[str] = None


def recordRun(source: JobSource, startedAt: datetime, durationMs: int, jobCount: int, error: Optional[str]) -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO sourceRuns (source, startedAt, durationMs, ok, jobCount, error) VALUES (?, ?, ?, ?, ?, ?)",
            (
                source.value,
                startedAt.astimezone(timezone.utc).isoformat(),
                durationMs,
                int(error is None),
                jobCount,
                error[:MAX_ERROR_CHARS] if error else None,
            ),
        )
        conn.execute(
            "DELETE FROM sourceRuns WHERE source = ? AND id NOT IN "
            "(SELECT id FROM sourceRuns WHERE source = ? ORDER BY startedAt DESC LIMIT ?)",
            (source.value, source.value, KEPT_RUNS_PER_SOURCE),
        )


async def runScraper(scraper: BaseScraper, jobFilter: JobFilter) -> ScraperOutcome:
    startedAt = utcNow()
    clock = time.perf_counter()
    jobs: list[Job] = []
    error: Optional[str] = None
    try:
        jobs = await asyncio.wait_for(scraper.fetch(jobFilter), timeout=SOURCE_TIMEOUT_SECONDS)
    except ScrapeError as failure:
        error = str(failure)
    except asyncio.TimeoutError:
        error = f"[{scraper.sourceId.value}] passou de {SOURCE_TIMEOUT_SECONDS}s sem responder"
    except Exception as failure:  # noqa: BLE001
        error = f"[{scraper.sourceId.value}] erro inesperado: {type(failure).__name__}: {failure}"
    recordRun(scraper.sourceId, startedAt, int((time.perf_counter() - clock) * 1000), len(jobs), error)
    return ScraperOutcome(source=scraper.sourceId, jobs=jobs, error=error)


def loadRuns(source: JobSource, limit: int = HISTORY_WINDOW) -> list[SourceRun]:
    rows = query(
        "SELECT startedAt, durationMs, ok, jobCount, error FROM sourceRuns "
        "WHERE source = ? ORDER BY startedAt DESC LIMIT ?",
        (source.value, limit),
    )
    return [
        SourceRun(
            startedAt=datetime.fromisoformat(row["startedAt"]),
            durationMs=row["durationMs"],
            ok=bool(row["ok"]),
            jobCount=row["jobCount"],
            error=row["error"],
        )
        for row in rows
    ]


def classify(enabled: bool, runs: list[SourceRun]) -> HealthStatus:
    if not enabled:
        return "disabled"
    if not runs:
        return "never"
    if not runs[0].ok:
        return "failing"
    if runs[0].jobCount == 0:
        return "empty"
    return "ok"


def summarize(scraper: BaseScraper, runs: list[SourceRun]) -> SourceHealth:
    successes = [run for run in runs if run.ok]
    failures = [run for run in runs if not run.ok]
    consecutiveFailures = next((index for index, run in enumerate(runs) if run.ok), len(runs))
    return SourceHealth(
        source=scraper.sourceId,
        name=scraper.name,
        enabled=scraper.enabled,
        status=classify(scraper.enabled, runs),
        lastRunAt=runs[0].startedAt if runs else None,
        lastSuccessAt=successes[0].startedAt if successes else None,
        lastJobCount=runs[0].jobCount if runs else None,
        lastError=failures[0].error if failures else None,
        lastErrorAt=failures[0].startedAt if failures else None,
        consecutiveFailures=consecutiveFailures,
        runs=len(runs),
        successRate=round(len(successes) / len(runs), 2) if runs else None,
        averageJobs=round(sum(run.jobCount for run in successes) / len(successes), 1) if successes else None,
        averageDurationMs=int(sum(run.durationMs for run in runs) / len(runs)) if runs else None,
        recent=runs[:10],
    )


def healthReport() -> list[SourceHealth]:
    return [summarize(scraper, loadRuns(scraper.sourceId)) for scraper in registry.all()]


async def checkSource(source: JobSource, keyword: str) -> SourceHealth:
    scraper = registry.scrapers[source]
    await runScraper(scraper, JobFilter(keywords=[keyword], limit=12))
    return summarize(scraper, loadRuns(source))
