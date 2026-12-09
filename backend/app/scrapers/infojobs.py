from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlencode

from selectolax.parser import HTMLParser

from app.models.job import Job, JobFilter, JobSource, JobType, LocationMode
from app.scrapers.base import BaseScraper, ScrapeError, httpClient

BASE_URL = "https://www.infojobs.com.br"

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
UF_ALIAS_FULL.update({
    "distrito federal": "df",
    "são paulo": "sp",
    "rio de janeiro": "rj",
    "minas gerais": "mg",
    "rio grande do sul": "rs",
    "rio grande do norte": "rn",
    "santa catarina": "sc",
    "espírito santo": "es",
    "mato grosso": "mt",
    "mato grosso do sul": "ms",
    "paraná": "pr",
    "paraíba": "pb",
    "ceará": "ce",
    "goiás": "go",
    "amapá": "ap",
    "pará": "pa",
    "piauí": "pi",
    "rondônia": "ro",
    "maranhão": "ma",
    "tocantins": "to",
    "amazonas": "am",
    "roraima": "rr",
    "acre": "ac",
    "alagoas": "al",
    "bahia": "ba",
    "pernambuco": "pe",
    "sergipe": "se",
})


def resolveUf(region: str | None) -> str | None:
    if not region:
        return None
    raw = region.strip().lower()
    if not raw:
        return None
    for token in raw.replace("/", " ").replace("-", " ").replace(",", " ").split():
        if len(token) == 2 and token in UF_SLUG:
            return token
    for fullName, uf in UF_ALIAS_FULL.items():
        if fullName in raw:
            return uf
    return None


def parseDate(raw: str | None) -> datetime | None:
    if not raw:
        return None
    raw = raw.strip()
    for dateFormat in ("%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw, dateFormat).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def classifyModality(modality: str, location: str) -> tuple[bool, list[JobType]]:
    text = modality.lower() + " " + location.lower()
    isRemote = (
        "home office" in text
        or "remoto" in text
        or "100% remoto" in text
        or "todo brasil" in text
        or "trabalho remoto" in text
    )
    jobTypes: list[JobType] = []
    if "estágio" in text or "estagio" in text or "trainee" in text:
        jobTypes.append(JobType.INTERNSHIP)
    if "freela" in text:
        jobTypes.append(JobType.FREELANCE)
    if "temporári" in text or "temporario" in text:
        jobTypes.append(JobType.TEMPORARY)
    if " pj " in f" {text} " or "pessoa jur" in text:
        jobTypes.append(JobType.CONTRACT)
    if "meio período" in text or "meio periodo" in text or "part time" in text or "part-time" in text:
        jobTypes.append(JobType.PART_TIME)
    if not jobTypes:
        jobTypes.append(JobType.FULL_TIME)
    return isRemote, jobTypes


def looksLikeSalary(text: str) -> bool:
    text = text.lower()
    return "r$" in text or "a combinar" in text


def looksLikeModality(text: str) -> bool:
    text = text.lower()
    return any(marker in text for marker in ("presencial", "híbrido", "hibrido", "home office", "remoto"))


class InfoJobsScraper(BaseScraper):
    sourceId = JobSource.INFOJOBS
    name = "InfoJobs Brasil"
    description = "Maior portal generalista BR. Filtra por UF (via URL amigável) e remoto."

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        results: list[Job] = []
        keywords = jobFilter.keywords or [""]

        try:
            async with httpClient() as client:
                for keyword in keywords[:5]:
                    baseUrl = self.buildUrl(jobFilter, keyword)
                    pageCount = max(1, min(3, (jobFilter.limit // 20) + 1))
                    for page in range(1, pageCount + 1):
                        url = baseUrl
                        if page > 1:
                            separator = "&" if "?" in url else "?"
                            url = f"{url}{separator}page={page}"
                        try:
                            response = await client.get(url)
                        except Exception as exc:  # noqa: BLE001
                            raise ScrapeError(self.sourceId, f"GET {url} falhou: {exc}") from exc
                        if response.status_code != 200:
                            raise ScrapeError(self.sourceId, f"HTTP {response.status_code} em {url}")
                        pageJobs = self.parseListing(response.text)
                        if not pageJobs:
                            break
                        results.extend(pageJobs)
        except ScrapeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

        seenIds: set[str] = set()
        uniqueJobs: list[Job] = []
        for job in results:
            if job.id in seenIds:
                continue
            seenIds.add(job.id)
            uniqueJobs.append(job)
        return uniqueJobs

    def buildUrl(self, jobFilter: JobFilter, keyword: str) -> str:
        params: dict[str, str] = {}
        if keyword:
            params["palabra"] = keyword

        if jobFilter.wantsRegion:
            uf = resolveUf(jobFilter.region)
            if uf:
                query = f"?{urlencode(params)}" if params else ""
                return f"{BASE_URL}/empregos-em-{UF_SLUG[uf]}.aspx{query}"

        if jobFilter.locationMode == LocationMode.REMOTE_BRAZIL:
            params["teletrabajo"] = "true"

        query = f"?{urlencode(params)}" if params else ""
        return f"{BASE_URL}/empregos.aspx{query}"

    def parseListing(self, html: str) -> list[Job]:
        tree = HTMLParser(html)
        jobs: list[Job] = []
        for card in tree.css("div[class*='js_vacancyLoad']"):
            job = self.parseCard(card)
            if job:
                jobs.append(job)
        return jobs

    def parseCard(self, card) -> Job | None:  # noqa: ANN001
        href = (card.attributes.get("data-href") or "").strip()
        if not href:
            return None
        url = href if href.startswith("http") else f"{BASE_URL}{href}"

        titleNode = card.css_first("h2, h3")
        title = titleNode.text(strip=True) if titleNode else ""
        if not title:
            return None

        company = ""
        for companyLink in card.css("a[href*='/empresa-']"):
            companyText = companyLink.text(strip=True)
            if companyText:
                company = " ".join(companyText.split())
                break

        dateNode = card.css_first(".js_date")
        postedAt = parseDate(dateNode.attributes.get("data-value")) if dateNode else None

        locationNode = card.css_first("div.mb-8")
        rawLocation = locationNode.text(strip=True) if locationNode else ""
        location = rawLocation.split(",0Km")[0].strip()
        location = " ".join(location.split())

        salary = None
        modality = ""
        # Salary and modality live in class-less leaf divs with no other marker.
        for div in card.css("div"):
            className = (div.attributes.get("class") or "").strip()
            if className or div.css("div") or div.css("span"):
                continue
            text = " ".join(div.text(deep=True, strip=True).split())
            if not text or len(text) > 80:
                continue
            if salary is None and looksLikeSalary(text):
                salary = text
            elif not modality and looksLikeModality(text):
                modality = text

        isRemote, jobTypes = classifyModality(modality, location)

        tags: list[str] = []
        if modality:
            tags.append(modality)
        if location and location.lower() != "todo brasil":
            tags.append(location)

        return Job(
            id=Job.makeId(self.sourceId, url),
            source=self.sourceId,
            title=title,
            company=company or "Empresa não informada",
            location=location,
            isRemote=isRemote,
            jobTypes=jobTypes,
            description=f"{title} — {company} ({location})" if company else title,
            url=url,
            tags=tags,
            salaryText=salary,
            postedAt=postedAt,
        )
