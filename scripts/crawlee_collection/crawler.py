"""Serial PlaywrightCrawler adapter for approved entries and one-level details."""
from __future__ import annotations

import asyncio
import logging
import re
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

from .gateway import (
    CARDNAV_ORIGIN, build_cardnav_captures, discover_gateway_listings, is_allowed_cardnav_detail_url,
    parse_priceai_standard_models,
)
from .parser import (
    build_priceai_subscription_captures, build_priceai_transit_captures,
    discover_priceai_product_detail_urls, discover_priceai_transit_detail_urls,
)
from .sources import (
    MAX_CONCURRENCY, BrowserSource, is_allowed_priceai_product_detail_url,
    is_allowed_priceai_transit_detail_url, require_allowed_source,
)

LIST_LOAD_MORE_SELECTOR = '[data-gateway-load-more="sites"]'
LIST_ROW_SELECTOR = "tbody tr"
DETAIL_LOAD_MORE_SELECTOR = '[data-gateway-detail-load-more="prices"]'
DETAIL_ROW_SELECTOR = "table tbody tr"
EXPAND_WAIT_MS = 15_000
# Ordinary CardNav forms also load Turnstile from challenges.cloudflare.com.
_CHALLENGE_HTML = re.compile(
    r"<title\b[^>]*>\s*Just a moment\b|/cdn-cgi/challenge-platform/|\bwindow\._cf_chl_opt\b"
    r"""|\sid\s*=\s*["'](?:challenge-form|cf-challenge)["']"""
    r"""|\sclass\s*=\s*["'](?:[^"']*\s)?cf-challenge(?=[\s"'])""",
    re.I,
)


def is_challenge_response(status: int | None, headers: Mapping[str, str] | None, html: str) -> bool:
    return (
        status == 403
        or any(key.lower() == "cf-mitigated" and value.strip().lower() == "challenge"
               for key, value in (headers or {}).items())
        or _CHALLENGE_HTML.search(html) is not None
    )


async def _guard_navigation(context, current: str, stop: Callable[[str], None], observe: Callable) -> None:
    """Allow one literal main-document URL, including before Crawlee's router runs."""
    page = context.page
    rejected = "Navigation URL is not allowed"

    def response_received(response) -> None:
        if response.url == current and 300 <= response.status < 400:
            stop(rejected)
        else:
            observe(response)

    page.on("response", response_received)
    if not hasattr(page, "route"):
        return

    async def check_request(route) -> None:
        request = route.request
        if request.is_navigation_request() and request.frame == page.main_frame and request.url != current:
            stop(rejected)
            await route.abort("blockedbyclient")
        else:
            await route.fallback()

    await page.route("**/*", check_request)

    # Playwright routes only the first request of an HTTP redirect chain. Pause
    # Chromium's document response before it can issue a request to Location.
    session = await page.context.new_cdp_session(page)
    main_frame = (await session.send("Page.getFrameTree"))["frameTree"]["frame"]["id"]

    async def check_response(event) -> None:
        request_id = event["requestId"]
        if event["frameId"] == main_frame and 300 <= event.get("responseStatusCode", 0) < 400:
            stop(rejected)
            await session.send("Fetch.failRequest", {"requestId": request_id, "errorReason": "BlockedByClient"})
        else:
            await session.send("Fetch.continueRequest", {"requestId": request_id})

    session.on("Fetch.requestPaused", check_response)
    await session.send("Fetch.enable", {"patterns": [{"resourceType": "Document", "requestStage": "Response"}]})

    async def cleanup() -> None:
        if not page.is_closed():
            page.remove_listener("response", response_received)
            await page.unroute("**/*", check_request)
            await session.detach()

    context.register_deferred_cleanup(cleanup)


