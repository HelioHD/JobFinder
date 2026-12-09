from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Iterable, Optional

from app.models.job import Job, JobFilter, JobSource, JobType, LocationMode
from app.scrapers.base import BaseScraper, ScrapeError, httpClient
from app.services.dedup import stripAccents

BASE_URL = "https://trampos.co"

CATEGORY_SLUGS: list[str] = [
    "ti",
    "design",
    "dados",
    "marketing",
    "midia",
    "criacao",
    "produto",
    "comercial",
]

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


def balancedJson(text: str, start: int) -> Optional[str]:
    # Brace counting instead of a regex: the embedded config is deeply nested.
    depth = 0
    inString = False
    escaped = False
    index = start
    while index < len(text):
        char = text[index]
        if inString:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                inString = False
        else:
            if char == '"':
                inString = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[start : index + 1]
        index += 1
    return None


def extractInitialConfig(html: str) -> Optional[dict[str, Any]]:
    markerIndex = html.find("window.initialLoad")
    if markerIndex < 0:
        return None
    configIndex = html.find("config:", markerIndex)
    if configIndex < 0:
        return None
    brace = html.find("{", configIndex)
    if brace < 0:
        return None
    raw = balancedJson(html, brace)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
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
    description = "Portal BR de vagas em comunicação e tech (JSON embutido na página)."

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        results: list[Job] = []
        seenIds: set[str] = set()
        urls = self.buildUrls(jobFilter)

        try:
            async with httpClient() as client:
                for url in urls:
                    try:
                        response = await client.get(url)
                    except Exception:
                        continue
                    if response.status_code != 200:
                        continue
                    config = extractInitialConfig(response.text)
                    if not config:
                        continue
                    for raw in self.iterOpportunities(config):
                        job = self.parseOpportunity(raw, jobFilter)
                        if not job:
                            continue
                        if job.id in seenIds:
                            continue
                        seenIds.add(job.id)
                        results.append(job)
        except Exception as exc:  # noqa: BLE001
            raise ScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

        return results

    def buildUrls(self, jobFilter: JobFilter) -> list[str]:
        urls: list[str] = []
        if jobFilter.locationMode == LocationMode.REMOTE_BRAZIL:
            urls.append(f"{BASE_URL}/oportunidades/home-office")
        urls.append(f"{BASE_URL}/oportunidades/categoria/ti")
        urls.append(f"{BASE_URL}/oportunidades/categoria/dados")
        urls.append(f"{BASE_URL}/oportunidades/categoria/produto")
        urls.append(f"{BASE_URL}/oportunidades")
        return list(dict.fromkeys(urls))

    def iterOpportunities(self, config: dict[str, Any]) -> Iterable[dict[str, Any]]:
        for item in config.get("highlighted_opportunities") or []:
            if isinstance(item, dict):
                yield item
        for group in config.get("opportunity_groups") or []:
            if not isinstance(group, dict):
                continue
            for item in group.get("opportunities") or []:
                if isinstance(item, dict):
                    yield item

    def parseOpportunity(self, raw: dict[str, Any], jobFilter: JobFilter) -> Optional[Job]:
        opportunityId = raw.get("id")
        if opportunityId is None:
            return None
        url = f"{BASE_URL}/oportunidades/{opportunityId}"
        name = (raw.get("name") or "").strip()
        if not name:
            return None
        title = name.title() if name == name.lower() else name

        companyField = raw.get("company_name")
        if isinstance(companyField, list):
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
            postedAt=parsePublished(raw.get("published_at")),
        )
