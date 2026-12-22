from __future__ import annotations

import asyncio
import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from crawlee.errors import HttpClientStatusCodeError

from scripts.crawlee_collection import crawler
from scripts.crawlee_collection.sources import get_source


SOURCE = get_source('cardnav-gateway-details')
DETAIL = SOURCE.url + '/one'
LIST_HTML = ''.join(
    f'<table><tr><td>1</td><td><a href="/llm-gateway/{slug}">{slug}</a>'
    f'<a href="https://{slug}.example">访问</a></td><td>GPT</td><td>卡</td></tr></table>'
    for slug in ('one', 'two', 'three')
)


class _FakeLocator:
    def __init__(self, page, selector):
        self.page = page
        self.selector = selector
        self.first = self

    def locator(self, selector):
        assert self.selector == 'table' and selector == 'tbody tr'
        return _FakeLocator(self.page, 'first-table-rows')

    async def count(self):
        if self.selector == self.page.button_selector:
            return int(not self.page.button_hidden)
        if self.selector == 'first-table-rows':
            return self.page.rows
        assert self.selector == 'table tbody tr', self.selector
        return self.page.rows + self.page.model_rows

    async def is_visible(self):
        return not self.page.button_hidden

    async def is_disabled(self):
        return self.page.disabled

    async def click(self):
        assert not self.page.disabled
        self.page.pending += self.page.page_size
        if self.page.pagination_response:
            self.page.respond(self.page.pagination_response)


class _FakePage:
    def __init__(self, *, rows=20, page_size=20, total=20, detail=False, html='', url=None):
        self.rows, self.page_size, self.total = rows, page_size, total
        self.button_selector = (crawler.DETAIL_LOAD_MORE_SELECTOR if detail else crawler.LIST_LOAD_MORE_SELECTOR)
        self.model_rows = 0
        self.pending = self.wait_calls = 0
        self.button_hidden = rows >= total
        self.disabled = False
        self.html, self.url = html, url
        self.pagination_response = None
        self.respond = lambda response: None
        self.elapsed = timedelta()

    def locator(self, selector):
        return _FakeLocator(self, selector)

    def on(self, event, callback):
        assert event == 'response'
        self.respond = callback

    async def content(self):
        return self.html

    async def wait_for_function(self, expression, *, arg, timeout):
        self.wait_calls += 1
        if self.model_rows:
            assert 'querySelector("table")' in expression and 'querySelectorAll' in expression
        self.elapsed += timedelta(seconds=10)
        previous = self.rows
        self.rows = min(self.total, self.rows + self.pending)
        self.pending = 0
        self.button_hidden = self.rows >= self.total
        if self.rows <= previous:
            raise TimeoutError('no new rows')


class ExpandPaginatedTableTests(unittest.TestCase):
    def _run(self, page, max_rows=1000):
        return asyncio.run(crawler.expand_paginated_table(
            page, page.button_selector, 'table tbody tr', max_rows=max_rows, wait_ms=50,
        ))

    def test_keeps_clicking_after_deferred_rows_arrive(self):
        page = _FakePage(total=86)
        self.assertEqual(self._run(page), 86)
        self.assertEqual(page.wait_calls, 4)
        self.assertTrue(page.button_hidden)

    def test_stops_at_configured_item_cap(self):
        page = _FakePage(total=400)
        self.assertEqual(self._run(page, max_rows=60), 60)
        self.assertFalse(page.button_hidden)

    def test_does_not_stop_on_the_first_empty_200ms_poll(self):
        page = _FakePage(total=40, detail=True)
        self.assertEqual(self._run(page), 40)
        self.assertEqual(page.wait_calls, 1)

    def test_disabled_button_is_not_clicked(self):
        page = _FakePage(total=40)
        page.disabled = True
        self.assertEqual(self._run(page), 20)
        self.assertEqual(page.wait_calls, 0)


