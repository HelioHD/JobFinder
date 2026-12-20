from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.models.job import JobFilter, JobSource, ScrapeResult, SourceInfo
from app.scrapers.base import registry
from app.services import storage
from app.services.matcher import applyFilter
from app.services.scrape_service import runScrape
from app.services.source_health import SourceHealth, checkSource, healthReport

router = APIRouter(tags=["jobs"])


@router.get("/sources", response_model=list[SourceInfo])
async def listSources() -> list[SourceInfo]:
    return registry.infoList()


class SourceCheckRequest(BaseModel):
    keyword: str = Field(default="desenvolvedor", min_length=1, max_length=60)


@router.get("/sources/health", response_model=list[SourceHealth])
async def sourcesHealth() -> list[SourceHealth]:
    return healthReport()


@router.post("/sources/{source}/check", response_model=SourceHealth)
async def checkSourceNow(source: JobSource, request: SourceCheckRequest | None = None) -> SourceHealth:
    if source not in registry.scrapers:
        raise HTTPException(status_code=404, detail="Fonte não registrada")
    return await checkSource(source, (request or SourceCheckRequest()).keyword)


@router.post("/scrape", response_model=ScrapeResult)
async def scrape(jobFilter: JobFilter) -> ScrapeResult:
    return await runScrape(jobFilter)


@router.post("/jobs/search", response_model=ScrapeResult)
async def searchStoredJobs(jobFilter: JobFilter) -> ScrapeResult:
    filtered = applyFilter(storage.loadJobs(), jobFilter)
    return ScrapeResult(totalFound=len(filtered), newJobs=0, sourcesUsed=[], jobs=filtered)


@router.get("/jobs")
async def listJobs(limit: int = 50, offset: int = 0) -> dict:
    return {
        "total": storage.countJobs(),
        "limit": limit,
        "offset": offset,
        "items": [job.model_dump(mode="json") for job in storage.loadJobs(limit, offset)],
    }
