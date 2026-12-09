from __future__ import annotations

from app.models.course import Course, CourseFilter, CourseSource
from app.scrapers.course_base import BaseCourseScraper


# Not a real scraper: the curated data is seeded into storage at boot. This class only makes
# "curated" show up in GET /course-sources; enabled=False keeps it out of live scrapes.
class CuratedCourseScraper(BaseCourseScraper):
    sourceId = CourseSource.CURATED
    name = "Dataset curado (certificações, pós, faculdade)"
    description = (
        "Mantido à mão no repositório — certificações e pós/faculdade BR não "
        "têm catálogo raspável. Já carregado no storage, não é 'raspado' ao vivo."
    )
    enabled = False

    async def fetch(self, courseFilter: CourseFilter) -> list[Course]:
        return []
