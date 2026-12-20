from __future__ import annotations

import asyncio
import html as htmlLib
import json
import re
from datetime import datetime
from typing import Any, Optional
from urllib.parse import quote, urlencode

from app.models.job import Job, JobFilter, JobSource, JobType, LocationMode
from app.scrapers.base import BaseScraper, ScrapeError, httpClient
from app.scrapers.indeed import seniorityFromTitle
from app.scrapers.trampos import resolveUf

BASE_URL = "https://portal.gupy.io/job-search/"
PAGE_SIZE = 12
MAX_PAGES = 3
MAX_KEYWORDS = 3
NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)

UF_STATES: dict[str, str] = {
    "AC": "Acre", "AL": "Alagoas", "AM": "Amazonas", "AP": "Amapá", "BA": "Bahia",
    "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás",
    "MA": "Maranhão", "MG": "Minas Gerais", "MS": "Mato Grosso do Sul", "MT": "Mato Grosso",
    "PA": "Pará", "PB": "Paraíba", "PE": "Pernambuco", "PI": "Piauí", "PR": "Paraná",
    "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RO": "Rondônia", "RR": "Roraima",
    "RS": "Rio Grande do Sul", "SC": "Santa Catarina", "SE": "Sergipe", "SP": "São Paulo",
    "TO": "Tocantins",
}
STATE_UFS = {name: uf for uf, name in UF_STATES.items()}

TYPE_MAP: dict[str, JobType] = {
    "vacancy_type_effective": JobType.FULL_TIME,
    "vacancy_legal_entity": JobType.CONTRACT,
    "vacancy_type_internship": JobType.INTERNSHIP,
    "vacancy_type_trainee": JobType.INTERNSHIP,
    "vacancy_type_apprentice": JobType.INTERNSHIP,
    "vacancy_type_temporary": JobType.TEMPORARY,
    "vacancy_type_freelancer": JobType.FREELANCE,
    "vacancy_type_autonomous": JobType.FREELANCE,
}

WORKPLACE_LABELS = {"remote": "Remoto", "hybrid": "Híbrido", "on-site": "Presencial"}


class GupyLayoutChanged(ValueError):
    pass


def extractJobList(page: str) -> tuple[list[dict[str, Any]], int]:
    match = NEXT_DATA.search(page)
    if not match:
        raise GupyLayoutChanged("página sem __NEXT_DATA__")
    try:
        jobList = json.loads(match.group(1))["props"]["pageProps"]["initialJobList"]
        return list(jobList["data"]), int(jobList["pagination"]["total"])
    except (ValueError, KeyError, TypeError) as error:
        raise GupyLayoutChanged(f"__NEXT_DATA__ sem initialJobList: {error}") from error


def buildSearchUrl(keyword: str, jobFilter: JobFilter, page: int) -> str:
    params: list[tuple[str, str]] = [("term", keyword)]
    if jobFilter.locationMode in (LocationMode.REMOTE_BRAZIL, LocationMode.REMOTE_WORLDWIDE):
        params.append(("workplaceTypes[]", "remote"))
    elif jobFilter.wantsRegion and (uf := resolveUf(jobFilter.region)):
        params.append(("state", UF_STATES[uf]))
    if page > 1:
        params.append(("page", str(page)))
    return BASE_URL + urlencode(params, quote_via=quote, safe="[]")


def parseDate(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def locationText(raw: dict[str, Any]) -> str:
    city = (raw.get("city") or "").strip()
    state = (raw.get("state") or "").strip()
    place = ", ".join(part for part in (city, STATE_UFS.get(state, state)) if part)
    label = WORKPLACE_LABELS.get(raw.get("workplaceType") or "", "")
    if label == "Remoto":
        return f"Remoto{f' ({place})' if place else ''}"
    return " · ".join(part for part in (place, label) if part)


def cleanJobUrl(url: str) -> str:
    return url.split("?")[0]


def parseJob(raw: dict[str, Any]) -> Optional[Job]:
    title = (raw.get("name") or "").strip()
    url = (raw.get("jobUrl") or "").strip()
    if not title or not url.startswith("http"):
        return None
    url = cleanJobUrl(url)
    description = htmlLib.unescape(raw.get("description") or "").replace("\xa0", " ").strip()
    workplaceType = raw.get("workplaceType") or ""
    workplaceLabel = WORKPLACE_LABELS.get(workplaceType)
    return Job(
        id=Job.makeId(JobSource.GUPY, url),
        source=JobSource.GUPY,
        title=title,
        company=(raw.get("careerPageName") or "Empresa não informada").strip(),
        location=locationText(raw),
        isRemote=workplaceType == "remote",
        jobTypes=[TYPE_MAP.get(raw.get("type") or "", JobType.UNKNOWN)],
        seniority=seniorityFromTitle(title),
        description=description or title,
        url=url,
        tags=[tag for tag in (workplaceLabel, raw.get("city"), raw.get("state")) if tag],
        postedAt=parseDate(raw.get("publishedDate")),
    )


class GupyScraper(BaseScraper):
    sourceId = JobSource.GUPY
    name = "Gupy"
    description = (
        "Plataforma de recrutamento de boa parte das grandes empresas do Brasil. "
        "Traz a descrição completa da vaga."
    )

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        keywords = [keyword for keyword in jobFilter.keywords if keyword][:MAX_KEYWORDS] or ["desenvolvedor"]
        pageCount = max(1, min(MAX_PAGES, -(-jobFilter.limit // PAGE_SIZE)))
        results: dict[str, Job] = {}
        failures: list[str] = []

        async with httpClient() as client:
            for keyword in keywords:
                for page in range(1, pageCount + 1):
                    try:
                        response = await client.get(buildSearchUrl(keyword, jobFilter, page))
                        response.raise_for_status()
                        items, total = extractJobList(response.text)
                    except GupyLayoutChanged as error:
                        raise ScrapeError(self.sourceId, f"layout mudou: {error}") from error
                    except Exception as error:  # noqa: BLE001
                        failures.append(f"'{keyword}' p{page}: {error}")
                        break
                    for raw in items:
                        if (job := parseJob(raw)) and job.id not in results:
                            results[job.id] = job
                    if page * PAGE_SIZE >= total:
                        break
                    await asyncio.sleep(0.3)

        if failures and not results:
            raise ScrapeError(self.sourceId, "; ".join(failures))
        return list(results.values())
