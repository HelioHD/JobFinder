from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode, urlparse

from selectolax.parser import HTMLParser

from app.models.job import Job, JobFilter, JobSource, JobType, LocationMode, Seniority
from app.scrapers.base import BaseScraper, ScrapeError, httpClient
from app.services.dedup import stripAccents

logger = logging.getLogger(__name__)

GUEST_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
SEARCH_URL = "https://www.linkedin.com/jobs/search/"
GUEST_PAGE_SIZE = 25

# State/city geoIds proved wrong (the "DF" one resolved to Manchester); free-text location works, so only the country id is kept.
COUNTRY_GEO_IDS: dict[str, str] = {
    "brazil": "106057199",
    "brasil": "106057199",
}

LAST_24H = "r86400"
LAST_WEEK = "r604800"
LAST_MONTH = "r2592000"

REMOTE_WORK_TYPE = "2"


def resolveGeoId(region: Optional[str]) -> Optional[str]:
    if not region:
        return None
    return COUNTRY_GEO_IDS.get(stripAccents(region.lower()).strip())


def timePostedRange(postedWithinDays: Optional[int]) -> Optional[str]:
    if not postedWithinDays:
        return LAST_WEEK
    if postedWithinDays <= 1:
        return LAST_24H
    if postedWithinDays <= 7:
        return LAST_WEEK
    if postedWithinDays <= 30:
        return LAST_MONTH
    return None


def locationText(jobFilter: JobFilter) -> str:
    if jobFilter.locationMode == LocationMode.REMOTE_WORLDWIDE:
        return "Worldwide"
    if jobFilter.region:
        return jobFilter.region
    return "Brazil"


def cleanUrl(url: str) -> str:
    if not url:
        return url
    try:
        parsed = urlparse(url)
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    except Exception:  # noqa: BLE001
        return url


def parseIso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def seniorityFromTitle(title: str) -> Seniority:
    normalized = stripAccents(title.lower())
    if any(marker in normalized for marker in (" estagio", "intern", "estagiari")):
        return Seniority.INTERN
    if " junior" in normalized or "jr" in normalized.split():
        return Seniority.JUNIOR
    if " pleno" in normalized:
        return Seniority.MID
    if any(marker in normalized for marker in ("senior", "sr ", " sr.")):
        return Seniority.SENIOR
    if any(marker in normalized for marker in ("lead", "principal", "staff")):
        return Seniority.LEAD
    return Seniority.UNKNOWN


def isRemoteJob(location: str, title: str = "") -> bool:
    normalizedLocation = stripAccents(location.lower()).strip()
    normalizedTitle = stripAccents(title.lower())
    explicit = (
        "remoto" in normalizedLocation
        or "remote" in normalizedLocation
        or "home office" in normalizedLocation
        or "home-office" in normalizedLocation
        or "anywhere" in normalizedLocation
        or "worldwide" in normalizedLocation
        or "trabalho remoto" in normalizedTitle
        or "home office" in normalizedTitle
        or "remote" in normalizedTitle
    )
    if explicit:
        return True
    # LinkedIn cards rarely say "Remote"; a bare country with no city means open to all of Brazil.
    return normalizedLocation in ("brasil", "brazil", "br")


