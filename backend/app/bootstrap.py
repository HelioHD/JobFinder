from __future__ import annotations

from app.scrapers.arbeitnow import ArbeitnowScraper
from app.scrapers.base import registry
from app.scrapers.course_base import courseRegistry
from app.scrapers.curated_courses import CuratedCourseScraper
from app.scrapers.google_jobs import GoogleJobsScraper
from app.scrapers.gupy import GupyScraper
from app.scrapers.indeed import IndeedScraper
from app.scrapers.infojobs import InfoJobsScraper
from app.scrapers.linkedin import LinkedInScraper
from app.scrapers.remotive import RemotiveScraper
from app.scrapers.trampos import TramposScraper
from app.scrapers.udemy_courses import UdemyCourseScraper
from app.scrapers.vagas_com import VagasComScraper
from app.scrapers.web_search_courses import WebSearchCourseScraper
from app.scrapers.weworkremotely import WeWorkRemotelyScraper
from app.services.course_seed import ensureSeedData
from app.services.db import getConnection

initialized = False


def init() -> None:
    global initialized
    if initialized:
        return
    for scraper in (
        VagasComScraper(),
        GupyScraper(),
        InfoJobsScraper(),
        TramposScraper(),
        IndeedScraper(),
        RemotiveScraper(),
        WeWorkRemotelyScraper(),
        ArbeitnowScraper(),
        LinkedInScraper(),
        GoogleJobsScraper(),
    ):
        registry.register(scraper)
    for courseScraper in (UdemyCourseScraper(), WebSearchCourseScraper(), CuratedCourseScraper()):
        courseRegistry.register(courseScraper)
    getConnection()
    ensureSeedData()
    initialized = True
