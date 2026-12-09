from __future__ import annotations

import asyncio
import logging
import re
from urllib.parse import urlencode, urljoin

from app.models.course import Course, CourseFilter, CourseSource, CourseType
from app.scrapers.course_base import BaseCourseScraper, CourseScrapeError

logger = logging.getLogger(__name__)

BASE_URL = "https://www.udemy.com"
SEARCH_PATH = "/courses/search/"
RESULTS_PER_PAGE = 24


def parsePrice(text: str) -> float:
    if not text:
        return 0.0
    normalized = text.strip().lower()
    if "gratuito" in normalized or "free" in normalized:
        return 0.0
    brlMatch = re.search(r"(\d{1,3}(?:\.\d{3})*),(\d{2})", text)
    if brlMatch:
        integerPart = brlMatch.group(1).replace(".", "")
        return float(f"{integerPart}.{brlMatch.group(2)}")
    digitsMatch = re.search(r"(\d+)", text)
    if digitsMatch:
        return float(digitsMatch.group(1))
    return 0.0


def parseRating(text: str) -> float | None:
    ratingMatch = re.search(r"(\d[.,]\d)\s*de\s*5", text or "", re.IGNORECASE)
    if not ratingMatch:
        return None
    return float(ratingMatch.group(1).replace(",", "."))


class UdemyCourseScraper(BaseCourseScraper):
    sourceId = CourseSource.UDEMY
    name = "Udemy"
    description = (
        "Maior catálogo de cursos por tema livre, com preço real por item e "
        "filtro nativo de gratuito. Certificado de conclusão em qualquer curso."
    )

    async def fetch(self, courseFilter: CourseFilter) -> list[Course]:
        from scrapling.fetchers import AsyncStealthySession

        # Udemy only has plain courses; labelling them as certification/postgrad would be wrong.
        if courseFilter.courseTypes and CourseType.COURSE not in courseFilter.courseTypes:
            return []

        keywords = (courseFilter.keywords or [""])[:2]
        pages = max(1, min(2, (courseFilter.limit // RESULTS_PER_PAGE) + 1))
        freeOnly = courseFilter.maxPrice is not None and courseFilter.maxPrice <= 0

        results: list[Course] = []
        seen: set[str] = set()

        try:
            async with AsyncStealthySession(headless=True, max_pages=1) as session:
                for keyword in keywords:
                    for page in range(1, pages + 1):
                        params: dict[str, str] = {"q": keyword, "p": str(page)}
                        if freeOnly:
                            params["price"] = "price-free"
                        url = f"{BASE_URL}{SEARCH_PATH}?{urlencode(params)}"
                        try:
                            response = await session.fetch(
                                url,
                                network_idle=True,
                                timeout=25000,
                                block_ads=True,
                                wait_selector='a[href*="/course/"]',
                                wait_selector_state="attached",
                                wait=3000,
                            )
                        except Exception as exc:  # noqa: BLE001
                            raise CourseScrapeError(self.sourceId, f"Falha ao buscar '{keyword}': {exc}") from exc

                        if response.status != 200:
                            break
                        newCount = 0
                        # Udemy appends a build hash to class names, hence the [class*=...] selectors.
                        for card in response.css('section[class*="course-product-card--card"]'):
                            course = self.parseCard(card, courseFilter)
                            if not course or course.id in seen:
                                continue
                            seen.add(course.id)
                            results.append(course)
                            newCount += 1
                        if newCount == 0:
                            break
                        await asyncio.sleep(0.4)
        except CourseScrapeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise CourseScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

        return results

    def parseCard(self, card, courseFilter: CourseFilter):  # noqa: ANN001, ANN201
        titleElements = card.css('h2[class*="card-title-module--title"]')
        title = titleElements[0].get_all_text().strip() if titleElements else ""
        if not title:
            return None

        linkElements = card.css('a[href*="/course/"]')
        if not linkElements:
            return None
        href = linkElements[0].attrib.get("href", "")
        if not href:
            return None
        url = urljoin(BASE_URL, href)

        priceElements = card.css('div[data-purpose="course-price-text"]')
        priceText = priceElements[0].get_all_text() if priceElements else ""

        return Course(
            id=Course.makeId(self.sourceId, url),
            source=self.sourceId,
            courseType=CourseType.COURSE,
            provider="Udemy",
            title=title,
            description=title,
            url=url,
            themeTags=list(courseFilter.keywords)[:5],
            price=parsePrice(priceText),
            currency="BRL",
            # Udemy issues a completion certificate for every course, paid or free.
            hasCertificate=True,
            rating=parseRating(card.get_all_text()),
        )
