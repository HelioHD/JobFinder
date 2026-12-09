from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import ClassVar

from app.models.course import Course, CourseFilter, CourseSource, CourseSourceInfo


@dataclass
class CourseScrapeError(Exception):
    source: CourseSource
    message: str

    def __str__(self) -> str:
        return f"[{self.source.value}] {self.message}"


class BaseCourseScraper(abc.ABC):
    sourceId: ClassVar[CourseSource]
    name: ClassVar[str]
    description: ClassVar[str]
    enabled: ClassVar[bool] = True

    def info(self) -> CourseSourceInfo:
        return CourseSourceInfo(id=self.sourceId, name=self.name, description=self.description, enabled=self.enabled)

    @abc.abstractmethod
    async def fetch(self, courseFilter: CourseFilter) -> list[Course]:
        """Best-effort source-side filtering; the course matcher re-applies the full filter afterwards."""


class CourseScraperRegistry:
    def __init__(self) -> None:
        self.scrapers: dict[CourseSource, BaseCourseScraper] = {}

    def register(self, scraper: BaseCourseScraper) -> None:
        self.scrapers[scraper.sourceId] = scraper

    def all(self) -> list[BaseCourseScraper]:
        return list(self.scrapers.values())

    def selected(self, sources: list[CourseSource]) -> list[BaseCourseScraper]:
        candidates = [self.scrapers[source] for source in sources if source in self.scrapers] if sources else self.all()
        return [scraper for scraper in candidates if scraper.enabled]

    def infoList(self) -> list[CourseSourceInfo]:
        return [scraper.info() for scraper in self.scrapers.values()]


courseRegistry = CourseScraperRegistry()
