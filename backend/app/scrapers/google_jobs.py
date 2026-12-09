from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote_plus

from app.models.job import Job, JobFilter, JobSource, JobType, LocationMode
from app.scrapers._playwright import PlaywrightUnavailable, browserPage
from app.scrapers.base import BaseScraper, ScrapeError
from app.services.dedup import stripAccents

logger = logging.getLogger(__name__)

CONSENT_LABELS = ("Aceitar tudo", "Accept all", "Concordo", "I agree")


def buildQuery(jobFilter: JobFilter) -> str:
    parts: list[str] = []
    if jobFilter.keywords:
        parts.append(" ".join(jobFilter.keywords[:4]))
    else:
        parts.append("software developer")
    parts.append("jobs")
    if jobFilter.locationMode == LocationMode.REMOTE_BRAZIL:
        parts.append("remote brazil")
    elif jobFilter.locationMode == LocationMode.REMOTE_WORLDWIDE:
        parts.append("remote")
    elif jobFilter.region:
        parts.append(jobFilter.region)
    return " ".join(parts)


def classifyRemote(location: str) -> bool:
    plain = stripAccents(location.lower())
    return (
        "remoto" in plain
        or "remote" in plain
        or "home office" in plain
        or "anywhere" in plain
    )


def parseRelativeDate(text: str) -> Optional[datetime]:
    if not text:
        return None
    plain = stripAccents(text.lower())
    match = re.search(r"(\d+)\s*(hora|hour|h|dia|day|d|semana|week|w|mes|month|m|ano|year|y)", plain)
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2)
    seconds = 0
    if unit.startswith(("hora", "hour", "h")):
        seconds = amount * 3600
    elif unit.startswith(("dia", "day", "d")):
        seconds = amount * 86400
    elif unit.startswith(("semana", "week", "w")):
        seconds = amount * 86400 * 7
    elif unit.startswith(("mes", "month", "m")):
        seconds = amount * 86400 * 30
    elif unit.startswith(("ano", "year", "y")):
        seconds = amount * 86400 * 365
    return datetime.now(timezone.utc).fromtimestamp(
        datetime.now(timezone.utc).timestamp() - seconds, tz=timezone.utc
    )


class GoogleJobsScraper(BaseScraper):
    sourceId = JobSource.GOOGLE_JOBS
    name = "Google Jobs"
    description = (
        "Widget de empregos do Google (descontinuado em muitas regiões "
        "desde 2023). Disponível pra ativação manual mas sem garantia."
    )
    # Disabled: since 2026-08 Google redirects ibp=htl;jobs to udm=8 and no longer serves the
    # jobs widget to anonymous users (not a bot-detection issue; stealth browsers don't help).
    enabled = False

    async def fetch(self, jobFilter: JobFilter) -> list[Job]:
        try:
            return await self.fetchWithBrowser(jobFilter)
        except PlaywrightUnavailable as exc:
            logger.warning("Google Jobs indisponível: %s", exc)
            return []
        except ScrapeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ScrapeError(self.sourceId, f"Erro ao buscar: {exc}") from exc

    async def fetchWithBrowser(self, jobFilter: JobFilter) -> list[Job]:
        query = buildQuery(jobFilter)
        url = (
            f"https://www.google.com/search?q={quote_plus(query)}"
            "&ibp=htl;jobs&hl=pt-BR&gl=br"
        )

        results: list[Job] = []
        seen: set[str] = set()

        async with browserPage() as page:
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=20000)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Google Jobs: timeout no goto (%s)", exc)
                return []

            for label in CONSENT_LABELS:
                try:
                    button = page.get_by_role("button", name=label)
                    if await button.count() > 0:
                        await button.first.click(timeout=2000)
                        await page.wait_for_load_state("domcontentloaded", timeout=5000)
                        break
                except Exception:  # noqa: BLE001
                    continue

            try:
                await page.wait_for_selector(
                    "div[role='listitem'], li.iFjolb, div.PwjeAc",
                    timeout=8000,
                )
            except Exception:  # noqa: BLE001
                logger.info("Google Jobs: widget não renderizou (captcha?)")
                return []

            # Cards are lazy-loaded on scroll.
            for _ in range(3):
                try:
                    await page.mouse.wheel(0, 2000)
                    await asyncio.sleep(0.5)
                except Exception:  # noqa: BLE001
                    break

            cards = await page.query_selector_all("li.iFjolb, div[role='listitem']")
            for card in cards:
                try:
                    job = await self.parseCard(card)
                except Exception:  # noqa: BLE001
                    job = None
                if not job:
                    continue
                if job.id in seen:
                    continue
                seen.add(job.id)
                results.append(job)
                if len(results) >= jobFilter.limit:
                    break

        return results

    async def parseCard(self, card) -> Optional[Job]:  # noqa: ANN001
        title = ""
        for selector in ("div.BjJfJf", "h2", "[role='heading']"):
            element = await card.query_selector(selector)
            if element:
                title = (await element.inner_text()).strip()
                if title:
                    break
        if not title:
            return None

        company = ""
        location = ""
        metaElements = await card.query_selector_all("div.vNEEBe, div.Qk80Jf, span.vNEEBe")
        if metaElements:
            company = (await metaElements[0].inner_text()).strip() if len(metaElements) >= 1 else ""
            if len(metaElements) >= 2:
                location = (await metaElements[1].inner_text()).strip()

        description = ""
        snippetElement = await card.query_selector("span.HBvzbc")
        if snippetElement:
            description = (await snippetElement.inner_text()).strip()

        postedAt = None
        dateElement = await card.query_selector("span.LL4CDc")
        if dateElement:
            postedAt = parseRelativeDate(await dateElement.inner_text())

        url = ""
        for link in await card.query_selector_all("a[href]"):
            href = (await link.get_attribute("href")) or ""
            if href.startswith("http") and "google.com" not in href:
                url = href
                break
        if not url:
            # Google gives no canonical job URL; title + company keeps the id stable across scrapes.
            slug = re.sub(r"\s+", "-", f"{title}-{company}".lower())[:100]
            url = f"https://www.google.com/search?ibp=htl;jobs#{quote_plus(slug)}"

        return Job(
            id=Job.makeId(self.sourceId, url),
            source=self.sourceId,
            title=title,
            company=company or "Empresa não informada",
            location=location,
            isRemote=classifyRemote(location),
            jobTypes=[JobType.FULL_TIME],
            description=description[:600] if description else f"{title} — {company}",
            url=url,
            tags=[tag for tag in (location,) if tag],
            postedAt=postedAt,
        )
