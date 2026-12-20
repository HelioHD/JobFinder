from __future__ import annotations

import asyncio
from datetime import timedelta

from app.models.job import Job, JobFilter, JobSource, utcNow
from app.scrapers.base import BaseScraper, ScrapeError
from app.services import source_health
from app.services.db import query
from app.services.source_health import SourceRun, classify, runScraper, summarize


class FakeScraper(BaseScraper):
    sourceId = JobSource.ARBEITNOW
    name = "Fake"
    description = "fake"

    def __init__(self, behaviour) -> None:  # noqa: ANN001
        self.behaviour = behaviour

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        return await self.behaviour()


def sampleJob() -> Job:
    return Job(id="x", source=JobSource.ARBEITNOW, title="Dev", company="Acme", url="https://example.com/1")


def clearRuns() -> None:
    query("DELETE FROM sourceRuns")


def testRunScraperRecordsSuccessFailureAndTimeout(monkeypatch) -> None:  # noqa: ANN001
    clearRuns()

    async def works() -> list[Job]:
        return [sampleJob()]

    async def breaks() -> list[Job]:
        raise ScrapeError(JobSource.ARBEITNOW, "HTTP 403")

    async def crashes() -> list[Job]:
        raise KeyError("data")

    async def hangs() -> list[Job]:
        await asyncio.sleep(5)
        return []

    monkeypatch.setattr(source_health, "SOURCE_TIMEOUT_SECONDS", 0.05)
    outcomes = [asyncio.run(runScraper(FakeScraper(behaviour), JobFilter())) for behaviour in (works, breaks, crashes, hangs)]

    assert [len(outcome.jobs) for outcome in outcomes] == [1, 0, 0, 0]
    assert outcomes[0].error is None
    assert "HTTP 403" in outcomes[1].error
    assert "KeyError" in outcomes[2].error
    assert "sem responder" in outcomes[3].error
    rows = query("SELECT ok, jobCount FROM sourceRuns WHERE source = 'arbeitnow' ORDER BY id")
    assert [(row["ok"], row["jobCount"]) for row in rows] == [(1, 1), (0, 0), (0, 0), (0, 0)]


def testSummaryCountsConsecutiveFailures() -> None:
    now = utcNow()
    runs = [
        SourceRun(startedAt=now, durationMs=900, ok=False, jobCount=0, error="[x] HTTP 500"),
        SourceRun(startedAt=now - timedelta(hours=1), durationMs=1100, ok=False, jobCount=0, error="[x] HTTP 429"),
        SourceRun(startedAt=now - timedelta(hours=2), durationMs=1000, ok=True, jobCount=30),
        SourceRun(startedAt=now - timedelta(hours=3), durationMs=1000, ok=True, jobCount=10),
    ]
    health = summarize(FakeScraper(None), runs)

    assert health.status == "failing"
    assert health.consecutiveFailures == 2
    assert health.lastSuccessAt == runs[2].startedAt
    assert health.lastError == "[x] HTTP 500"
    assert health.successRate == 0.5
    assert health.averageJobs == 20.0


def testClassify() -> None:
    now = utcNow()
    assert classify(True, []) == "never"
    assert classify(False, []) == "disabled"
    assert classify(True, [SourceRun(startedAt=now, durationMs=1, ok=True, jobCount=0)]) == "empty"
    assert classify(True, [SourceRun(startedAt=now, durationMs=1, ok=True, jobCount=3)]) == "ok"


def testOldRunsArePruned(monkeypatch) -> None:  # noqa: ANN001
    clearRuns()
    monkeypatch.setattr(source_health, "KEPT_RUNS_PER_SOURCE", 3)
    start = utcNow()
    for index in range(6):
        source_health.recordRun(JobSource.GUPY, start + timedelta(minutes=index), 10, index, None)
    rows = query("SELECT jobCount FROM sourceRuns WHERE source = 'gupy' ORDER BY startedAt")
    assert [row["jobCount"] for row in rows] == [3, 4, 5]
