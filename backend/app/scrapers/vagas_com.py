from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

from selectolax.parser import HTMLParser

from app.models.job import Job, JobFilter, JobSource, JobType, LocationMode, Seniority
from app.scrapers.base import BaseScraper, ScrapeError, httpClient
from app.services.dedup import stripAccents

BASE_URL = "https://www.vagas.com.br"

UF_SLUG: dict[str, str] = {
    "ac": "acre",
    "al": "alagoas",
    "am": "amazonas",
    "ap": "amapa",
    "ba": "bahia",
    "ce": "ceara",
    "df": "distrito-federal",
    "es": "espirito-santo",
    "go": "goias",
    "ma": "maranhao",
    "mg": "minas-gerais",
    "ms": "mato-grosso-do-sul",
    "mt": "mato-grosso",
    "pa": "para",
    "pb": "paraiba",
    "pe": "pernambuco",
    "pi": "piaui",
    "pr": "parana",
    "rj": "rio-de-janeiro",
    "rn": "rio-grande-do-norte",
    "ro": "rondonia",
    "rr": "roraima",
    "rs": "rio-grande-do-sul",
    "sc": "santa-catarina",
    "se": "sergipe",
    "sp": "sao-paulo",
    "to": "tocantins",
}

UF_ALIAS_FULL: dict[str, str] = {slug.replace("-", " "): uf for uf, slug in UF_SLUG.items()}
UF_ALIAS_FULL.update(
    {
        "distrito federal": "df",
        "brasilia": "df",
        "sao paulo": "sp",
        "rio de janeiro": "rj",
        "minas gerais": "mg",
        "rio grande do sul": "rs",
        "rio grande do norte": "rn",
        "santa catarina": "sc",
        "espirito santo": "es",
        "mato grosso": "mt",
        "mato grosso do sul": "ms",
    }
)

# Vagas.com indexes far more jobs by city than by state, so a bare UF maps to its capital.
UF_TO_CAPITAL: dict[str, str] = {
    "ac": "rio-branco",
    "al": "maceio",
    "am": "manaus",
    "ap": "macapa",
    "ba": "salvador",
    "ce": "fortaleza",
    "df": "brasilia",
    "es": "vitoria",
    "go": "goiania",
    "ma": "sao-luis",
    "mg": "belo-horizonte",
    "ms": "campo-grande",
    "mt": "cuiaba",
    "pa": "belem",
    "pb": "joao-pessoa",
    "pe": "recife",
    "pi": "teresina",
    "pr": "curitiba",
    "rj": "rio-de-janeiro",
    "rn": "natal",
    "ro": "porto-velho",
    "rr": "boa-vista",
    "rs": "porto-alegre",
    "sc": "florianopolis",
    "se": "aracaju",
    "sp": "sao-paulo",
    "to": "palmas",
}

SENIORITY_MAP: dict[str, Seniority] = {
    "júnior": Seniority.JUNIOR,
    "junior": Seniority.JUNIOR,
    "júnior/trainee": Seniority.JUNIOR,
    "junior/trainee": Seniority.JUNIOR,
    "trainee": Seniority.JUNIOR,
    "estagiário": Seniority.INTERN,
    "estagiario": Seniority.INTERN,
    "pleno": Seniority.MID,
    "sênior": Seniority.SENIOR,
    "senior": Seniority.SENIOR,
    "líder": Seniority.LEAD,
    "lider": Seniority.LEAD,
    "gerente": Seniority.LEAD,
    "diretor": Seniority.LEAD,
    "coordenador": Seniority.LEAD,
}


def slugify(value: str) -> str:
    slug = stripAccents(value).lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    return slug.strip("-")


def citySlugFromRegion(region: Optional[str]) -> Optional[str]:
    if not region:
        return None
    raw = stripAccents(region).strip()
    if not raw:
        return None

    for separator in ("/", "-", ","):
        if separator in raw:
            parts = [part.strip() for part in raw.split(separator) if part.strip()]
            if parts:
                first = parts[0]
                if len(first) == 2 and first.lower() in UF_SLUG:
                    return UF_TO_CAPITAL[first.lower()]
                slug = slugify(first)
                if slug and slug not in UF_SLUG:
                    return slug

    if len(raw) == 2 and raw.lower() in UF_SLUG:
        return UF_TO_CAPITAL[raw.lower()]
    slug = slugify(raw)
    if slug:
        for fullName, uf in UF_ALIAS_FULL.items():
            if slugify(fullName) == slug:
                return UF_TO_CAPITAL[uf]
        return slug
    return None


def parseDate(raw: str) -> Optional[datetime]:
    raw = (raw or "").strip()
    if not raw:
        return None
    for dateFormat in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(raw, dateFormat).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def classify(location: str, modalityText: str = "") -> tuple[bool, list[JobType]]:
    text = stripAccents((location + " " + modalityText).lower())
    isRemote = (
        "home office" in text
        or "remoto" in text
        or "100% home" in text
        or "trabalho remoto" in text
    )
    jobTypes: list[JobType] = []
    if "estagio" in text or "trainee" in text:
        jobTypes.append(JobType.INTERNSHIP)
    if "freela" in text:
        jobTypes.append(JobType.FREELANCE)
    if "temporari" in text:
        jobTypes.append(JobType.TEMPORARY)
    if " pj " in f" {text} " or "pessoa juridica" in text:
        jobTypes.append(JobType.CONTRACT)
    if "meio periodo" in text or "part time" in text or "part-time" in text:
        jobTypes.append(JobType.PART_TIME)
    if not jobTypes:
        jobTypes.append(JobType.FULL_TIME)
    return isRemote, jobTypes


