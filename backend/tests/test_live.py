"""Hits the real sites: this is what tells a source changed. Run with `pytest --live`."""
from __future__ import annotations

import asyncio

import pytest

from app.bootstrap import init
from app.models.job import JobFilter, JobSource
from app.scrapers.base import registry

init()

KEYWORDS = {JobSource.REMOTIVE: "developer", JobSource.WWR: "developer", JobSource.ARBEITNOW: "developer"}


@pytest.mark.live
@pytest.mark.parametrize("source", [scraper.sourceId for scraper in registry.all() if scraper.enabled], ids=lambda source: source.value)
def testSourceReturnsJobs(source: JobSource) -> None:
    scraper = registry.scrapers[source]
    jobs = asyncio.run(scraper.fetch(JobFilter(keywords=[KEYWORDS.get(source, "analista")], limit=12)))
    assert jobs, f"{source.value} returned no jobs"
