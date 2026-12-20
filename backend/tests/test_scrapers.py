from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

import pytest
from scrapling.parser import Selector

from app.models.job import Job, JobFilter, JobSource
from app.scrapers import gupy
from app.scrapers.arbeitnow import ArbeitnowScraper
from app.scrapers.indeed import IndeedScraper
from app.scrapers.infojobs import InfoJobsScraper
from app.scrapers.linkedin import LinkedInScraper
from app.scrapers.remotive import RemotiveScraper
from app.scrapers.trampos import TramposScraper
from app.scrapers.vagas_com import VagasComScraper
from app.scrapers.weworkremotely import ITEM_RE, WeWorkRemotelyScraper

FIXTURES = Path(__file__).parent / "fixtures"
MIN_JOBS = 5


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def compact(jobs: list[Job | None]) -> list[Job]:
    return list({job.id: job for job in jobs if job}.values())


def parseGupy() -> list[Job]:
    items, _ = gupy.extractJobList(read("gupy.html"))
    return compact([gupy.parseJob(raw) for raw in items])


def parseTrampos() -> list[Job]:
    scraper = TramposScraper()
    return compact([scraper.parseOpportunity(raw, JobFilter()) for raw in json.loads(read("trampos.json"))["opportunities"]])


def parseRemotive() -> list[Job]:
    scraper = RemotiveScraper()
    return compact([scraper.parseJob(raw) for raw in json.loads(read("remotive.json"))["jobs"]])


def parseArbeitnow() -> list[Job]:
    scraper = ArbeitnowScraper()
    return compact([scraper.parseJob(raw) for raw in json.loads(read("arbeitnow.json"))["data"]])


def parseWeWorkRemotely() -> list[Job]:
    scraper = WeWorkRemotelyScraper()
    return compact([scraper.parseItem(item) for item in ITEM_RE.findall(read("weworkremotely.xml"))])


def parseIndeed() -> list[Job]:
    scraper = IndeedScraper()
    page = Selector(read("indeed.html"))
    return compact([scraper.parseCard(card, JobFilter()) for card in page.css("div.job_seen_beacon")])


PARSERS: dict[JobSource, Callable[[], list[Job]]] = {
    JobSource.GUPY: parseGupy,
    JobSource.VAGAS_COM: lambda: VagasComScraper().parseListing(read("vagas_com.html")),
    JobSource.INFOJOBS: lambda: InfoJobsScraper().parseListing(read("infojobs.html")),
    JobSource.LINKEDIN: lambda: LinkedInScraper().parseListing(read("linkedin.html")),
    JobSource.TRAMPOS: parseTrampos,
    JobSource.REMOTIVE: parseRemotive,
    JobSource.ARBEITNOW: parseArbeitnow,
    JobSource.WWR: parseWeWorkRemotely,
    JobSource.INDEED: parseIndeed,
}


@pytest.mark.parametrize("source", list(PARSERS), ids=lambda source: source.value)
def testParserReadsSavedPage(source: JobSource) -> None:
    jobs = PARSERS[source]()

    assert len(jobs) >= MIN_JOBS, f"{source.value}: only {len(jobs)} jobs parsed — the page layout probably changed"
    assert len({job.id for job in jobs}) == len(jobs)
    for job in jobs:
        assert job.source == source
        assert job.title and job.company
        assert str(job.url).startswith("https://") or str(job.url).startswith("http://")


@pytest.mark.parametrize(
    "source",
    [JobSource.GUPY, JobSource.TRAMPOS, JobSource.REMOTIVE, JobSource.ARBEITNOW, JobSource.WWR, JobSource.LINKEDIN],
    ids=lambda source: source.value,
)
def testParserKeepsPostingDate(source: JobSource) -> None:
    jobs = PARSERS[source]()
    dated = [job for job in jobs if job.postedAt]
    assert len(dated) >= len(jobs) * 0.8


@pytest.mark.parametrize("source", [JobSource.GUPY, JobSource.REMOTIVE, JobSource.ARBEITNOW], ids=lambda s: s.value)
def testParserKeepsFullDescription(source: JobSource) -> None:
    jobs = PARSERS[source]()
    assert sum(len(job.description) >= 300 for job in jobs) >= len(jobs) * 0.8


def testGupyMapsContractTypesAndWorkplace() -> None:
    items, total = gupy.extractJobList(read("gupy.html"))
    jobs = {job.id: job for job in parseGupy()}
    assert total >= len(items)
    for raw in items:
        job = jobs[gupy.parseJob(raw).id]
        assert job.isRemote == (raw["workplaceType"] == "remote")
        assert "?" not in str(job.url)
        assert "&nbsp;" not in job.description


def testGupyLayoutChangeIsLoud() -> None:
    with pytest.raises(gupy.GupyLayoutChanged):
        gupy.extractJobList("<html><body>nova página</body></html>")


def testGupySearchUrlFollowsFilter() -> None:
    remote = gupy.buildSearchUrl("dev", JobFilter(locationMode="remote_brazil"), 2)
    regional = gupy.buildSearchUrl("dev", JobFilter(locationMode="on_site_region", region="Brasília, DF"), 1)
    assert remote.endswith("term=dev&workplaceTypes[]=remote&page=2")
    assert "state=Distrito%20Federal" in regional