def seniorityFromText(text: str) -> Seniority:
    if not text:
        return Seniority.UNKNOWN
    return SENIORITY_MAP.get(text.lower().strip(), Seniority.UNKNOWN)


class VagasComScraper(BaseScraper):
    sourceId = JobSource.VAGAS_COM
    name = "Vagas.com"
    description = "Portal generalista BR com URLs amigáveis por cargo/UF/home-office."

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        keywords = jobFilter.keywords or [None]
        results: list[Job] = []
        seenIds: set[str] = set()

        try:
            async with httpClient() as client:
                for keyword in keywords[:5]:
                    baseUrl = self.buildUrl(jobFilter, keyword)
                    pageCount = max(1, min(3, (jobFilter.limit // 30) + 1))
                    for page in range(1, pageCount + 1):
                        url = baseUrl
                        if page > 1:
                            separator = "&" if "?" in url else "?"
                            url = f"{url}{separator}pagina={page}"
                        try:
                            response = await client.get(url)
                        except Exception as exc:  # noqa: BLE001
                            raise ScrapeError(self.sourceId, f"GET {url} falhou: {exc}") from exc
                        # 404 means the keyword + city combination does not exist.
                        if response.status_code == 404:
                            break
                        if response.status_code != 200:
                            raise ScrapeError(self.sourceId, f"HTTP {response.status_code} em {url}")
                        cards = self.parseListing(response.text)
                        if not cards:
                            break
                        newInPage = 0
                        for job in cards:
                            if job.id in seenIds:
                                continue
                            seenIds.add(job.id)
                            results.append(job)
                            newInPage += 1
                        if newInPage == 0:
                            break
        except ScrapeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

        return results

    def buildUrl(self, jobFilter: JobFilter, keyword: Optional[str]) -> str:
        keywordSlug = slugify(keyword) if keyword else None

        if jobFilter.locationMode == LocationMode.REMOTE_BRAZIL:
            return f"{BASE_URL}/vagas-de-{keywordSlug or 'desenvolvedor'}-home-office"

        if jobFilter.wantsRegion:
            citySlug = citySlugFromRegion(jobFilter.region)
            if citySlug:
                if keywordSlug:
                    return f"{BASE_URL}/vagas-de-{keywordSlug}-em-{citySlug}"
                return f"{BASE_URL}/vagas-em-{citySlug}"

        if not keywordSlug:
            return f"{BASE_URL}/vagas-de-desenvolvedor"
        return f"{BASE_URL}/vagas-de-{keywordSlug}"

    def parseListing(self, html: str) -> list[Job]:
        tree = HTMLParser(html)
        jobs: list[Job] = []
        for card in tree.css("li.vaga"):
            job = self.parseCard(card)
            if job:
                jobs.append(job)
        return jobs

    def parseCard(self, card) -> Optional[Job]:  # noqa: ANN001
        link = card.css_first("h2.cargo a") or card.css_first("a.link-detalhes-vaga")
        if not link:
            return None
        href = (link.attributes.get("href") or "").strip()
        if not href:
            return None
        url = href if href.startswith("http") else f"{BASE_URL}{href}"

        titleAttribute = link.attributes.get("title")
        title = (titleAttribute or link.text(strip=True) or "").strip()
        if not title:
            return None

        companyNode = card.css_first("span.emprVaga, .emprVaga")
        company = companyNode.text(strip=True) if companyNode else ""
        company = " ".join(company.split()) or "Empresa não informada"

        seniorityNode = card.css_first("span.nivelVaga, .nivelVaga")
        seniorityText = seniorityNode.text(strip=True) if seniorityNode else ""
        seniority = seniorityFromText(seniorityText)

        locationNode = card.css_first(".vaga-local")
        rawLocation = locationNode.text(strip=True) if locationNode else ""
        location = re.split(r"A empresa aceita", rawLocation)[0].strip()
        location = " ".join(location.split())

        dateNode = card.css_first(".data-publicacao")
        postedAt = parseDate(dateNode.text(strip=True)) if dateNode else None

        descriptionNode = card.css_first(".detalhes p")
        description = descriptionNode.text(strip=True) if descriptionNode else ""
        description = " ".join(description.split())

        isRemote, jobTypes = classify(location, description)

        tags: list[str] = []
        if seniorityText:
            tags.append(seniorityText)
        if location and "/" in location:
            tags.append(location.split("/")[-1].strip())

        return Job(
            id=Job.makeId(self.sourceId, url),
            source=self.sourceId,
            title=title,
            company=company,
            location=location,
            isRemote=isRemote,
            jobTypes=jobTypes,
            seniority=seniority,
            description=description or f"{title} — {company}",
            url=url,
            tags=tags,
            postedAt=postedAt,
        )
