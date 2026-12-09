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
MIN_USEFUL_CHARS = 200
# Indeed blocks plain HTTP; its pages need the Scrapling browser, too slow to run per job.
UNSUPPORTED_SOURCES = {JobSource.INDEED, JobSource.GOOGLE_JOBS}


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


async def fetchFullDescription(job: Job) -> str:
    if job.source in UNSUPPORTED_SOURCES:
        return ""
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
