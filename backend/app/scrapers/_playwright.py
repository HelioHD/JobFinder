from __future__ import annotations

import contextlib
from typing import AsyncIterator

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Safari/537.36"
)

BLOCKED_RESOURCES = {"image", "media", "font"}


class PlaywrightUnavailable(RuntimeError):
    pass


@contextlib.asynccontextmanager
async def browserPage(*, locale: str = "pt-BR") -> AsyncIterator:
    # A fresh browser per scrape: Playwright is memory-hungry and scrapes run one at a time.
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise PlaywrightUnavailable(
            "Playwright não está instalado (pip install playwright + playwright install chromium)."
        ) from exc

    playwright = None
    browser = None
    context = None
    try:
        playwright = await async_playwright().start()
        try:
            browser = await playwright.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )
        except Exception as exc:  # noqa: BLE001
            raise PlaywrightUnavailable(
                f"Chromium falhou ao iniciar (rode `python -m playwright install chromium`): {exc}"
            ) from exc
        context = await browser.new_context(
            user_agent=DEFAULT_UA,
            locale=locale,
            viewport={"width": 1366, "height": 900},
            extra_http_headers={
                "Accept-Language": f"{locale},pt;q=0.9,en;q=0.8",
            },
        )
        # Hides navigator.webdriver, the most common bot-detection signal.
        await context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', { get: () => undefined });"
        )
        page = await context.new_page()
        await page.route(
            "**/*",
            lambda route: route.abort()
            if route.request.resource_type in BLOCKED_RESOURCES
            else route.continue_(),
        )
        yield page
    finally:
        if context is not None:
            with contextlib.suppress(Exception):
                await context.close()
        if browser is not None:
            with contextlib.suppress(Exception):
                await browser.close()
        if playwright is not None:
            with contextlib.suppress(Exception):
                await playwright.stop()
