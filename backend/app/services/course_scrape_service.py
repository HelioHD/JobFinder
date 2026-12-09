from __future__ import annotations

import asyncio

from app.models.course import Course, CourseFilter, CourseScrapeResult, CourseSource
from app.scrapers.course_base import CourseScrapeError, courseRegistry
from app.services import storage
from app.services.course_matcher import applyFilter


async def runCourseScrape(courseFilter: CourseFilter) -> CourseScrapeResult:
    scrapers = courseRegistry.selected(courseFilter.sources)
    if not scrapers:
        return CourseScrapeResult(totalFound=0, newCourses=0, sourcesUsed=[], courses=[])

    results = await asyncio.gather(*(scraper.fetch(courseFilter) for scraper in scrapers), return_exceptions=True)

    scraped: list[Course] = []
    errors: list[str] = []
    sourcesUsed: list[CourseSource] = []
    for scraper, result in zip(scrapers, results):
        if isinstance(result, CourseScrapeError):
            errors.append(str(result))
        elif isinstance(result, Exception):
            errors.append(f"[{scraper.sourceId.value}] erro inesperado: {result}")
        else:
            sourcesUsed.append(scraper.sourceId)
            scraped.extend(result)

    filtered = applyFilter(scraped, courseFilter)
    newCourses = storage.upsertCourses(filtered)
    return CourseScrapeResult(
        totalFound=len(filtered), newCourses=newCourses, sourcesUsed=sourcesUsed, courses=filtered, errors=errors
    )
