from __future__ import annotations

from fastapi import APIRouter

from app.models.course import CourseFilter, CourseScrapeResult, CourseSourceInfo
from app.scrapers.course_base import courseRegistry
from app.services import storage
from app.services.course_matcher import applyFilter
from app.services.course_scrape_service import runCourseScrape

router = APIRouter(tags=["courses"])


@router.get("/course-sources", response_model=list[CourseSourceInfo])
async def listCourseSources() -> list[CourseSourceInfo]:
    return courseRegistry.infoList()


@router.post("/courses/scrape", response_model=CourseScrapeResult)
async def scrapeCourses(courseFilter: CourseFilter) -> CourseScrapeResult:
    return await runCourseScrape(courseFilter)


@router.post("/courses/search", response_model=CourseScrapeResult)
async def searchStoredCourses(courseFilter: CourseFilter) -> CourseScrapeResult:
    filtered = applyFilter(storage.loadCourses(), courseFilter)
    return CourseScrapeResult(totalFound=len(filtered), newCourses=0, sourcesUsed=[], courses=filtered)


@router.get("/courses")
async def listCourses(limit: int = 50, offset: int = 0) -> dict:
    courses = storage.loadCourses()
    return {
        "total": len(courses),
        "limit": limit,
        "offset": offset,
        "items": [course.model_dump(mode="json") for course in courses[offset : offset + limit]],
    }