class LinkedInScraper(BaseScraper):
    sourceId = JobSource.LINKEDIN
    name = "LinkedIn"
    description = "Vagas públicas (sem login). Sujeito a rate-limit do LinkedIn."

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        keywords = jobFilter.keywords or [""]
        results: list[Job] = []
        seenIds: set[str] = set()
        location = locationText(jobFilter)
        geoId = resolveGeoId(jobFilter.region) if jobFilter.region else None
        timeRange = timePostedRange(jobFilter.postedWithinDays)

        # Few pages per keyword: the guest endpoint rate-limits (429) by IP.
        pageCount = max(1, min(2, (jobFilter.limit // GUEST_PAGE_SIZE) + 1))
        blocked = False

        try:
            headers = {
                "Accept": "text/html,application/xhtml+xml",
                "Referer": "https://www.linkedin.com/jobs/search/",
            }
            async with httpClient(headers=headers) as client:
                for keyword in keywords[:3]:
                    for page in range(pageCount):
                        params: dict[str, str] = {
                            "keywords": keyword,
                            "location": location,
                            "start": str(page * GUEST_PAGE_SIZE),
                        }
                        if geoId:
                            params["geoId"] = geoId
                        if timeRange:
                            params["f_TPR"] = timeRange
                        if jobFilter.locationMode in (LocationMode.REMOTE_WORLDWIDE, LocationMode.REMOTE_BRAZIL):
                            params["f_WT"] = REMOTE_WORK_TYPE

                        try:
                            response = await client.get(GUEST_URL, params=params)
                        except Exception as exc:  # noqa: BLE001
                            raise ScrapeError(self.sourceId, f"Falha de rede em página {page}: {exc}") from exc

                        if response.status_code == 429:
                            blocked = True
                            break
                        if response.status_code != 200:
                            break
                        cards = self.parseListing(response.text)
                        if not cards:
                            break
                        for job in cards:
                            if job.id in seenIds:
                                continue
                            seenIds.add(job.id)
                            results.append(job)
                        await asyncio.sleep(0.6)
        except ScrapeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

        # The guest endpoint often returns 429 or nothing; the real search page, rendered in an
        # undetected browser, still works and yields ~100 cards at once.
        if blocked or not results:
            try:
                browserJobs = await self.fetchWithBrowser(
                    keywords[0] if keywords else "", location, geoId, timeRange, jobFilter
                )
                for job in browserJobs:
                    if job.id in seenIds:
                        continue
                    seenIds.add(job.id)
                    results.append(job)
            except Exception as exc:  # noqa: BLE001
                logger.warning("LinkedIn browser fallback failed: %s", exc)

        return results

    async def fetchWithBrowser(
        self,
        keyword: str,
        location: str,
        geoId: Optional[str],
        timeRange: Optional[str],
        jobFilter: JobFilter,
    ) -> list[Job]:
        from scrapling.fetchers import StealthyFetcher

        params: dict[str, str] = {"keywords": keyword, "location": location}
        if geoId:
            params["geoId"] = geoId
        if timeRange:
            params["f_TPR"] = timeRange
        if jobFilter.locationMode in (LocationMode.REMOTE_WORLDWIDE, LocationMode.REMOTE_BRAZIL):
            params["f_WT"] = REMOTE_WORK_TYPE
        url = f"{SEARCH_URL}?{urlencode(params)}"

        response = await StealthyFetcher.async_fetch(
            url,
            headless=True,
            network_idle=True,
            timeout=25000,
            block_ads=True,
            disable_resources=True,
        )
        if response.status != 200:
            return []
        return self.parseListing(response.body)

    def parseListing(self, html: str) -> list[Job]:
        tree = HTMLParser(html)
        jobs: list[Job] = []
        for card in tree.css("div.base-card, li.jobs-search__results-list"):
            job = self.parseCard(card)
            if job:
                jobs.append(job)
        return jobs

    def parseCard(self, card) -> Optional[Job]:  # noqa: ANN001
        link = card.css_first("a.base-card__full-link") or card.css_first("a")
        if not link:
            return None
        rawHref = (link.attributes.get("href") or "").strip()
        if not rawHref or "linkedin.com/jobs/view" not in rawHref:
            return None
        url = cleanUrl(rawHref)

        titleNode = card.css_first("h3.base-search-card__title")
        title = titleNode.text(strip=True) if titleNode else ""
        if not title:
            return None

        companyNode = card.css_first("h4.base-search-card__subtitle a") or card.css_first(
            "h4.base-search-card__subtitle"
        )
        company = companyNode.text(strip=True) if companyNode else "Empresa não informada"

        locationNode = card.css_first("span.job-search-card__location")
        jobLocation = locationNode.text(strip=True) if locationNode else ""
        jobLocation = " ".join(jobLocation.split())

        timeNode = card.css_first("time")
        postedAt = parseIso(timeNode.attributes.get("datetime")) if timeNode else None

        tags: list[str] = []
        if jobLocation:
            tags.append(jobLocation)

        return Job(
            id=Job.makeId(self.sourceId, url),
            source=self.sourceId,
            title=title,
            company=company,
            location=jobLocation,
            isRemote=isRemoteJob(jobLocation, title),
            # LinkedIn cards do not expose the contract type.
            jobTypes=[JobType.FULL_TIME],
            seniority=seniorityFromTitle(title),
            description=f"{title} — {company}{(' · ' + jobLocation) if jobLocation else ''}",
            url=url,
            tags=tags,
            postedAt=postedAt,
        )
