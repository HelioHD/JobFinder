from __future__ import annotations

import asyncio
import logging

from app.models.course import Course, CourseFilter, CourseSource, CourseType
from app.scrapers.course_base import BaseCourseScraper, CourseScrapeError

logger = logging.getLogger(__name__)

GOOGLE_BASE = "https://www.google.com"

# Only applied when exactly one type is selected, to avoid over-narrowing the query.
TYPE_QUERY_HINTS: dict[CourseType, str] = {
    CourseType.CERTIFICATION: "certificação",
    CourseType.COURSE: "curso online",
    CourseType.POSTGRAD: "pós-graduação EAD",
    CourseType.COLLEGE: "graduação EAD faculdade",
}

MAX_RESULTS = 6


def inferTypeFromTitle(title: str) -> CourseType:
    normalized = title.lower()
    if any(hint in normalized for hint in ("pós-gradua", "pos-gradua", "mba", "especializa")):
        return CourseType.POSTGRAD
    if any(hint in normalized for hint in ("certifica", "certification")):
        return CourseType.CERTIFICATION
    if any(
        hint in normalized
        for hint in ("graduação", "graduacao", "bacharel", "tecnólogo", "tecnologo", "licenciatura")
    ):
        return CourseType.COLLEGE
    return CourseType.COURSE


class WebSearchCourseScraper(BaseCourseScraper):
    sourceId = CourseSource.WEB_SEARCH
    name = "Busca no Google"
    description = (
        "Busca orgânica no Google — cobre instituições de pós-graduação/"
        "faculdade que não estão em nenhum catálogo fechado. Sem preço/"
        "certificado estruturado (fica 'verificar no site'). Mais lenta que "
        "as outras fontes (resolve cada link individualmente) e sujeita a "
        "rate-limit do Google sob uso pesado — nesse caso volta vazia."
    )

    async def fetch(self, courseFilter: CourseFilter) -> list[Course]:
        if not courseFilter.keywords:
            return []
        # Plain courses are covered faster by Udemy; only pay this source's latency for other types.
        if courseFilter.courseTypes == [CourseType.COURSE]:
            return []

        from urllib.parse import quote_plus

        from scrapling.fetchers import AsyncStealthySession

        queryTerms = list(courseFilter.keywords)[:4]
        if len(courseFilter.courseTypes) == 1:
            hint = TYPE_QUERY_HINTS.get(courseFilter.courseTypes[0])
            if hint:
                queryTerms.append(hint)
        query = " ".join(queryTerms)
        url = f"{GOOGLE_BASE}/search?q={quote_plus(query)}&hl=pt-BR&gl=br&num=20"

        results: list[Course] = []
        seen: set[str] = set()

        try:
            async with AsyncStealthySession(headless=True, max_pages=1) as session:
                try:
                    response = await session.fetch(url, network_idle=True, timeout=25000, block_ads=True)
                except Exception as exc:  # noqa: BLE001
                    raise CourseScrapeError(self.sourceId, f"Falha na busca '{query}': {exc}") from exc

                if response.status != 200:
                    return []

                for heading in response.css("h3")[:MAX_RESULTS]:
                    parsed = self.extractResult(heading)
                    if not parsed:
                        continue
                    title, gotoPath, provider = parsed

                    realUrl = await self.resolveRedirect(session, gotoPath)
                    if not realUrl:
                        continue

                    course = self.buildCourse(title, realUrl, provider, courseFilter)
                    if course.id in seen:
                        continue
                    seen.add(course.id)
                    results.append(course)
                    await asyncio.sleep(0.2)
        except CourseScrapeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise CourseScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

        return results

    def extractResult(self, heading):  # noqa: ANN001, ANN201
        title = heading.get_all_text().strip()
        if not title or title.lower().startswith("ai mode reply"):
            return None

        node = heading
        href = None
        for _ in range(6):
            node = node.parent
            if node is None:
                break
            if node.tag == "a":
                href = node.attrib.get("href")
                break
        # Google obfuscates result links as /goto?url=...; they are resolved with an extra fetch.
        if not href or not href.startswith("/goto"):
            return None

        provider = None
        block = heading
        for _ in range(6):
            block = block.parent
            if block is None:
                break
            providerElements = block.css("span.VuuXrf")
            if providerElements:
                provider = providerElements[0].get_all_text().strip()
                break

        return title, href, provider

    async def resolveRedirect(self, session, gotoPath: str) -> str | None:  # noqa: ANN001
        try:
            response = await session.fetch(f"{GOOGLE_BASE}{gotoPath}", network_idle=False, timeout=10000)
            finalUrl = str(response.url)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Falha ao resolver redirect do Google: %s", exc)
            return None
        if not finalUrl.startswith("http") or "google.com" in finalUrl:
            return None
        return finalUrl

    def buildCourse(self, title: str, url: str, provider: str | None, courseFilter: CourseFilter) -> Course:
        from urllib.parse import urlparse

        if not provider:
            provider = urlparse(url).netloc.replace("www.", "")

        # A single selected type also shaped the query, so trust it over guessing from the title.
        if len(courseFilter.courseTypes) == 1:
            courseType = courseFilter.courseTypes[0]
        else:
            courseType = inferTypeFromTitle(title)

        return Course(
            id=Course.makeId(self.sourceId, url),
            source=self.sourceId,
            courseType=courseType,
            provider=provider,
            title=title,
            description=f"{title} — {provider}",
            url=url,
            themeTags=list(courseFilter.keywords)[:5],
            price=None,
            hasCertificate=None,
        )
