from __future__ import annotations

import asyncio
from urllib.parse import urlencode

from app.models.job import Job, JobFilter, JobSource, JobType, Seniority
from app.scrapers.base import BaseScraper, ScrapeError
from app.services.dedup import stripAccents

BASE_URL = "https://br.indeed.com"
RESULTS_PER_PAGE = 10


def locationText(jobFilter: JobFilter) -> str:
    # Indeed geocodes free text (even a neighbourhood) and searches by proximity.
    if jobFilter.wantsRegion and jobFilter.region:
        return jobFilter.region
    return "Brasil"


def classify(text: str) -> tuple[bool, list[JobType]]:
    normalized = stripAccents(text.lower())
    isRemote = "home office" in normalized or "remoto" in normalized or "trabalho remoto" in normalized
    jobTypes: list[JobType] = []
    if "estagio" in normalized or "trainee" in normalized:
        jobTypes.append(JobType.INTERNSHIP)
    if "freelance" in normalized or "freela" in normalized:
        jobTypes.append(JobType.FREELANCE)
    if "temporari" in normalized:
        jobTypes.append(JobType.TEMPORARY)
    if " pj " in f" {normalized} " or "pessoa juridica" in normalized:
        jobTypes.append(JobType.CONTRACT)
    if "meio periodo" in normalized or "part time" in normalized or "part-time" in normalized:
        jobTypes.append(JobType.PART_TIME)
    if not jobTypes:
        jobTypes.append(JobType.FULL_TIME)
    return isRemote, jobTypes


def seniorityFromTitle(title: str) -> Seniority:
    normalized = stripAccents(title.lower())
    if "estagi" in normalized or "trainee" in normalized:
        return Seniority.INTERN
    if "junior" in normalized or " jr" in normalized:
        return Seniority.JUNIOR
    if "pleno" in normalized:
        return Seniority.MID
    if "senior" in normalized or " sr" in normalized:
        return Seniority.SENIOR
    if "lider" in normalized or "coordenador" in normalized or "gerente" in normalized or "supervisor" in normalized:
        return Seniority.LEAD
    return Seniority.UNKNOWN


class IndeedScraper(BaseScraper):
    sourceId = JobSource.INDEED
    name = "Indeed Brasil"
    description = (
        "Maior generalista do Brasil — forte em vagas não-tech (varejo, "
        "alimentação, atendimento). Suporta busca por bairro/proximidade."
    )

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        # Indeed blocks plain HTTP scraping; Scrapling's undetected Chromium gets through without captcha.
        from scrapling.fetchers import AsyncStealthySession

        keywords = (jobFilter.keywords or [""])[:2]
        location = locationText(jobFilter)
        pageCount = max(1, min(2, (jobFilter.limit // RESULTS_PER_PAGE) + 1))

        results: list[Job] = []
        seenIds: set[str] = set()

        try:
            async with AsyncStealthySession(headless=True, max_pages=1) as session:
                for keyword in keywords:
                    for page in range(pageCount):
                        params = {"q": keyword, "l": location}
                        if page > 0:
                            params["start"] = str(page * RESULTS_PER_PAGE)
                        url = f"{BASE_URL}/jobs?{urlencode(params)}"
                        try:
                            response = await session.fetch(
                                url,
                                network_idle=True,
                                timeout=25000,
                                block_ads=True,
                                disable_resources=True,
                            )
                        except Exception as exc:  # noqa: BLE001
                            raise ScrapeError(self.sourceId, f"Falha ao buscar '{keyword}': {exc}") from exc

                        if response.status != 200:
                            break
                        newCount = 0
                        for card in response.css("div.job_seen_beacon"):
                            job = self.parseCard(card, jobFilter)
                            if not job or job.id in seenIds:
                                continue
                            seenIds.add(job.id)
                            results.append(job)
                            newCount += 1
                        if newCount == 0:
                            break
                        await asyncio.sleep(0.4)
        except ScrapeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

        return results

    def parseCard(self, card, jobFilter: JobFilter) -> Job | None:  # noqa: ANN001
        link = card.css("a[data-jk]")
        if not link:
            return None
        jobKey = link[0].attrib.get("data-jk", "")
        if not jobKey:
            return None
        url = f"{BASE_URL}/viewjob?jk={jobKey}"

        titleElements = card.css("span[id^='jobTitle-']")
        title = (
            (titleElements[0].attrib.get("title") or titleElements[0].get_all_text()).strip()
            if titleElements
            else ""
        )
        if not title:
            return None

        companyElements = card.css("span[data-testid='company-name']")
        company = companyElements[0].get_all_text().strip() if companyElements else "Empresa não informada"

        locationElements = card.css("div[data-testid='text-location']")
        location = locationElements[0].get_all_text().strip() if locationElements else ""

        salary = None
        metaTexts: list[str] = []
        for item in card.css("li[data-testid*='attribute_snippet_testid']"):
            text = item.get_all_text().strip()
            if not text:
                continue
            metaTexts.append(text)
            if salary is None and "salary-snippet-container" in (item.attrib.get("class") or ""):
                salary = text

        isRemote, jobTypes = classify(" ".join([location, *metaTexts]))

        tags = list(metaTexts)
        if location:
            tags.append(location)
        # Indeed already filtered by proximity to the searched region (maybe a neighbourhood),
        # but cards only show the city; stamping the region lets the matcher keep these jobs.
        if jobFilter.wantsRegion and jobFilter.region:
            tags.append(jobFilter.region)

        return Job(
            id=Job.makeId(self.sourceId, url),
            source=self.sourceId,
            title=title,
            company=company,
            location=location,
            isRemote=isRemote,
            jobTypes=jobTypes,
            seniority=seniorityFromTitle(title),
            description=f"{title} — {company}" + (f" ({location})" if location else ""),
            url=url,
            tags=tags,
            salaryText=salary,
        )
