from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from app.models.job import Job, JobFilter, JobSource, JobType, LocationMode
from app.scrapers.base import BaseScraper, ScrapeError, httpClient

BASE_FEED = "https://weworkremotely.com/categories"

DEFAULT_CATEGORIES: list[str] = [
    "remote-programming-jobs",
    "remote-design-jobs",
    "remote-devops-sysadmin-jobs",
    "remote-customer-support-jobs",
    "remote-product-jobs",
    "remote-management-and-finance-jobs",
    "remote-marketing-programming-jobs",
]

ITEM_RE = re.compile(r"<item>(.*?)</item>", re.DOTALL | re.IGNORECASE)


def xmlField(item: str, tag: str) -> str:
    match = re.search(rf"<{tag}>(.*?)</{tag}>", item, re.DOTALL | re.IGNORECASE)
    if not match:
        return ""
    raw = match.group(1).strip()
    if raw.startswith("<![CDATA[") and raw.endswith("]]>"):
        raw = raw[9:-3]
    return raw.strip()


def stripHtml(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parsePubDate(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        parsed = parsedate_to_datetime(raw)
        if parsed and parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (TypeError, ValueError):
        return None


def splitCompanyTitle(rssTitle: str) -> tuple[str, str]:
    if not rssTitle:
        return "Empresa", "Vaga"
    if ":" in rssTitle:
        company, _, role = rssTitle.partition(":")
        return company.strip() or "Empresa", role.strip() or "Vaga"
    return "Empresa", rssTitle.strip()


def acceptsBrazil(region: str) -> bool:
    if not region:
        return True
    lowered = region.lower()
    if "anywhere" in lowered or "worldwide" in lowered:
        return True
    if "americas" in lowered or "latam" in lowered or "latin america" in lowered:
        return True
    if "global" in lowered:
        return True
    if "brazil" in lowered or "brasil" in lowered:
        return True
    return False


def jobTypesFromText(text: str) -> list[JobType]:
    lowered = text.lower()
    types: list[JobType] = []
    if "part-time" in lowered or "part time" in lowered:
        types.append(JobType.PART_TIME)
    if "internship" in lowered or "intern " in lowered:
        types.append(JobType.INTERNSHIP)
    if "freelanc" in lowered:
        types.append(JobType.FREELANCE)
    if "contract" in lowered and "contractor" in lowered:
        types.append(JobType.CONTRACT)
    if not types:
        types.append(JobType.FULL_TIME)
    return types


class WeWorkRemotelyScraper(BaseScraper):
    sourceId = JobSource.WWR
    name = "We Work Remotely"
    description = "Vagas 100% remotas worldwide via RSS oficial. Foco em tech."

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        if jobFilter.wantsRegion:
            return []

        results: list[Job] = []
        seen: set[str] = set()

        try:
            async with httpClient(headers={"Accept": "application/rss+xml,application/xml"}) as client:
                for category in DEFAULT_CATEGORIES:
                    url = f"{BASE_FEED}/{category}.rss"
                    # A failing category feed must not drop the others.
                    try:
                        response = await client.get(url)
                    except Exception:  # noqa: BLE001
                        continue
                    if response.status_code != 200:
                        continue
                    for itemXml in ITEM_RE.findall(response.text):
                        job = self.parseItem(itemXml)
                        if not job:
                            continue
                        if job.id in seen:
                            continue
                        seen.add(job.id)
                        if jobFilter.locationMode == LocationMode.REMOTE_BRAZIL:
                            if not acceptsBrazil(job.location):
                                continue
                        results.append(job)
        except Exception as exc:  # noqa: BLE001
            raise ScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

        return results

    def parseItem(self, itemXml: str) -> Job | None:
        link = xmlField(itemXml, "link") or xmlField(itemXml, "guid")
        if not link or not link.startswith("http"):
            return None

        company, title = splitCompanyTitle(xmlField(itemXml, "title"))
        region = xmlField(itemXml, "region") or "Anywhere"
        category = xmlField(itemXml, "category")

        descriptionHtml = xmlField(itemXml, "description")
        descriptionText = stripHtml(descriptionHtml)

        tags: list[str] = []
        if category:
            tags.append(category)
        if region:
            tags.append(region)

        return Job(
            id=Job.makeId(self.sourceId, link),
            source=self.sourceId,
            title=title,
            company=company,
            location=region,
            isRemote=True,
            jobTypes=jobTypesFromText(descriptionText),
            description=descriptionText[:600],
            descriptionHtml=descriptionHtml,
            url=link,
            tags=tags,
            postedAt=parsePubDate(xmlField(itemXml, "pubDate")),
        )