class CardNavCrawlerTests(unittest.TestCase):
    def setUp(self):
        self.pages = {SOURCE.url: _FakePage(html=LIST_HTML)}
        self.visits = []
        self.handled = []
        self.options = []
        self.responses = {}
        self.failures = {}
        self.request_urls = {}

    def _collect(self, cap=0):
        test = self

        class FakeCrawler:
            def __init__(self, **options):
                test.options.append(options)
                self.router = SimpleNamespace(default_handler=self.register)
                self.stopped = False
                self.before = self.failed = None

            def register(self, handler):
                self.handler = handler

            def pre_navigation_hook(self, hook):
                self.before = hook

            def failed_request_handler(self, callback):
                self.failed = callback

            def stop(self, reason=''):
                self.stopped = True

            async def run(self, urls):
                for url in urls:
                    if self.stopped:
                        break
                    page = test.pages.get(url, _FakePage(detail=True, html='<h1>OK</h1>'))
                    page.url = page.url or url
                    context = SimpleNamespace(page=page, request=SimpleNamespace(url=test.request_urls.get(url, url)))
                    if self.before:
                        await self.before(context)
                    test.visits.append(url)
                    if url in test.responses:
                        page.respond(test.responses[url])
                    if url in test.failures:
                        # Crawlee may reject a navigation before the business handler runs.
                        if self.failed:
                            await self.failed(context, test.failures[url])
                        continue
                    test.handled.append(url)
                    await self.handler(context)

        with patch('crawlee.crawlers.PlaywrightCrawler', FakeCrawler):
            return asyncio.run(crawler.PlaywrightPageFetcher()._collect_cardnav_pages(SOURCE, cap))

    def test_cardnav_list_failure_is_reported_instead_of_returning_empty_success(self):
        self.failures[SOURCE.url] = TimeoutError('internal')
        with self.assertRaisesRegex(RuntimeError, 'CardNav list capture failed'):
            self._collect()

    def test_first_table_scope_and_five_minute_budget(self):
        page = _FakePage(rows=150, page_size=50, total=650, html=LIST_HTML)
        page.model_rows = 100
        self.pages[SOURCE.url] = page
        html, details = self._collect(cap=650)
        self.assertEqual((html, len(details)), (LIST_HTML, 3))
        self.assertEqual((page.rows, page.wait_calls), (650, 10))
        self.assertGreater(page.elapsed, timedelta(minutes=1))
        self.assertEqual([opts['request_handler_timeout'] for opts in self.options],
                         [timedelta(minutes=5), timedelta(minutes=2)])
        for opts in self.options:
            self.assertFalse(opts['retry_on_blocked'])
            self.assertEqual(opts['max_request_retries'], 0)
            self.assertEqual(opts['concurrency_settings'].max_concurrency, 1)

    def test_site_cap_does_not_truncate_detail_prices(self):
        self.pages[DETAIL] = page = _FakePage(total=60, detail=True, html='prices')
        _, details = self._collect(cap=1)
        self.assertEqual(details, {DETAIL: 'prices'})
        self.assertEqual(page.rows, 60)
        self.assertEqual(self.visits, [SOURCE.url, DETAIL])

    def test_403_before_handler_stops_remaining_requests_without_exposing_error(self):
        self.failures[DETAIL] = HttpClientStatusCodeError('private upstream text', 403)
        with self.assertRaisesRegex(RuntimeError, '403') as raised:
            self._collect()
        self.assertNotIn('private', str(raised.exception))
        self.assertEqual(self.visits, [SOURCE.url, DETAIL])
        self.assertEqual(self.handled, [SOURCE.url])

    def test_main_response_challenge_before_handler_even_after_one_success(self):
        second = SOURCE.url + '/two'
        self.responses[second] = SimpleNamespace(url=second, status=403, headers={'CF-Mitigated': 'challenge'})
        self.failures[second] = TimeoutError()
        with self.assertRaisesRegex(RuntimeError, 'challenge'):
            self._collect()
        self.assertEqual(self.visits, [SOURCE.url, DETAIL, second])
        self.assertEqual(self.handled, [SOURCE.url, DETAIL])

    def test_response_filter_ignores_unrelated_assets_and_checks_mixed_case_header(self):
        self.responses[SOURCE.url] = SimpleNamespace(url='https://assets.example/style.css', status=403, headers={})
        self.responses[DETAIL] = SimpleNamespace(url=DETAIL, status=200, headers={'Cf-Mitigated': 'Challenge'})
        with self.assertRaisesRegex(RuntimeError, 'detail.*challenge'):
            self._collect()
        self.assertEqual(self.visits, [SOURCE.url, DETAIL])

    def test_pagination_200_html_challenge_is_not_transparent_success(self):
        self.pages[SOURCE.url] = page = _FakePage(total=40, html=LIST_HTML)
        page.pagination_response = SimpleNamespace(
            url='https://cardnav.xyz/api/llm-gateway/sites.json?page=2', status=200,
            headers={'content-type': 'text/html; charset=utf-8'}, text=AsyncMock(return_value='<title>Just a moment...</title>'),
        )
        with self.assertRaisesRegex(RuntimeError, 'challenge'):
            self._collect()
        self.assertEqual(self.visits, [SOURCE.url])

    def test_list_pagination_403_stops_before_details(self):
        self.pages[SOURCE.url] = page = _FakePage(total=80, html=LIST_HTML)
        page.pagination_response = SimpleNamespace(url='https://cardnav.xyz/api/llm-gateway/sites.json?page=2',
                                                   status=403, headers={})
        with self.assertRaisesRegex(RuntimeError, '403'):
            self._collect()
        self.assertEqual(self.visits, [SOURCE.url])
        self.assertLessEqual(page.wait_calls, 1)

    def test_200_list_with_turnstile_form_still_collects_details(self):
        html = LIST_HTML + '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit" async=""></script>'
        self.assertFalse(crawler.is_challenge_response(200, {'content-type': 'text/html'}, html))
        self.pages[SOURCE.url] = _FakePage(html=html)
        captured, details = self._collect(cap=1)
        self.assertEqual(captured, html)
        self.assertEqual(list(details), [DETAIL])

    def test_200_challenge_is_not_a_detail_or_list(self):
        for url, html in ((DETAIL, '<title>Just a moment...</title>'),
                          (SOURCE.url, '<script src="/cdn-cgi/challenge-platform/h/g/orchestrate"></script>'),
                          (SOURCE.url, '<script>window._cf_chl_opt = {};</script>'),
                          (SOURCE.url, '<form id="challenge-form"></form>'),
                          (SOURCE.url, '<div class="panel cf-challenge"></div>')):
            with self.subTest(url=url, html=html):
                self.assertTrue(crawler.is_challenge_response(200, {}, html))
                self.visits.clear()
                self.pages[url] = _FakePage(html=html, detail=url == DETAIL)
                with self.assertRaisesRegex(RuntimeError, 'challenge'):
                    self._collect()
                self.assertEqual(self.visits, [SOURCE.url, DETAIL] if url == DETAIL else [SOURCE.url])

    def test_empty_or_failed_details_do_not_count_as_success(self):
        self.failures[DETAIL] = TimeoutError()
        self.pages[SOURCE.url + '/two'] = _FakePage(detail=True, html=' ')
        with self.assertRaisesRegex(RuntimeError, 'no valid'):
            self._collect(cap=2)
        with self.assertLogs(crawler.__name__, level='WARNING') as logs:
            _, details = self._collect()
        self.assertIn('1/3', logs.output[0])
        self.assertEqual(details, {SOURCE.url + '/three': '<h1>OK</h1>'})

    def test_rejects_changed_request_before_navigation(self):
        self.request_urls[DETAIL] = DETAIL + '?private=1'
        with self.assertRaisesRegex(RuntimeError, 'not allowed') as raised:
            self._collect()
        self.assertNotIn('private', str(raised.exception))
        self.assertEqual(self.visits, [SOURCE.url])

    def test_empty_catalog_stops_before_list(self):
        visits = []
        fetcher = crawler.PlaywrightPageFetcher(runner=lambda source: visits.append(source.url) or '<table/>')
        catalog = get_source('priceai-transit-models')
        with self.assertRaisesRegex(RuntimeError, 'catalog'):
            fetcher.fetch_cardnav_captures(catalog, SOURCE, '2026-12-22T00:00:00Z', 1)
        self.assertEqual(visits, [catalog.url])

    def test_rejects_unapproved_navigation_destination(self):
        for target in ('https://merchant.example/', DETAIL + '?private=1', DETAIL + '#x', SOURCE.url + '/two'):
            with self.subTest(target=target):
                self.pages[DETAIL] = _FakePage(detail=True, html='wrong', url=target)
                with self.assertRaisesRegex(RuntimeError, 'not allowed') as raised:
                    self._collect(cap=1)
                self.assertNotIn(target, str(raised.exception))
