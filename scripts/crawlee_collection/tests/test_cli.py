from __future__ import annotations

import asyncio
import json
import unittest
from dataclasses import replace
from datetime import timedelta
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from crawlee.errors import HttpClientStatusCodeError

from scripts.collection.collection_lib.contracts import RecordKind
from scripts.collection.collection_lib.pipeline import SourceCapture
from scripts.crawlee_collection.catch_config import configured_sources
from scripts.crawlee_collection.crawler import PlaywrightPageFetcher
from scripts.crawlee_collection.sources import MAX_CONCURRENCY, get_source, list_sources
from scripts.crawlee_collection.worker import MergeImportWorker


SHOP_HTML = """
<article data-collection-card="shop">
  <a href="https://cc-cat.example/products/gemini-pro"><span>cc-cat</span></a>
  <h3>Gemini Pro 月卡</h3><span>¥29.90</span><span>有货</span>
</article>
"""

HVOYAI_JSON = '{"updatedDate":"2026-08-30","sites":[{"rank":1,"name":"Reference API","url":"https://www.hvoyai.com/sites/reference-api/","modelCount":1,"models":["OpenAI"]}]}'


class _Fetcher:
    def __init__(self) -> None:
        self.urls: list[str] = []
        self.max_concurrency = MAX_CONCURRENCY
        self.priceai_calls = []

    def fetch_html(self, source) -> str:
        from scripts.crawlee_collection.sources import require_allowed_source

        require_allowed_source(source.source_id, source.url)
        self.urls.append(source.url)
        if source.page_type in {"card_subscriptions", "transit_api"}:
            raise AssertionError("list-only path is not allowed")
        if source.page_type == "hvoyai_transit_reference_json":
            return HVOYAI_JSON
        return "<html></html>"

    def fetch_priceai_subscription_captures(self, source, observed_at, max_items_per_run):
        self.urls.append(source.url)
        self.priceai_calls.append((source.source_id, max_items_per_run))
        return [SourceCapture({"id": source.source_id}, SHOP_HTML, [], "text/html", source.record_kind)]

    def fetch_priceai_transit_captures(self, model_source, source, observed_at, max_items_per_run):
        self.urls.extend([model_source.url, source.url])
        self.priceai_calls.append((source.source_id, max_items_per_run))
        return [SourceCapture({"id": source.source_id}, "transit", [], "text/html", source.record_kind)]

    def fetch_cardnav_captures(self, model_source, list_source, observed_at: str, max_items_per_run: int):
        self.urls.extend([model_source.url, list_source.url])
        return [
            SourceCapture(
                source={"id": list_source.source_id, "public_url": list_source.url},
                body="<html></html>",
                rows=[{"normalized_site": "linkai.shop", "site_name": "LinkAi", "observed_at": observed_at}],
                content_type="text/html",
                kind=RecordKind.GATEWAY_SITE,
            )
        ]


