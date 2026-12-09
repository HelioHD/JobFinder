from __future__ import annotations

import asyncio

from app.models.job import Job, JobFilter, JobSource, ScrapeResult
from app.scrapers.base import ScrapeError, registry
from app.services import storage
from app.services.matcher import applyFilter


async def runScrape(jobFilter: JobFilter) -> ScrapeResult:
    scrapers = registry.selected(jobFilter.sources)
    if not scrapers:
        return ScrapeResult(totalFound=0, newJobs=0, sourcesUsed=[], jobs=[])

    results = await asyncio.gather(*(scraper.fetch(jobFilter) for scraper in scrapers), return_exceptions=True)

    scraped: list[Job] = []
    errors: list[str] = []
    sourcesUsed: list[JobSource] = []
    for scraper, result in zip(scrapers, results):
        if isinstance(result, ScrapeError):
            errors.append(str(result))
        elif isinstance(result, Exception):
            errors.append(f"[{scraper.sourceId.value}] erro inesperado: {result}")
        else:
            sourcesUsed.append(scraper.sourceId)
            scraped.extend(result)

    jobs, newJobs = storage.upsertJobs(applyFilter(scraped, jobFilter))
    return ScrapeResult(totalFound=len(jobs), newJobs=newJobs, sourcesUsed=sourcesUsed, jobs=jobs, errors=errors)
