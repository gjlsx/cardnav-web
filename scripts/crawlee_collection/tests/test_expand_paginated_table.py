from __future__ import annotations

import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from scripts.crawlee_collection.crawler import PlaywrightPageFetcher, expand_paginated_table
from scripts.crawlee_collection.sources import get_source


class _FakeLocator:
    def __init__(self, page: "_FakePage", selector: str) -> None:
        self._page = page
        self._selector = selector
        self.first = self

    async def count(self) -> int:
        if self._selector == self._page.button_selector:
            return 0 if self._page.button_hidden else 1
        return self._page.rows

    async def is_visible(self) -> bool:
        return self._selector == self._page.button_selector and not self._page.button_hidden

    async def click(self) -> None:
        self._page.pending += self._page.page_size


class _FakePage:
    def __init__(self, *, rows: int, page_size: int, total: int, button_selector: str, row_selector: str) -> None:
        self.rows = rows
        self.page_size = page_size
        self.total = total
        self.button_selector = button_selector
        self.row_selector = row_selector
        self.pending = 0
        self.button_hidden = rows >= total
        self.wait_calls = 0

    def locator(self, selector: str) -> _FakeLocator:
        return _FakeLocator(self, selector)

    async def wait_for_function(self, _expr: str, *, arg: list[object], timeout: int) -> None:
        self.wait_calls += 1
        previous = int(arg[1])
        if self.pending:
            self.rows = min(self.total, self.rows + self.pending)
            self.pending = 0
            self.button_hidden = self.rows >= self.total
        if self.rows <= previous:
            raise TimeoutError("no new rows")


class ExpandPaginatedTableTests(unittest.TestCase):
    def test_cardnav_list_failure_is_reported_instead_of_returning_empty_success(self) -> None:
        class FailedCrawler:
            def __init__(self, **options):
                self.router = SimpleNamespace(default_handler=lambda handler: handler)

            async def run(self, urls):
                # Crawlee returns statistics after exhausting its request retries.
                return None

        with patch('crawlee.crawlers.PlaywrightCrawler', FailedCrawler):
            with self.assertRaisesRegex(RuntimeError, 'CardNav list capture failed'):
                asyncio_run(PlaywrightPageFetcher()._collect_cardnav_pages(
                    get_source('cardnav-gateway-details'), 1000))

    def test_cardnav_list_can_finish_pagination_that_exceeds_default_handler_budget(self) -> None:
        class TimedCrawler:
            def __init__(self, **options):
                self.budget = options.get('request_handler_timeout', timedelta(seconds=60))
                self.router = SimpleNamespace(default_handler=self.register)

            def register(self, handler):
                self.handler = handler
                return handler

            async def run(self, urls):
                page = _FakePage(rows=150, page_size=50, total=650,
                                 button_selector='[data-gateway-load-more="sites"]',
                                 row_selector='table tbody tr')
                page.elapsed = timedelta()
                original_wait = page.wait_for_function

                async def wait(*args, **kwargs):
                    page.elapsed += timedelta(seconds=10)
                    if page.elapsed > self.budget:
                        raise RuntimeError('request handler timed out before all list pages loaded')
                    await original_wait(*args, **kwargs)

                async def content():
                    if page.elapsed > self.budget:
                        raise RuntimeError('request handler timed out before saving the list')
                    return '<html>complete list</html>'

                page.wait_for_function = wait
                page.content = content
                await self.handler(SimpleNamespace(page=page, request=SimpleNamespace(url=urls[0])))

        source = get_source('cardnav-gateway-details')
        with patch('crawlee.crawlers.PlaywrightCrawler', TimedCrawler):
            html, details = asyncio_run(PlaywrightPageFetcher()._collect_cardnav_pages(source, 1000))
        self.assertEqual(html, '<html>complete list</html>')
        self.assertEqual(details, {})

    def test_keeps_clicking_after_deferred_rows_arrive(self) -> None:
        page = _FakePage(
            rows=20,
            page_size=20,
            total=86,
            button_selector='[data-gateway-load-more="sites"]',
            row_selector="table tbody tr",
        )

        count = self._run(page, max_rows=1000)

        self.assertEqual(count, 86)
        self.assertGreaterEqual(page.wait_calls, 4)
        self.assertTrue(page.button_hidden)

    def test_stops_at_configured_item_cap(self) -> None:
        page = _FakePage(
            rows=20,
            page_size=20,
            total=400,
            button_selector='[data-gateway-load-more="sites"]',
            row_selector="table tbody tr",
        )

        count = self._run(page, max_rows=60)

        self.assertEqual(count, 60)
        self.assertFalse(page.button_hidden)

    def test_does_not_stop_on_the_first_empty_200ms_poll(self) -> None:
        page = _FakePage(
            rows=20,
            page_size=20,
            total=40,
            button_selector='[data-gateway-detail-load-more="prices"]',
            row_selector="table tbody tr",
        )

        count = self._run(page, max_rows=1000)

        self.assertEqual(count, 40)
        self.assertEqual(page.wait_calls, 1)

    def _run(self, page: _FakePage, max_rows: int) -> int:
        return asyncio_run(
            expand_paginated_table(
                page,
                page.button_selector,
                page.row_selector,
                max_rows=max_rows,
                wait_ms=50,
            )
        )


def asyncio_run(coro):  # noqa: ANN001, ANN201
    import asyncio

    return asyncio.run(coro)
