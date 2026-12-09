from __future__ import annotations

from fastapi import APIRouter

from app.models.job import JobFilter, ScrapeResult, SourceInfo
from app.scrapers.base import registry
from app.services import storage
from app.services.matcher import applyFilter
from app.services.scrape_service import runScrape

router = APIRouter(tags=["jobs"])


@router.get("/sources", response_model=list[SourceInfo])
async def listSources() -> list[SourceInfo]:
    return registry.infoList()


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
