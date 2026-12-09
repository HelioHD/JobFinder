from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import ClassVar

import httpx

from app.models.job import Job, JobFilter, JobSource, SourceInfo

BROWSER_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}


def httpClient(**options) -> httpx.AsyncClient:  # noqa: ANN003
    headers = {**BROWSER_HEADERS, **options.pop("headers", {})}
    return httpx.AsyncClient(headers=headers, timeout=20.0, follow_redirects=True, **options)


@dataclass
class ScrapeError(Exception):
    source: JobSource
    message: str

    def __str__(self) -> str:
        return f"[{self.source.value}] {self.message}"


class BaseScraper(abc.ABC):
    sourceId: ClassVar[JobSource]
    name: ClassVar[str]
    description: ClassVar[str]
    enabled: ClassVar[bool] = True

    def info(self) -> SourceInfo:
        return SourceInfo(id=self.sourceId, name=self.name, description=self.description, enabled=self.enabled)

    @abc.abstractmethod
    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        """Best-effort source-side filtering; the matcher re-applies the full filter afterwards."""


class ScraperRegistry:
    def __init__(self) -> None:
        self.scrapers: dict[JobSource, BaseScraper] = {}

    def register(self, scraper: BaseScraper) -> None:
        self.scrapers[scraper.sourceId] = scraper

    def all(self) -> list[BaseScraper]:
        return list(self.scrapers.values())

    def selected(self, sources: list[JobSource]) -> list[BaseScraper]:
        candidates = [self.scrapers[source] for source in sources if source in self.scrapers] if sources else self.all()
        return [scraper for scraper in candidates if scraper.enabled]

    def infoList(self) -> list[SourceInfo]:
        return [scraper.info() for scraper in self.scrapers.values()]


registry = ScraperRegistry()
