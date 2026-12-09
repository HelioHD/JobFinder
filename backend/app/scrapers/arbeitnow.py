from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from typing import Any

from app.models.job import Job, JobFilter, JobSource, JobType, LocationMode
from app.scrapers.base import BaseScraper, ScrapeError, httpClient

API_URL = "https://www.arbeitnow.com/api/job-board-api"

TYPE_MAP = {
    "full-time": JobType.FULL_TIME,
    "fulltime": JobType.FULL_TIME,
    "part-time": JobType.PART_TIME,
    "parttime": JobType.PART_TIME,
    "freelance": JobType.FREELANCE,
    "freelancer": JobType.FREELANCE,
    "contract": JobType.CONTRACT,
    "contractor": JobType.CONTRACT,
    "internship": JobType.INTERNSHIP,
    "intern": JobType.INTERNSHIP,
    "temporary": JobType.TEMPORARY,
}


def mapTypes(items: list[str] | None) -> list[JobType]:
    if not items:
        return []
    types: list[JobType] = []
    for item in items:
        key = item.lower().replace("_", "-").strip()
        mapped = TYPE_MAP.get(key)
        if mapped and mapped not in types:
            types.append(mapped)
    return types


def parseTimestamp(timestamp: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(timestamp), tz=timezone.utc)
    except (TypeError, ValueError):
        return None


def stripHtml(html: str) -> str:
    if not html:
        return ""
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


class ArbeitnowScraper(BaseScraper):
    sourceId = JobSource.ARBEITNOW
    name = "Arbeitnow"
    description = "API pública gratuita com vagas EU/DACH e remotas worldwide."

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        # The API has no useful filters, so more pages are fetched when the matcher will discard a lot.
        if jobFilter.keywords or jobFilter.locationMode != LocationMode.ANY:
            maxPages = 4
        else:
            maxPages = max(1, min(3, (jobFilter.limit // 30) + 1))
        results: list[Job] = []

        # Extra headers keep Arbeitnow's WAF / rate limiter from blocking us.
        headers = {
            "Accept": "application/json",
            "Referer": "https://www.arbeitnow.com/",
        }

        try:
            async with httpClient(headers=headers) as client:
                for page in range(1, maxPages + 1):
                    if page > 1:
                        # The server is sensitive to bursts.
                        await asyncio.sleep(0.5)
                    response = await client.get(API_URL, params={"page": page})
                    # Deep pages sometimes return 403; earlier pages are kept.
                    if response.status_code == 403 and page > 1:
                        break
                    if response.status_code != 200:
                        raise ScrapeError(
                            self.sourceId,
                            f"HTTP {response.status_code} na página {page}",
                        )
                    payload = response.json()
                    data = payload.get("data") or []
                    if not data:
                        break
                    for raw in data:
                        job = self.parseJob(raw)
                        if job:
                            results.append(job)
        except ScrapeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

        if jobFilter.locationMode == LocationMode.REMOTE_WORLDWIDE:
            results = [job for job in results if job.isRemote]

        return results

    def parseJob(self, raw: dict[str, Any]) -> Job | None:
        url = raw.get("url") or ""
        if not url:
            return None
        try:
            return Job(
                id=Job.makeId(self.sourceId, url),
                source=self.sourceId,
                title=raw.get("title") or "",
                company=raw.get("company_name") or "",
                location=raw.get("location") or "",
                isRemote=bool(raw.get("remote")),
                jobTypes=mapTypes(raw.get("job_types")),
                descriptionHtml=raw.get("description") or "",
                description=stripHtml(raw.get("description") or ""),
                url=url,
                tags=[tag for tag in (raw.get("tags") or []) if isinstance(tag, str)],
                postedAt=parseTimestamp(raw.get("created_at")),
            )
        except Exception:  # noqa: BLE001
            return None
