from __future__ import annotations

import asyncio

from app.models.job import Job, JobFilter, JobSource, ScrapeResult
from app.scrapers.base import registry
from app.services import storage
from app.services.matcher import applyFilter
from app.services.source_health import runScraper


async def runScrape(jobFilter: JobFilter) -> ScrapeResult:
    scrapers = registry.selected(jobFilter.sources)
    if not scrapers:
        return ScrapeResult(totalFound=0, newJobs=0, sourcesUsed=[], jobs=[])

    outcomes = await asyncio.gather(*(runScraper(scraper, jobFilter) for scraper in scrapers))

    scraped: list[Job] = []
    errors: list[str] = []
    sourcesUsed: list[JobSource] = []
    for outcome in outcomes:
        if outcome.error:
            errors.append(outcome.error)
        else:
            sourcesUsed.append(outcome.source)
            scraped.extend(outcome.jobs)

    jobs, newJobs = storage.upsertJobs(applyFilter(scraped, jobFilter))
    return ScrapeResult(totalFound=len(jobs), newJobs=newJobs, sourcesUsed=sourcesUsed, jobs=jobs, errors=errors)