class _Store:
    def __init__(self) -> None:
        self.persisted: list[object] = []
        self.merged: list[str] = []
        self.closed = 0

    def persist_captures(self, captures, trigger: str = "manual"):
        self.persisted.append((trigger, [capture.source["id"] for capture in captures]))
        return {"batch_id": "batch-1", "stats": {"raw_records": len(captures)}, "error": None}

    def list_raw_batches(self):
        return [{"batch_id": "batch-1", "status": "raw_completed", "raw_count": 1}]

    def ready_batch_ids(self) -> list[str]:
        return ["batch-1"]

    def merge_batch(self, batch_id: str):
        self.merged.append(batch_id)
        return {"batch_id": batch_id, "runtime_writes": 1}

    def close_if_idle(self) -> bool:
        self.closed += 1
        return False


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        MergeImportWorker.reset()
        self.fetcher = _Fetcher()
        self.store = _Store()
        self.services = {"fetcher": self.fetcher, "store": self.store}

    def tearDown(self) -> None:
        MergeImportWorker.reset()

    def _run(self, argv: list[str]) -> tuple[int, dict]:
        from scripts.crawlee_collection.cli import main

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            code = main(argv, services=self.services)
        payload = json.loads(stdout.getvalue() or "{}")
        return code, payload

    def test_check_config_lists_only_allowlisted_sources_and_concurrency(self) -> None:
        code, payload = self._run(["check-config"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["max_concurrency"], 1)
        self.assertEqual([item["source_id"] for item in payload["sources"]], [source.source_id for source in list_sources()])
        self.assertEqual(payload["errors"], [])

    def test_collect_all_uses_playwright_fetcher_and_persists_one_raw_batch(self) -> None:
        code, payload = self._run(["collect", "--all"])
        configured = configured_sources()
        self.assertEqual(code, 0)
        expected_urls = []
        for source in configured:
            if source.page_type in {"transit_api", "cardnav_gateway_details"}:
                expected_urls.append("https://priceai.cc/api-transit/models")
            expected_urls.append(source.url)
        self.assertEqual(self.fetcher.urls, expected_urls)
        self.assertEqual(self.store.persisted, [("manual", [source.source_id for source in configured])])
        self.assertEqual(payload["batch_id"], "batch-1")
        self.assertEqual(self.fetcher.max_concurrency, 1)

    def test_priceai_dispatches_detail_fetchers_with_configured_cap_and_catalog(self):
        for source_id, cap in (("priceai-transit-api", 0), ("priceai-card-subscriptions", 1)):
            with patch("scripts.crawlee_collection.cli.load_catch_config", return_value={"collect": {"max_items_per_run": cap}}):
                code, payload = self._run(["collect", "--source", source_id])
            self.assertEqual((code, payload["failures"]), (0, []))
            self.assertEqual(self.fetcher.priceai_calls[-1], (source_id, cap))
        self.assertEqual(self.fetcher.urls, ["https://priceai.cc/api-transit/models",
                                             "https://priceai.cc/api-transit", "https://priceai.cc/channels"])

    def test_priceai_detail_failure_does_not_persist_list_only_batch(self):
        with patch.object(self.fetcher, "fetch_priceai_subscription_captures", side_effect=RuntimeError("no valid offers")):
            code, payload = self._run(["collect", "--source", "priceai-card-subscriptions"])
        self.assertEqual(code, 1)
        self.assertEqual(payload["failures"], [{"source_id": "priceai-card-subscriptions", "error": "no valid offers"}])
        self.assertEqual(self.store.persisted, [])

    def test_collect_rejects_unknown_source_and_has_no_url_flag(self) -> None:
        from scripts.crawlee_collection.cli import build_parser

        with self.assertRaises(SystemExit):
            build_parser().parse_args(["collect", "--url", "https://merchant.example/item"])
        code, payload = self._run(["collect", "--source", "not-a-source"])
        self.assertEqual(code, 2)
        self.assertIn("unknown source", payload["error"])
        self.assertEqual(self.store.persisted, [])

    def test_collect_cardnav_gateway_runs_its_priceai_catalog_dependency(self) -> None:
        code, payload = self._run(["collect", "--source", "cardnav-gateway-details"])

        self.assertEqual(code, 0)
        self.assertEqual(self.fetcher.urls, ["https://priceai.cc/api-transit/models", "https://cardnav.xyz/llm-gateway"])
        self.assertEqual(self.store.persisted, [("manual", ["cardnav-gateway-details"])])
        self.assertEqual(payload["batch_id"], "batch-1")

    def test_merge_once_and_worker_once_are_explicit_and_serial(self) -> None:
        collect_code, _ = self._run(["collect", "--source", "priceai-card-subscriptions"])
        merge_code, merge_payload = self._run(["merge-once", "--batch", "batch-1"])
        worker_code, worker_payload = self._run(["worker", "--once"])
        self.assertEqual((collect_code, merge_code, worker_code), (0, 0, 0))
        self.assertEqual(self.store.merged, ["batch-1", "batch-1"])
        self.assertEqual(merge_payload["runtime_writes"], 1)
        self.assertEqual(worker_payload["results"][0]["batch_id"], "batch-1")
        self.assertIsNone(MergeImportWorker._running)

    def test_playwright_fetcher_rejects_non_allowlisted_url(self) -> None:
        fetcher = PlaywrightPageFetcher(runner=lambda source: "<html></html>")
        self.assertEqual(fetcher.max_concurrency, 1)
        source = get_source("priceai-card-subscriptions")
        broken = type(source)(**{**source.__dict__, "url": "https://merchant.example/item"})
        with self.assertRaisesRegex(ValueError, "not allowed"):
            fetcher.fetch_html(broken)


class OfflineNavigationTests(unittest.TestCase):
    """Use real Chromium: Playwright route callbacks do not see every redirect hop."""

    def test_redirect_cannot_reach_a_foreign_document_or_continue_the_batch(self):
        asyncio.run(self._redirect_matrix())

    async def _redirect_matrix(self):
        from playwright.async_api import Error, async_playwright

        foreign = "https://fixture.invalid/outside"
        cardnav = get_source("cardnav-gateway-details")
        listing = "<table>" + "".join(
            f'<tr><td>1</td><td><a href="/llm-gateway/{key}">{key}</a>'
            f'<a href="https://{key}.example">访问</a></td><td>GPT</td><td>卡</td></tr>'
            for key in ("one", "two")
        ) + "</table>"

        class OfflineCrawler:
            def __init__(self, **options):
                self.router = SimpleNamespace(default_handler=lambda handler: setattr(self, "handler", handler))
                self.stopped = False

            def pre_navigation_hook(self, hook):
                self.before = hook

            def failed_request_handler(self, hook):
                self.failed = hook

            def stop(self, reason):
                self.stopped = True

            async def run(self, urls):
                for url in urls:
                    if self.stopped:
                        break
                    page = await browser.new_page(offline=True, service_workers="block")
                    cleanup = []
                    context = SimpleNamespace(request=SimpleNamespace(url=url), page=page,
                                              register_deferred_cleanup=cleanup.append)
                    try:
                        await page.context.route("**/*", serve)
                        session = await page.context.new_cdp_session(page)
                        await session.send("Network.enable")
                        def record(event):
                            if event["type"] == "Document":
                                requests.append(event["request"]["url"])

                        session.on("Network.requestWillBeSent", record)
                        # A second interceptor simulates the destination even when
                        # Playwright skips route() on a browser-followed redirect.
                        async def destination(event):
                            params = {"requestId": event["requestId"], "responseCode": outcome}
                            if outcome == 302:
                                params["responseHeaders"] = [{"name": "Location", "value": first}]
                            await session.send("Fetch.fulfillRequest", params)

                        session.on("Fetch.requestPaused", destination)
                        await session.send("Fetch.enable", {"patterns": [{"urlPattern": foreign}]})
                        await self.before(context)
                        try:
                            response = await page.goto(url, timeout=5000)
                        except Error as exc:
                            await self.failed(context, exc)
                            continue
                        if response and response.status >= 400:
                            await self.failed(context, HttpClientStatusCodeError("fixture", response.status))
                        else:
                            await self.handler(context)
                    finally:
                        for callback in cleanup:
                            await callback()
                        await page.close()

        async def serve(route):
            nonlocal redirected
            if route.request.url == first and not redirected:
                redirected = True
                await route.fulfill(status=302, headers={"Location": foreign})
            else:
                await route.fulfill(status=200, content_type="text/html", body=listing)

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND"])
            with patch("crawlee.crawlers.PlaywrightCrawler", OfflineCrawler):
                fetcher = PlaywrightPageFetcher()
                for base in (get_source("priceai-transit-api").url, "https://priceai.cc/products", cardnav.url):
                    first, second = base + "/one", base + "/two"
                    for outcome in (200, 404, 302):
                        requests = []
                        redirected = False
                        with self.subTest(base=base, destination_status=outcome):
                            with self.assertRaisesRegex(RuntimeError, "URL is not allowed"):
                                if base == cardnav.url:
                                    await fetcher._collect_cardnav_pages(cardnav, 0)
                                else:
                                    await fetcher._playwright_pages([first, second])
                            self.assertTrue(redirected)
                            self.assertEqual(requests, [cardnav.url, first] if base == cardnav.url else [first])
            await browser.close()


class PriceAiFetcherTests(unittest.TestCase):
    def setUp(self):
        self.catalog = get_source("priceai-transit-models")
        self.transit = get_source("priceai-transit-api")
        self.shops = get_source("priceai-card-subscriptions")
        self.one = "https://priceai.cc/products/one"
        self.two = "https://priceai.cc/products/two"
        self.visits = []
        self.pages = {
            self.shops.url: '<a href="/products/one"></a><a href="/products/two"></a><a href="https://other.example"></a>',
            self.one: "damaged",
            self.two: self._rsc({"offers": [{"url": "https://shop.example", "sourceTitle": "GPT",
                                            "price": 3, "status": "available"}]}),
        }

    @staticmethod
    def _rsc(data):
        return 'self.__next_f.push([1,' + json.dumps(json.dumps(data)) + '])'

    def _run_page(self, source):
        self.visits.append(source.url)
        return self.pages[source.url]

    def test_runner_obeys_catalog_dependency_and_does_not_cap_before_valid_detail(self):
        fetcher = PlaywrightPageFetcher(runner=self._run_page)
        captures = fetcher.fetch_priceai_subscription_captures(self.shops, "now", 1)
        self.assertEqual(self.visits, [self.shops.url, self.one, self.two])
        self.assertEqual([len(c.rows) for c in captures], [0, 0, 1])
        self.visits.clear()
        detail = self.transit.url + "/station"
        self.pages.update({
            self.catalog.url: "<table><tr><td>GPT 5</td></tr></table>",
            self.transit.url: '<a href="/api-transit/station"></a><a href="/api-transit/models"></a>',
            detail: self._rsc({"station": {"websiteUrl": "https://station.example", "name": "Station"},
                               "prices": [{"standardModel": "GPT 5", "modelMultiplier": 0, "billingMode": "token"}]}),
        })
        captures = fetcher.fetch_priceai_transit_captures(self.catalog, self.transit, "now", 0)
        self.assertEqual(self.visits, [self.catalog.url, self.transit.url, detail])
        self.assertEqual(captures[-1].rows[0]["normalized_site"], "station.example")

    def test_runner_stops_at_empty_catalog_blocked_detail_and_unapproved_entry(self):
        fetcher = PlaywrightPageFetcher(runner=self._run_page)
        self.pages[self.catalog.url] = "empty"
        with self.assertRaisesRegex(RuntimeError, "catalog"):
            fetcher.fetch_priceai_transit_captures(self.catalog, self.transit, "now", 1)
        self.assertEqual(self.visits, [self.catalog.url])
        with self.assertRaises(ValueError):
            fetcher.fetch_priceai_subscription_captures(replace(self.shops, url=self.one), "now", 1)
        self.pages[self.one] = "<title>Just a moment...</title>"
        with self.assertRaisesRegex(RuntimeError, "challenge"):
            fetcher.fetch_priceai_subscription_captures(self.shops, "now", 1)
        self.assertEqual(self.visits, [self.catalog.url, self.shops.url, self.one])

    def _browser(self, *, request_url=None, final_url=None, status=200, headers=None, failure=None):
        test = self
        paths = []

        class FakeCrawler:
            def __init__(self, **opts):
                paths.append(Path(opts["configuration"].storage_dir))
                test.assertTrue(paths[-1].is_dir())
                test.assertEqual(opts["concurrency_settings"].max_concurrency, 1)
                test.assertFalse(opts["retry_on_blocked"])
                test.assertEqual(opts["max_request_retries"], 0)
                test.assertEqual(opts["request_handler_timeout"], timedelta(minutes=2))
                self.router = SimpleNamespace(default_handler=lambda f: setattr(self, "handler", f))
                self.stopped = False

            def pre_navigation_hook(self, hook):
                self.before = hook

            def failed_request_handler(self, callback):
                self.failed = callback

            def stop(self, reason):
                self.stopped = True

            async def run(self, urls):
                for url in urls:
                    if self.stopped:
                        break
                    first = url == test.one
                    page = SimpleNamespace(url=final_url if first and final_url else url,
                                           content=AsyncMock(return_value=test.pages[url]),
                                           on=lambda event, f: setattr(self, "respond", f))
                    request = SimpleNamespace(url=request_url if first and request_url else url)
                    response = SimpleNamespace(url=url, status=status if first else 200, headers=headers if first else {})
                    context = SimpleNamespace(request=request, page=page, response=response)
                    await self.before(context)
                    test.visits.append(url)
                    if not first or failure is None:
                        self.respond(response)
                    if first and (failure is not None or status == 403 or headers):
                        await self.failed(context, failure or TimeoutError())
                    else:
                        await self.handler(context)

        try:
            with patch("crawlee.crawlers.PlaywrightCrawler", FakeCrawler):
                return PlaywrightPageFetcher().fetch_priceai_subscription_captures(self.shops, "now", 1)
        finally:
            self.assertTrue(paths)
            self.assertFalse(any(path.exists() for path in paths))

    def test_browser_is_serial_with_independent_timeouts_and_scoped_storage(self):
        captures = self._browser(failure=TimeoutError())
        self.assertEqual(self.visits, [self.shops.url, self.one, self.two])
        self.assertEqual(captures[-1].rows[0]["price"], 3)

    def test_browser_rejects_raw_and_final_navigation_changes(self):
        for target in ("https://other.example/product", self.one + "?private=1", self.one + "#x",
                       "https://priceai.cc/x/../products/one"):
            for key in ("request_url", "final_url"):
                self.visits.clear()
                with self.subTest(key=key, target=target), self.assertRaisesRegex(RuntimeError, "not allowed") as err:
                    self._browser(**{key: target})
                self.assertNotIn(target, str(err.exception))
                self.assertNotIn(self.two, self.visits)
                if key == "request_url":
                    self.assertNotIn(self.one, self.visits)

    def test_3xx_response_stops_even_if_crawlee_never_enters_handler(self):
        for status in (301, 302, 303, 307, 308):
            self.visits.clear()
            with self.subTest(status=status), self.assertRaisesRegex(RuntimeError, "URL is not allowed"):
                self._browser(status=status, headers={"location": "https://fixture.invalid/outside"})
            self.assertEqual(self.visits, [self.shops.url, self.one])

    def test_browser_stops_on_pre_handler_block_or_html_challenge(self):
        for options in ({"status": 403}, {"headers": {"CF-Mitigated": "challenge"}},
                        {"failure": HttpClientStatusCodeError("private", 403)}, {}):
            self.visits.clear()
            self.pages[self.one] = "<title>Just a moment...</title>"
            with self.subTest(options=options), self.assertRaisesRegex(RuntimeError, "403|challenge") as err:
                self._browser(**options)
            self.assertNotIn("private", str(err.exception))
            self.assertEqual(self.visits, [self.shops.url, self.one])
