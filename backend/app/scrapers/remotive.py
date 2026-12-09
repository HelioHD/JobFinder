from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from app.models.job import Job, JobFilter, JobSource, JobType, LocationMode
from app.scrapers.base import BaseScraper, ScrapeError, httpClient

API_URL = "https://remotive.com/api/remote-jobs"

TYPE_MAP = {
    "full_time": JobType.FULL_TIME,
    "fulltime": JobType.FULL_TIME,
    "part_time": JobType.PART_TIME,
    "parttime": JobType.PART_TIME,
    "freelance": JobType.FREELANCE,
    "contract": JobType.CONTRACT,
    "internship": JobType.INTERNSHIP,
    "intern": JobType.INTERNSHIP,
}

DATE_FORMATS = (
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d",
)


def stripHtml(html: str) -> str:
    if not html:
        return ""
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parseDate(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    for dateFormat in DATE_FORMATS:
        try:
            return datetime.strptime(value, dateFormat).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def acceptsBrazil(requiredLocation: str) -> bool:
    if not requiredLocation:
        return True
    location = requiredLocation.lower()
    if "worldwide" in location or "anywhere" in location:
        return True
    if "brazil" in location or "brasil" in location or "latam" in location or "latin america" in location:
        return True
    if "americas" in location or "global" in location:
        return True
    return False


class RemotiveScraper(BaseScraper):
    sourceId = JobSource.REMOTIVE
    name = "Remotive"
    description = "Vagas 100% remotas (worldwide). API pública JSON."

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        if jobFilter.wantsRegion:
            return []

        params: dict[str, str] = {"limit": str(min(jobFilter.limit * 2, 100))}
        if jobFilter.keywords:
            # The API takes a single search term.
            params["search"] = " ".join(jobFilter.keywords[:3])

        try:
            async with httpClient() as client:
                response = await client.get(API_URL, params=params)
                if response.status_code != 200:
                    raise ScrapeError(self.sourceId, f"HTTP {response.status_code}")
                data = response.json()
        except ScrapeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

        jobs: list[Job] = []
        for raw in data.get("jobs", []):
            job = self.parseJob(raw)
            if not job:
                continue
            if jobFilter.locationMode == LocationMode.REMOTE_BRAZIL:
                if not acceptsBrazil(raw.get("candidate_required_location") or ""):
                    continue
            jobs.append(job)
        return jobs

    def parseJob(self, raw: dict[str, Any]) -> Job | None:
        url = raw.get("url") or ""
        if not url:
            return None
        try:
            jobType = TYPE_MAP.get(str(raw.get("job_type", "")).lower())
            location = raw.get("candidate_required_location") or "Remoto"
            return Job(
                id=Job.makeId(self.sourceId, url),
                source=self.sourceId,
                title=raw.get("title") or "",
                company=raw.get("company_name") or "",
                location=location,
                isRemote=True,
                jobTypes=[jobType] if jobType else [JobType.FULL_TIME],
                descriptionHtml=raw.get("description") or "",
                description=stripHtml(raw.get("description") or "")[:600],
                url=url,
                tags=[tag for tag in (raw.get("tags") or []) if isinstance(tag, str)][:8],
                salaryText=raw.get("salary") or None,
                postedAt=parseDate(raw.get("publication_date")),
            )
        except Exception:  # noqa: BLE001
            return None
