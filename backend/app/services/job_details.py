from __future__ import annotations

import json
import logging
import re

import httpx
from selectolax.parser import HTMLParser

from app.models.job import Job, JobSource
from app.scrapers.base import httpClient
from app.services.quick_score import plainText

logger = logging.getLogger("jobfinder.jobDetails")

LINKEDIN_POSTING_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{jobId}"
# The desktop viewjob page asks for login; the mobile one still serves the JobPosting JSON-LD.
INDEED_MOBILE_URL = "https://br.indeed.com/m/viewjob?jk={jobKey}"
INDEED_EMBEDDED = re.compile(r'"sanitizedJobDescription":"((?:[^"\\]|\\.)*)"')
# Indeed randomly answers with a login wall; a retry in the same session usually gets the job.
INDEED_ATTEMPTS = 3
MIN_USEFUL_CHARS = 200
UNSUPPORTED_SOURCES = {JobSource.GOOGLE_JOBS}


def isThin(job: Job) -> bool:
    text = plainText(job.description)
    return len(text) < MIN_USEFUL_CHARS or text.lower().startswith(job.title.lower()[:30])


def jsonLdDescription(page: HTMLParser) -> str:
    for script in page.css('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.text())
        except ValueError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data])
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "JobPosting" and item.get("description"):
                return item["description"]
    return ""


def linkedInMarkup(page: HTMLParser) -> str:
    node = page.css_first("div.show-more-less-html__markup")
    return (node.html or "") if node else ""


async def fetchPage(client: httpx.AsyncClient, url: str) -> HTMLParser | None:
    try:
        response = await client.get(url)
    except httpx.HTTPError as error:
        logger.info("detail fetch failed for %s: %s", url, error)
        return None
    if response.status_code != 200:
        logger.info("detail fetch %s returned %s", url, response.status_code)
        return None
    return HTMLParser(response.text)


def indeedEmbeddedDescription(html: str) -> str:
    match = INDEED_EMBEDDED.search(html)
    if not match:
        return ""
    try:
        return json.loads(f'"{match.group(1)}"')
    except ValueError:
        return ""


async def fetchIndeedDescription(job: Job) -> str:
    match = re.search(r"jk=([0-9a-f]+)", str(job.url))
    if not match:
        return ""
    from scrapling.fetchers import AsyncStealthySession

    url = INDEED_MOBILE_URL.format(jobKey=match.group(1))
    try:
        async with AsyncStealthySession(headless=True, max_pages=1) as session:
            for _ in range(INDEED_ATTEMPTS):
                response = await session.fetch(
                    url, network_idle=True, timeout=30000, block_ads=True, disable_resources=True
                )
                html = response.html_content
                description = jsonLdDescription(HTMLParser(html)) or indeedEmbeddedDescription(html)
                if description:
                    return description
    except Exception as error:  # noqa: BLE001
        logger.info("indeed detail fetch failed for %s: %s", job.url, error)
    return ""


async def fetchFullDescription(job: Job) -> str:
    if job.source in UNSUPPORTED_SOURCES:
        return ""
    if job.source == JobSource.INDEED:
        return await fetchIndeedDescription(job)
    async with httpClient() as client:
        if job.source == JobSource.LINKEDIN:
            match = re.search(r"(\d{6,})/?$", str(job.url).split("?")[0])
            if match:
                page = await fetchPage(client, LINKEDIN_POSTING_URL.format(jobId=match.group(1)))
                if page and (markup := linkedInMarkup(page)):
                    return markup
        page = await fetchPage(client, str(job.url))
        if not page:
            return ""
        return jsonLdDescription(page) or linkedInMarkup(page)


async def enrichDescription(job: Job) -> bool:
    """Replaces a title-only description with the full text from the job page. Returns True if it changed."""
    if not isThin(job):
        return False
    description = await fetchFullDescription(job)
    if len(plainText(description)) < MIN_USEFUL_CHARS:
        return False
    job.description = plainText(description)
    job.descriptionHtml = description
    return True
