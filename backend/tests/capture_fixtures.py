"""Refreshes tests/fixtures with live pages. Run when a source changed on purpose:
.venv/Scripts/python.exe -m tests.capture_fixtures [source ...]"""
from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path

from app.models.job import JobFilter
from app.scrapers import arbeitnow, gupy, indeed, linkedin, remotive, trampos, weworkremotely
from app.scrapers.base import httpClient
from app.scrapers.infojobs import InfoJobsScraper
from app.scrapers.vagas_com import VagasComScraper

FIXTURES = Path(__file__).parent / "fixtures"
MAX_JSON_ITEMS = 15
NOISE = re.compile(r"<(script|style|svg)\b(?![^>]*(__NEXT_DATA__|ld\+json))[^>]*>.*?</\1>", re.S | re.I)
SAMPLE_FILTER = JobFilter(keywords=["desenvolvedor"])

HTTP_SOURCES: dict[str, tuple[str, str, dict]] = {
    "gupy": ("html", gupy.buildSearchUrl("desenvolvedor", SAMPLE_FILTER, 1), {}),
    "vagas_com": ("html", VagasComScraper().buildUrl(SAMPLE_FILTER, "analista"), {}),
    "infojobs": ("html", InfoJobsScraper().buildUrl(SAMPLE_FILTER, "desenvolvedor"), {}),
    "trampos": ("json", f"{trampos.API_URL}?tr=analista&page=1", {"Accept": "application/json"}),
    "linkedin": (
        "html",
        f"{linkedin.GUEST_URL}?keywords=desenvolvedor&location=Brasil&start=0",
        {"Referer": "https://www.linkedin.com/jobs/search/"},
    ),
    "remotive": ("json", f"{remotive.API_URL}?limit=30&search=developer", {}),
    "arbeitnow": ("json", f"{arbeitnow.API_URL}?page=1", {"Accept": "application/json"}),
    "weworkremotely": ("xml", f"{weworkremotely.BASE_FEED}/{weworkremotely.DEFAULT_CATEGORIES[0]}.rss", {}),
}


async def captureHttp(name: str) -> None:
    extension, url, headers = HTTP_SOURCES[name]
    async with httpClient(headers=headers) as client:
        response = await client.get(url)
    response.raise_for_status()
    body = shrink(response.text, extension)
    (FIXTURES / f"{name}.{extension}").write_text(body, encoding="utf-8")
    print(f"{name}: {len(body)} chars from {url}")


def shrink(body: str, extension: str) -> str:
    if extension == "html":
        return NOISE.sub("", body)
    if extension == "json":
        payload = json.loads(body)
        for key in ("data", "jobs", "opportunities"):
            if isinstance(payload.get(key), list):
                payload[key] = payload[key][:MAX_JSON_ITEMS]
        return json.dumps(payload, ensure_ascii=False, indent=1)
    return body


async def captureIndeed() -> None:
    from scrapling.fetchers import AsyncStealthySession

    url = f"{indeed.BASE_URL}/jobs?q=desenvolvedor&l=Brasil"
    async with AsyncStealthySession(headless=True, max_pages=1) as session:
        response = await session.fetch(url, network_idle=True, timeout=25000, block_ads=True, disable_resources=True)
    html = shrink(response.html_content, "html")
    (FIXTURES / "indeed.html").write_text(html, encoding="utf-8")
    print(f"indeed: {len(html)} chars, status {response.status}")


async def main(names: list[str]) -> None:
    FIXTURES.mkdir(exist_ok=True)
    for name in names or [*HTTP_SOURCES, "indeed"]:
        try:
            await (captureIndeed() if name == "indeed" else captureHttp(name))
        except Exception as error:  # noqa: BLE001
            print(f"{name}: FAILED {type(error).__name__}: {error}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