async def expand_paginated_table(
    page: Any,
    button_selector: str,
    row_selector: str,
    *,
    max_rows: int,
    max_rounds: int = 200,
    wait_ms: int = EXPAND_WAIT_MS,
    should_stop: Callable[[], bool] = lambda: False,
) -> int:
    """Wait for growth in the same table we counted, never in the sibling model table."""
    first_table = row_selector == LIST_ROW_SELECTOR
    root = page.locator("table").first if first_table else page
    rows = root.locator(row_selector)
    scope = 'document.querySelector("table")' if first_table else 'document'
    count = await rows.count()
    for _ in range(max(1, max_rounds)):
        if should_stop() or (max_rows > 0 and count >= max_rows):
            return count
        button = page.locator(button_selector)
        if await button.count() == 0 or not await button.first.is_visible() or await button.first.is_disabled():
            return count
        before = count
        await button.first.click()
        if should_stop():
            return count
        try:
            await page.wait_for_function(
                f"([selector, previous]) => {scope}?.querySelectorAll(selector).length > previous",
                arg=[row_selector, before],
                timeout=wait_ms,
            )
        except Exception:
            count = await rows.count()
            if count <= before:
                return count
        count = await rows.count()
    return count


class PlaywrightPageFetcher:
    """Fetch a single approved page through Crawlee Playwright with concurrency 1."""

    max_concurrency = MAX_CONCURRENCY

    def __init__(self, runner: Callable[[BrowserSource], str] | None = None) -> None:
        if MAX_CONCURRENCY != 1:
            raise ValueError("browser max_concurrency must stay 1")
        self._runner = runner

    def fetch_html(self, source: BrowserSource) -> str:
        require_allowed_source(source.source_id, source.url)
        if self._runner is not None:
            return self._runner(source)
        return asyncio.run(self._playwright_fetch(source))

    def fetch_cardnav_captures(
        self,
        model_source: BrowserSource,
        list_source: BrowserSource,
        observed_at: str,
        max_items_per_run: int,
    ):
        """Collect the approved model catalog, CardNav list, and one-level detail pages serially."""
        require_allowed_source("cardnav-gateway-details", list_source.url)
        require_allowed_source("priceai-transit-models", model_source.url)
        model_html = self.fetch_html(model_source)
        if is_challenge_response(None, None, model_html) or not parse_priceai_standard_models(model_html):
            raise RuntimeError("PriceAI standard model catalog is empty or blocked")
        if self._runner is not None:
            list_html = self._runner(list_source)
            if is_challenge_response(None, None, list_html):
                raise RuntimeError("CardNav list blocked by upstream challenge")
            listings = discover_gateway_listings(list_html)
            if max_items_per_run > 0:
                listings = listings[:max_items_per_run]
            detail_pages = {}
            for listing in listings:
                html = self._runner(replace(list_source, url=listing.detail_url))
                if is_challenge_response(None, None, html):
                    raise RuntimeError("CardNav detail blocked by upstream challenge")
                detail_pages[listing.detail_url] = html
        else:
            list_html, detail_pages = asyncio.run(self._collect_cardnav_pages(list_source, max_items_per_run))
        return build_cardnav_captures(model_source, model_html, list_source, list_html, detail_pages, observed_at=observed_at)

    def fetch_priceai_transit_captures(
        self, model_source: BrowserSource, list_source: BrowserSource, observed_at: str, max_items_per_run: int,
    ):
        require_allowed_source("priceai-transit-models", model_source.url)
        require_allowed_source("priceai-transit-api", list_source.url)
        model_html = self.fetch_html(model_source)
        if is_challenge_response(None, None, model_html) or not parse_priceai_standard_models(model_html):
            raise RuntimeError("PriceAI standard model catalog is empty or blocked")
        html = self.fetch_html(list_source)
        pages = self._priceai_details(list_source, html, discover_priceai_transit_detail_urls,
                                      is_allowed_priceai_transit_detail_url)
        return build_priceai_transit_captures(
            model_source, model_html, list_source, html, pages, observed_at=observed_at, max_items_per_run=max_items_per_run,
        )

    def fetch_priceai_subscription_captures(
        self, source: BrowserSource, observed_at: str, max_items_per_run: int,
    ):
        require_allowed_source("priceai-card-subscriptions", source.url)
        html = self.fetch_html(source)
        pages = self._priceai_details(source, html, discover_priceai_product_detail_urls,
                                      is_allowed_priceai_product_detail_url)
        return build_priceai_subscription_captures(
            source, html, pages, observed_at=observed_at, max_items_per_run=max_items_per_run,
        )

    def _priceai_details(
        self, source: BrowserSource, html: str, discover: Callable[[str], list[str]], allowed: Callable[[str], bool],
    ) -> dict[str, str]:
        if is_challenge_response(None, None, html):
            raise RuntimeError("PriceAI list blocked by upstream challenge")
        urls = discover(html)
        if not urls:
            raise RuntimeError("PriceAI list has no approved details")
        if not all(allowed(url) for url in urls):
            raise ValueError("PriceAI detail URL is not allowed")
        if self._runner is None:
            return asyncio.run(self._playwright_pages(urls))
        pages = {}
        for url in urls:
            body = self._runner(replace(source, url=url))
            if is_challenge_response(None, None, body):
                raise RuntimeError("PriceAI detail blocked by upstream challenge")
            pages[url] = body
        return pages

    async def _playwright_fetch(self, source: BrowserSource) -> str:
        pages = await self._playwright_pages([source.url], body_text=source.page_type == "hvoyai_transit_reference_json")
        if source.url not in pages:
            raise RuntimeError(f"Capture failed for {source.source_id}")
        return pages[source.url]

    async def _playwright_pages(self, urls: list[str], *, body_text: bool = False) -> dict[str, str]:
        """Run each prevalidated URL as an independent, serial navigation."""
        from crawlee import ConcurrencySettings
        from crawlee.configuration import Configuration
        from crawlee.crawlers import PlaywrightCrawler, PlaywrightCrawlingContext

        allowed = set(urls)
        pages: dict[str, str] = {}
        failure = ""
        with tempfile.TemporaryDirectory(prefix="crawlee-priceai-") as storage:
            crawler = PlaywrightCrawler(
                max_requests_per_crawl=len(urls), max_crawl_depth=0,
                retry_on_blocked=False, max_request_retries=0, max_session_rotations=0,
                navigation_timeout=timedelta(minutes=2), request_handler_timeout=timedelta(minutes=2),
                concurrency_settings=ConcurrencySettings(min_concurrency=1, max_concurrency=1, desired_concurrency=1),
                configuration=Configuration(storage_dir=storage),
                headless=True,
            )

            def stop(reason: str) -> None:
                nonlocal failure
                if not failure:
                    failure = reason
                    crawler.stop(reason)

            @crawler.pre_navigation_hook
            async def before_navigation(context) -> None:
                current = str(context.request.url)
                if failure or current not in allowed:
                    stop("Request URL is not allowed")
                    raise RuntimeError(failure)

                # Crawlee can reject the main response before calling the router.
                def observe(response) -> None:
                    if response.url == current and is_challenge_response(response.status, response.headers, ""):
                        stop("Upstream HTTP 403" if response.status == 403 else "Upstream challenge")

                await _guard_navigation(context, current, stop, observe)

            @crawler.failed_request_handler
            async def failed_request(context, error: Exception) -> None:
                if getattr(error, "status_code", None) == 403:
                    stop("Upstream HTTP 403")

            @crawler.router.default_handler
            async def handler(context: PlaywrightCrawlingContext) -> None:
                current = str(context.request.url)
                page = context.page
                if failure:
                    return
                if current not in allowed or page.url != current:
                    stop("Navigation URL is not allowed")
                    return
                html = await page.locator("body").inner_text() if body_text else await page.content()
                if page.url != current:
                    stop("Navigation URL is not allowed")
                elif is_challenge_response(None, None, html):
                    stop("Upstream challenge")
                else:
                    pages[current] = html

            await crawler.run(urls)
        if failure:
            raise RuntimeError(failure)
        return pages

    async def _collect_cardnav_pages(self, source: BrowserSource, max_items_per_run: int) -> tuple[str, dict[str, str]]:
        """Use Crawlee Playwright for the list and only its directly rendered detail links."""
        from crawlee import ConcurrencySettings
        from crawlee.configuration import Configuration
        from crawlee.crawlers import PlaywrightCrawler, PlaywrightCrawlingContext

        require_allowed_source("cardnav-gateway-details", source.url)

        async def collect(urls: list[str], *, detail: bool) -> dict[str, str]:
            phase = "detail" if detail else "list"
            pages: dict[str, str] = {}
            allowed = set(urls)
            pagination_html = []
            failure = ""
            crawler = PlaywrightCrawler(
                max_requests_per_crawl=len(urls), max_crawl_depth=0,
                retry_on_blocked=False, max_request_retries=0, max_session_rotations=0,
                request_handler_timeout=timedelta(minutes=2 if detail else 5),
                concurrency_settings=ConcurrencySettings(min_concurrency=1, max_concurrency=1, desired_concurrency=1),
                configuration=Configuration(storage_dir=str(Path(storage) / phase)),
                headless=True,
            )

            def stop(reason: str) -> None:
                nonlocal failure
                if not failure:
                    failure = f"CardNav {phase} {reason}"
                    crawler.stop(failure)

            @crawler.pre_navigation_hook
            async def before_navigation(context) -> None:
                current = str(context.request.url)
                if failure or current not in allowed or (detail and not is_allowed_cardnav_detail_url(current)):
                    stop("URL is not allowed")
                    raise RuntimeError(failure)

                # Crawlee can reject a 403 before the router sees the page. Only listen
                # to the navigation and CardNav's own pagination, not third-party assets.
                pagination_html.clear()

                def observe(response) -> None:
                    pagination = response.url.startswith(f"{CARDNAV_ORIGIN}/api/llm-gateway/")
                    if response.url != current and not pagination:
                        return
                    if is_challenge_response(None, response.headers, ""):
                        status = " (HTTP 403)" if response.status == 403 else ""
                        stop(f"blocked by upstream challenge{status}")
                    elif response.status == 403:
                        stop("blocked by upstream HTTP 403")
                    elif pagination and ".json" in response.url and "text/html" in response.headers.get("content-type", "").lower():
                        # A 200 interstitial returned instead of JSON never reaches the DOM.
                        pagination_html.append(response)

                await _guard_navigation(context, current, stop, observe)

            @crawler.failed_request_handler
            async def failed_request(context, error: Exception) -> None:
                if getattr(error, "status_code", None) == 403:
                    stop("blocked by upstream HTTP 403")

            @crawler.router.default_handler
            async def handler(context: PlaywrightCrawlingContext) -> None:
                current = str(context.request.url)
                page = context.page
                if page.url != current:
                    stop("navigation URL is not allowed")
                    return
                if failure or is_challenge_response(None, None, await page.content()):
                    stop("blocked by upstream challenge")
                    return
                await expand_paginated_table(
                    page, DETAIL_LOAD_MORE_SELECTOR if detail else LIST_LOAD_MORE_SELECTOR,
                    DETAIL_ROW_SELECTOR if detail else LIST_ROW_SELECTOR,
                    max_rows=0 if detail else max_items_per_run, should_stop=lambda: bool(failure or pagination_html),
                )
                for response in pagination_html:
                    if is_challenge_response(response.status, response.headers, await response.text()):
                        stop("pagination blocked by upstream challenge")
                    else:
                        stop("pagination failed: expected JSON, received HTML")
                if failure:
                    return
                html = await page.content()
                if page.url != current:
                    stop("navigation URL is not allowed")
                elif is_challenge_response(None, None, html):
                    stop("blocked by upstream challenge")
                elif html.strip():
                    pages[current] = html

            await crawler.run(urls)
            if failure:
                raise RuntimeError(failure)
            return pages

        with tempfile.TemporaryDirectory(prefix="crawlee-cardnav-") as storage:
            list_html = (await collect([source.url], detail=False)).get(source.url, "")
            listings = discover_gateway_listings(list_html)
            if not listings:
                raise RuntimeError("CardNav list capture failed: no gateway listings")
            if max_items_per_run > 0:
                listings = listings[:max_items_per_run]
            details = await collect([listing.detail_url for listing in listings], detail=True)
        if not details:
            raise RuntimeError(f"CardNav: no valid details captured (0/{len(listings)})")
        if len(details) < len(listings):
            logging.getLogger(__name__).warning("CardNav captured %d/%d details", len(details), len(listings))
        return list_html, details
