from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from app.models.job import Job, JobFilter, JobSource, JobType, LocationMode
from app.scrapers.base import BaseScraper, ScrapeError, httpClient
from app.services.dedup import stripAccents

BASE_URL = "https://trampos.co"

API_URL = f"{BASE_URL}/api/v2/opportunities"
MAX_KEYWORDS = 3
MAX_PAGES = 2
FALLBACK_CATEGORY = "ti"

TYPE_MAP: dict[str, JobType] = {
    "emprego": JobType.FULL_TIME,
    "estagio": JobType.INTERNSHIP,
    "freela": JobType.FREELANCE,
    "freelancer": JobType.FREELANCE,
    "temporario": JobType.TEMPORARY,
    "pj": JobType.CONTRACT,
}

UF_NAMES: dict[str, str] = {
    "ac": "AC", "al": "AL", "am": "AM", "ap": "AP", "ba": "BA",
    "ce": "CE", "df": "DF", "es": "ES", "go": "GO", "ma": "MA",
    "mg": "MG", "ms": "MS", "mt": "MT", "pa": "PA", "pb": "PB",
    "pe": "PE", "pi": "PI", "pr": "PR", "rj": "RJ", "rn": "RN",
    "ro": "RO", "rr": "RR", "rs": "RS", "sc": "SC", "se": "SE",
    "sp": "SP", "to": "TO",
}


def resolveUf(region: Optional[str]) -> Optional[str]:
    if not region:
        return None
    plain = stripAccents(region.lower()).strip()
    for token in plain.replace("/", " ").replace("-", " ").replace(",", " ").split():
        if len(token) == 2 and token.upper() in UF_NAMES.values():
            return token.upper()
    return None


def normalizeState(value: Any) -> str:
    if not value or not isinstance(value, str):
        return ""
    if len(value) == 2 and value.upper() in UF_NAMES.values():
        return value.upper()
    return value


def locationText(state: Any, city: Any, homeOffice: bool) -> str:
    if homeOffice:
        return "Home Office (BR)"
    stateNorm = normalizeState(state) if state else ""
    parts: list[str] = []
    # When there is no real city, Trampos often puts the company name (uppercase) in `city`.
    if isinstance(city, str) and city and not city.isupper() and not stateNorm == city:
        parts.append(city.strip())
    if stateNorm:
        parts.append(stateNorm)
    return " / ".join(parts) if parts else ""


def flattenUnique(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(str(item) for item in value if item)
    if isinstance(value, str):
        return value
    return ""


def salaryText(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not any(char.isdigit() for char in value):
        return None
    return value.strip()


def parsePublished(value: Any) -> Optional[datetime]:
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        pass
    return None


class TramposScraper(BaseScraper):
    sourceId = JobSource.TRAMPOS
    name = "Trampos.co"
    description = "Portal BR de vagas em comunicação e tech (API JSON do próprio site)."

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        results: dict[str, Job] = {}
        failures: list[str] = []
        async with httpClient(headers={"Accept": "application/json"}) as client:
            for params in self.buildQueries(jobFilter):
                for page in range(1, MAX_PAGES + 1):
                    try:
                        response = await client.get(API_URL, params={**params, "page": page})
                        response.raise_for_status()
                        payload = response.json()
                    except Exception as error:  # noqa: BLE001
                        failures.append(f"{params} p{page}: {error}")
                        break
                    if "opportunities" not in payload:
                        raise ScrapeError(self.sourceId, "layout mudou: resposta sem 'opportunities'")
                    for raw in payload["opportunities"]:
                        if (job := self.parseOpportunity(raw, jobFilter)) and job.id not in results:
                            results[job.id] = job
                    if page >= int((payload.get("pagination") or {}).get("total_pages") or 1):
                        break
        if failures and not results:
            raise ScrapeError(self.sourceId, "; ".join(failures))
        return list(results.values())

    def buildQueries(self, jobFilter: JobFilter) -> list[dict[str, str]]:
        base: dict[str, str] = {}
        if jobFilter.locationMode == LocationMode.REMOTE_BRAZIL:
            base["lc"] = "home-office"
        keywords = [keyword for keyword in jobFilter.keywords if keyword][:MAX_KEYWORDS]
        if not keywords:
            return [{**base, "ct": FALLBACK_CATEGORY}]
        return [{**base, "tr": keyword} for keyword in keywords]

    def parseOpportunity(self, raw: dict[str, Any], jobFilter: JobFilter) -> Optional[Job]:
        opportunityId = raw.get("id")
        if opportunityId is None:
            return None
        url = f"{BASE_URL}/oportunidades/{opportunityId}"
        name = (raw.get("name") or "").strip()
        if not name:
            return None
        title = name.title() if name == name.lower() else name

        companyField = raw.get("custom_company_name") or raw.get("company_name") or raw.get("company")
        if isinstance(companyField, dict):
            company = str(companyField.get("name") or "Empresa não informada").strip()
        elif isinstance(companyField, list):
            company = next(
                (str(item).strip() for item in companyField if item),
                "Empresa não informada",
            )
        else:
            company = str(companyField or "Empresa não informada").strip()

        typeSlug = (raw.get("type_slug") or "").lower()
        jobType = TYPE_MAP.get(typeSlug, JobType.FULL_TIME)

        isRemote = bool(raw.get("home_office"))
        if jobFilter.locationMode == LocationMode.REMOTE_BRAZIL and not isRemote:
            return None

        location = locationText(raw.get("state"), raw.get("city"), isRemote)
        if jobFilter.wantsRegion:
            targetUf = resolveUf(jobFilter.region)
            if targetUf:
                currentUf = normalizeState(raw.get("state"))
                if currentUf and currentUf != targetUf:
                    return None

        typeName = flattenUnique(raw.get("type_name"))
        category = flattenUnique(raw.get("category_name"))
        tags = [tag for tag in (typeName, category) if tag]

        descriptionParts = [part for part in (typeName, category, location) if part]
        description = " — ".join(descriptionParts) or title

        return Job(
            id=Job.makeId(self.sourceId, url),
            source=self.sourceId,
            title=title,
            company=company,
            location=location,
            isRemote=isRemote,
            jobTypes=[jobType],
            description=description,
            url=url,
            tags=tags,
            salaryText=salaryText(raw.get("salary")),
            postedAt=parsePublished(raw.get("published_at")),
        )
