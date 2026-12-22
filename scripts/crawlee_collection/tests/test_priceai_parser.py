from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from scripts.collection.collection_lib.pipeline import normalize_raw_observation
from scripts.collection.collection_lib.publisher import PublicPublisher
from scripts.crawlee_collection.parser import (
    build_priceai_subscription_captures, build_priceai_transit_captures,
    discover_priceai_product_detail_urls, discover_priceai_transit_detail_urls,
    extract_nextjs_rsc_stream, parse_priceai_page, parse_priceai_product_detail, parse_priceai_transit_detail,
)
from scripts.crawlee_collection.sources import get_source


OBSERVED = "2026-12-22T00:00:00Z"
TRANSIT = get_source("priceai-transit-api")
CATALOG = get_source("priceai-transit-models")
SHOPS = get_source("priceai-card-subscriptions")
STATION_URL = TRANSIT.url + "/one"
PRODUCT_URL = "https://priceai.cc/products/one"
CATALOG_HTML = "<table><tr><td>GPT 5.6<span>ChatGPT · 3 家</span></td></tr></table>"
STATION = {"name": "Station", "websiteUrl": "https://API.example.com/start?aff=123", "summary": "公开简介",
           "availability": {"sevenDayRate": 0.98765, "avgLatency7dMs": 241.8, "latestLatencyMs": 300}}
TOKEN = {"standardModel": " GPT   5.6 ", "billingMode": "token", "modelMultiplier": 2}
FIXED = {"standardModel": "GPT 5.6", "billingMode": "per_request", "fixedPrice": 0.5,
         "fixedPriceCurrency": "USD", "fixedPriceUnit": "request"}
OFFER = {"url": "https://www.16688.com.cn/item?id=3", "sourceTitle": "  中文会员   月卡 ",
         "categorySlug": "chat", "sourceStoreName": "商店", "price": 19, "status": "available"}


def _push(fragment):
    return "<script>self.__next_f.push([1," + json.dumps(fragment) + "])</script>"


def _rsc(*objects):
    stream = "".join(f'{i}:["$",null,{json.dumps(obj, ensure_ascii=False)}]\n' for i, obj in enumerate(objects))
    return _push(stream[:17]) + _push(stream[17:51]) + _push(stream[51:])


def _station(prices, station=STATION, models=None):
    return parse_priceai_transit_detail(
        STATION_URL, _rsc({"station": station, "prices": prices}),
        allowed_models=models or {"gpt-5.6"}, observed_at=OBSERVED,
    )


def _offers(*offers):
    return parse_priceai_product_detail(PRODUCT_URL, _rsc({"offers": offers}), observed_at=OBSERVED)


class PriceAiDetailTests(unittest.TestCase):
    def test_rsc_reassembles_escaped_chunks_in_order_without_other_channels(self):
        stream = '1:{"description":"a \\"quoted\\" \\\\ path } ]","prices":[]}\n'
        html = '<script>self.__next_f.push([0])</script>' + _push(stream[:22]) + _push(stream[22:])
        self.assertEqual(extract_nextjs_rsc_stream(html), stream)

    def test_discovery_preserves_anchor_order_without_normalizing_unsafe_paths(self):
        html = """
        <a href="/api-transit/two"></a><a href="/api-transit/models"></a>
        <a href="/api-transit/one"></a><a href="https://priceai.cc/api-transit/two"></a>
        <a href="/products/one"></a><a href="/products/one"></a><a href="/products/bad?x"></a>
        <a href="//priceai.cc/products/bad"></a><a href="/x/../products/bad"></a>
        <a href="https://priceai.cc/x/../api-transit/bad"></a><a href="https://other.example/products/bad"></a>
        """
        self.assertEqual(discover_priceai_transit_detail_urls(html), [TRANSIT.url + "/two", STATION_URL])
        self.assertEqual(discover_priceai_product_detail_urls(html), [PRODUCT_URL])

    def test_same_object_only_and_no_legacy_fallback_on_damaged_stream(self):
        unrelated = {"station": dict(STATION, name="Wrong")}
        prices = {"prices": [TOKEN]}
        good = {"prices": [TOKEN], "nested": {"prices": []}, "station": STATION}
        row = parse_priceai_transit_detail(STATION_URL, _rsc(unrelated, prices, good),
                                           allowed_models={"gpt-5.6"}, observed_at=OBSERVED)
        self.assertEqual(row["site_name"], "Station")
        for html in (_rsc(unrelated, prices), _rsc({"station": STATION, "child": prices}),
                     _push(json.dumps(good)[:-1]), _push('{"prices":['), "<html></html>"):
            self.assertIsNone(parse_priceai_transit_detail(STATION_URL, html, allowed_models={"gpt-5.6"}, observed_at=OBSERVED))
        for html in (_push('{"offers":[' + json.dumps(OFFER)), _rsc(OFFER), json.dumps(OFFER),
                     _rsc({"offers": "unrelated"}), '<script>self.__next_f.push([1,"broken])</script>'):
            self.assertEqual(parse_priceai_product_detail(PRODUCT_URL, html, observed_at=OBSERVED), [])
        html = _rsc({"offers": []}, {"offers": [None, OFFER]})
        self.assertEqual(len(parse_priceai_product_detail(PRODUCT_URL, html, observed_at=OBSERVED)), 1)

    def test_real_station_owns_its_prices_even_when_sibling_prices_are_present(self):
        station = dict(STATION, id=1, prices=[TOKEN, dict(TOKEN, modelMultiplier=1)])
        for block in ({"station": station}, {"station": station, "prices": [FIXED]}):
            with self.subTest(sibling="prices" in block):
                html = _rsc({"prices": [FIXED]}, block)
                row = parse_priceai_transit_detail(STATION_URL, html, allowed_models={"gpt-5.6"}, observed_at=OBSERVED)
                self.assertIsNotNone(row)
                model, = row["metadata_json"]["models"]
                self.assertEqual((row["normalized_site"], model["billing_unit"], model["input_price"]),
                                 ("api.example.com", "倍率", 1))

    def test_transit_whole_group_wins_by_input_then_output_per_unit(self):
        prices = [
            dict(TOKEN, standardModel="unknown"),
            dict(TOKEN, outputPrice=0, cacheReadPrice=0),
            dict(TOKEN, inputPrice=1, outputPrice=4, cacheReadPrice=0.1),
            dict(TOKEN, inputPrice=1, outputPrice=3, cacheWritePrice=8, stationGroupMultiplier=3),
            dict(TOKEN, inputPrice=2, outputPrice=0),
            FIXED, dict(FIXED, billingMode="fixed", fixedPriceUnit="image", fixedPrice=0),
        ]
        row = _station(prices)
        self.assertEqual((row["normalized_site"], row["url"], row["summary"]),
                         ("api.example.com", "https://api.example.com", "公开简介"))
        metadata = row["metadata_json"]
        self.assertEqual((metadata["availability_percent"], metadata["avg_success_latency_ms"]), (98.77, 241))
        self.assertEqual([(m["model_id"], m["model_family"], m["billing_unit"], m["input_price"],
                           m["output_price"], m["cache_input_price"], m["cache_output_price"])
                          for m in metadata["models"]], [
            ("gpt-5.6", "GPT", "倍率", 1, 3, None, 8),
            ("gpt-5.6", "GPT", "USD / 次", 0.5, None, None, None),
            ("gpt-5.6", "GPT", "USD / image", 0, None, None, None),
        ])

    def test_valid_zero_multiplier_group_only_and_family_fallback(self):
        for item, expected in ((dict(TOKEN, modelMultiplier=0), (0, 0)),
                               (dict(TOKEN, modelMultiplier=None, stationGroupMultiplier=0, outputPrice=2), (None, 2))):
            model, = _station([item])["metadata_json"]["models"]
            self.assertEqual((model["input_price"], model["output_price"]), expected)
            self.assertIsNone(model["cache_input_price"])
        families = ["Doubao", "MiniMax", "Llama", "Mistral", "Custom"]
        items = [dict(TOKEN, standardModel=name + "-1", family="Custom") for name in families]
        row = _station(items, models={name.lower() + "-1" for name in families})
        self.assertEqual([m["model_family"] for m in row["metadata_json"]["models"]], families)

    def test_invalid_prices_are_not_replaced_with_invented_quotes(self):
        bad = [None, [], {}, dict(TOKEN, standardModel="other"), dict(TOKEN, billingMode="other"),
               dict(TOKEN, modelMultiplier=None, inputPrice=1), dict(TOKEN, modelMultiplier=None, stationGroupMultiplier=1),
               dict(FIXED, fixedPriceUnit=" "), dict(FIXED, fixedPriceCurrency=None),
               dict(TOKEN, fixedPrice=1, fixedPriceUnit="request", fixedPriceCurrency="USD")]
        for value in (True, -1, float("inf"), float("nan"), "1.0", 10**400):
            bad.extend([dict(TOKEN, modelMultiplier=value), dict(TOKEN, inputPrice=value),
                        dict(FIXED, fixedPrice=value)])
        self.assertIsNone(_station(bad))
        self.assertIsNone(_station([TOKEN], dict(STATION, websiteUrl="https://priceai.cc")))
        self.assertIsNone(_station([TOKEN], dict(STATION, websiteUrl="https://[bad")))

    def test_availability_fallback_range_and_invalid_numbers(self):
        for rate, expected in [(1, 100), (75.125, 75.125), (101, None), (True, None), (-1, None),
                               (float("nan"), None), (float("inf"), None)]:
            station = dict(STATION, websiteUrl=None, apiBaseUrl="https://alt.example/v1",
                           availability={"sevenDayRate": rate, "avgLatency7dMs": -1, "latestLatencyMs": 0})
            row = _station([TOKEN], station)
            self.assertEqual(row["normalized_site"], "alt.example")
            self.assertEqual(row["metadata_json"]["availability_percent"], expected)
            self.assertEqual(row["metadata_json"]["avg_success_latency_ms"], 0)

    def test_offer_status_precedence_visibility_and_numeric_price(self):
        rejected = [dict(OFFER, hidden=True), dict(OFFER, sourceTitle=" "), dict(OFFER, url="https://stripe.com")]
        for status in ("out_of_stock", "sold_out", "unavailable", "缺货", "unknown", True):
            rejected.extend([dict(OFFER, effectiveStatus=status), dict(OFFER, status=status)])
        rejected.extend(dict(OFFER, price=v) for v in (True, -1, float("inf"), float("nan"), None, "0"))
        self.assertEqual(_offers(*rejected), [])
        rows = _offers(dict(OFFER, price=0, effectiveStatus="low_stock", status="sold_out"),
                       dict(OFFER, effectiveStatus=" ", status="in_stock"))
        self.assertEqual([(r["stock_status"], r["price"]) for r in rows], [("in_stock", 0), ("in_stock", 19)])

    def test_offer_unicode_sku_and_preserved_shop_subdomains(self):
        for host in ("pay.ldxp.cn", "shop.mfttai.com", "faka.redeemgpt.com"):
            row, = _offers(dict(OFFER, url="", shopUrl="https://" + host))
            self.assertEqual(row["normalized_site"], host)
            self.assertEqual((row["canonical_sku"], row["display_name"], row["model_or_plan"]),
                             ("中文会员", "中文会员 月卡", "中文会员 月卡"))
        row, = _offers(dict(OFFER, sourceTitle="月卡", canonicalProductId="产品 1"))
        self.assertEqual(row["canonical_sku"], "产品-1")
        row, = _offers(dict(OFFER, url=" ", shopUrl=OFFER["url"], sourceTitle="月卡", canonicalProductId=123))
        self.assertEqual(row["canonical_sku"], "123")

    def test_transit_global_dedup_then_cap_retains_complete_winning_page(self):
        pages = {STATION_URL: _rsc({"station": STATION, "prices": [TOKEN]}),
                 TRANSIT.url + "/bad": "damaged",
                 TRANSIT.url + "/two": _rsc({"station": STATION, "prices": [TOKEN, FIXED]}),
                 TRANSIT.url + "/three": _rsc({"station": dict(STATION, websiteUrl="https://alt.example"), "prices": [TOKEN]})}
        for cap in (0, 1):
            captures = build_priceai_transit_captures(CATALOG, CATALOG_HTML, TRANSIT, "list", pages,
                                                      observed_at=OBSERVED, max_items_per_run=cap)
            self.assertEqual([c.body for c in captures], [CATALOG_HTML, "list", *pages.values()])
            self.assertEqual([len(c.rows) for c in captures], [0, 0, 0, 0, 1, int(cap == 0)])
            self.assertEqual(len(captures[4].rows[0]["metadata_json"]["models"]), 2)
            self.assertEqual(captures[4].source["public_url"], TRANSIT.url + "/two")

    def test_same_host_equal_coverage_prefers_better_comparable_page_only(self):
        pages = {STATION_URL: _rsc({"station": STATION, "prices": [TOKEN]}),
                 STATION_URL + "-two": _rsc({"station": STATION, "prices": [dict(TOKEN, modelMultiplier=1)]}),
                 STATION_URL + "-three": _rsc({"station": STATION, "prices": [dict(FIXED, fixedPrice=0)]})}
        captures = build_priceai_transit_captures(CATALOG, CATALOG_HTML, TRANSIT, "list", pages, observed_at=OBSERVED)
        self.assertEqual([len(c.rows) for c in captures], [0, 0, 0, 1, 0])

    def test_shop_dedup_by_both_keys_across_details_keeps_real_payload(self):
        pages = {PRODUCT_URL: _rsc({"offers": [OFFER, dict(OFFER, sourceTitle="月卡", canonicalProductId="old")]}),
                 PRODUCT_URL + "-bad": _rsc({"offers": [dict(OFFER, hidden=True)]}),
                 PRODUCT_URL + "-two": _rsc({"offers": [dict(OFFER, sourceTitle="中文会员 年卡", price=1),
                                                        dict(OFFER, sourceTitle="月卡", canonicalProductId="new", price=2)]})}
        for cap in (0, 1):
            captures = build_priceai_subscription_captures(SHOPS, "list", pages, observed_at=OBSERVED, max_items_per_run=cap)
            self.assertEqual([len(c.rows) for c in captures], [0, 0, 0, 1 if cap else 2])
            self.assertEqual([r["price"] for r in captures[-1].rows], [1] if cap else [1, 2])
            self.assertEqual(captures[-1].body, pages[PRODUCT_URL + "-two"])

    def test_single_bad_station_is_audit_only_without_losing_other_stations(self):
        pages = {STATION_URL: "malformed", STATION_URL + "-two": "valid"}
        with patch("scripts.crawlee_collection.parser.parse_priceai_transit_detail",
                   side_effect=[ValueError("invalid field"), _station([TOKEN])]):
            captures = build_priceai_transit_captures(CATALOG, CATALOG_HTML, TRANSIT, "list", pages, observed_at=OBSERVED)
        self.assertEqual((captures[2].body, captures[2].rows), ("malformed", []))
        self.assertEqual(len(captures[3].rows), 1)

    def test_empty_catalog_and_zero_valid_details_fail_closed(self):
        for catalog in ("", CATALOG_HTML):
            with self.assertRaises(RuntimeError):
                build_priceai_transit_captures(CATALOG, catalog, TRANSIT, "list", {STATION_URL: "bad"}, observed_at=OBSERVED)
        with self.assertRaises(RuntimeError):
            build_priceai_subscription_captures(SHOPS, "list", {PRODUCT_URL: "bad"}, observed_at=OBSERVED)


class _RecordingRepository:
    def __init__(self):
        self.inserts = {}
        self.snapshots = {}

    def execute(self, sql, params):
        if sql.startswith("INSERT INTO "):
            self.inserts.setdefault(sql.split()[2], []).append((sql, params))

    def query(self, sql):
        table = sql.split("FROM ")[1].split()[0]
        values = [params for _, params in self.inserts[table]]
        if table == "shop_sites":
            return [{"id": p[0], "name": p[1]} for p in values]
        if table == "shop_products":
            return [{"site_id": p[0], "standard_product": p[2], "price_number": p[8], "in_stock": True} for p in values]
        if table == "gateway_sites":
            return [{"site_id": p[0], "url": p[1], "host": p[5]} for p in values]
        if table == "gateway_model_coverage":
            return [{"site_id": site, "model_id": model, "model_family": family}
                    for site, model, family in {p[:3] for p in values}]
        if table == "gateway_model_prices":
            return [{"site_id": p[0], "model_id": p[1], "fetched_at": p[-1]} for p in values]
        raise AssertionError(table)

    def hidden_keys(self, kind):
        return set()

    def upsert_snapshot(self, key, payload):
        self.snapshots[key] = payload


class PriceAiPublishContractTests(unittest.TestCase):
    def test_winning_raw_records_reach_existing_runtime_and_snapshots(self):
        repo = _RecordingRepository()
        publisher = PublicPublisher()
        captures = build_priceai_transit_captures(
            CATALOG, CATALOG_HTML, TRANSIT, "list", {STATION_URL: _rsc({"station": STATION, "prices": [TOKEN, FIXED]})},
            observed_at=OBSERVED,
        )
        captures += build_priceai_subscription_captures(
            SHOPS, "list", {PRODUCT_URL: _rsc({"offers": [OFFER, dict(OFFER, price=0, status="sold_out")]})},
            observed_at=OBSERVED,
        )
        keys = []
        for capture in captures:
            for row in capture.rows:
                key, payload, state, _ = normalize_raw_observation(row, capture.source, capture.kind, batch_id="b", run_id="r")
                self.assertEqual(state, "valid")
                keys.append(key)
                publisher.publish_merged_row(repo, {"record_kind": capture.kind.value, "payload": payload})
        self.assertEqual(keys, ["gateway_site:api.example.com", "shop_product:16688.com.cn:中文会员"])
        publisher.rebuild_snapshots(repo, {TRANSIT.record_kind, SHOPS.record_kind})
        sql, shop = repo.inserts["shop_products"][0]
        self.assertIn(", TRUE,", sql)
        self.assertEqual(shop[:4], ("collected-16688.com.cn", SHOPS.source_id, "中文会员 月卡", "chat"))
        self.assertEqual(shop[8:11], (19, "CNY", "CNY"))
        gateway = repo.inserts["gateway_sites"][0][1]
        self.assertEqual(gateway[:3], ("collected-api.example.com", "https://api.example.com", "Station"))
        self.assertEqual(gateway[7:10], (98.77, 241, TRANSIT.source_id))
        self.assertEqual([p[:8] for _, p in repo.inserts["gateway_model_prices"]], [
            (gateway[0], "gpt-5.6", "GPT", "倍率", 2, 2, None, None),
            (gateway[0], "gpt-5.6", "GPT", "USD / 次", 0.5, None, None, None),
        ])
        product, = repo.snapshots["shop-products"]["products"]
        self.assertEqual((product["siteId"], product["standardProduct"], product["priceNumber"], product["inStock"]),
                         (shop[0], shop[2], 19, True))
        self.assertEqual(repo.snapshots["gateway-sites"]["sites"][0]["priceCount"], 2)
        self.assertEqual(repo.snapshots["gateway-models"]["models"][0]["priceCount"], 2)


class PriceAiParserTests(unittest.TestCase):
    def test_channels_maps_merchant_card_to_existing_shop_product_contract(self) -> None:
        capture = parse_priceai_page(
            get_source("priceai-card-subscriptions"),
            """
            <article data-collection-card="shop">
              <a href="https://cc-cat.example/products/gemini-pro"><span>cc-cat</span></a>
              <h3>Gemini Pro 月卡</h3><span>¥29.90</span><span>有货</span>
            </article>
            """,
            observed_at="2026-08-29T14:57:00Z",
        )

        self.assertEqual(capture.kind.value, "shop_product")
        self.assertEqual(capture.rows[0]["normalized_site"], "cc-cat.example")
        self.assertEqual(capture.rows[0]["canonical_sku"], "gemini-pro")
        self.assertEqual(capture.rows[0]["price"], 29.9)
        key, _, state, _ = normalize_raw_observation(capture.rows[0], capture.source, capture.kind, batch_id="b", run_id="r")
        self.assertEqual(key, "shop_product:cc-cat.example:gemini-pro")
        self.assertEqual(state, "valid")

    def test_official_page_maps_plan_and_country_to_existing_official_contract(self) -> None:
        capture = parse_priceai_page(
            get_source("priceai-official-api"),
            """
            <article data-collection-card="official" data-country="US">
              <h3>ChatGPT Plus</h3><span>$20</span><span>美国</span>
            </article>
            """,
            observed_at="2026-08-29T14:57:00Z",
        )

        self.assertEqual(capture.kind.value, "official_plan")
        self.assertEqual(capture.rows[0]["plan_slug"], "chatgpt-plus")
        self.assertEqual(capture.rows[0]["country_code"], "US")
        key, _, state, _ = normalize_raw_observation(capture.rows[0], capture.source, capture.kind, batch_id="b", run_id="r")
        self.assertEqual(key, "official_plan:chatgpt-plus:US")
        self.assertEqual(state, "valid")

    def test_transit_page_maps_gateway_card_to_existing_gateway_contract(self) -> None:
        capture = parse_priceai_page(
            get_source("priceai-transit-api"),
            """
            <article data-collection-card="gateway">
              <a href="https://api.cat.example/v1"><h3>Cat Gateway</h3></a>
              <p>支持 GPT、Claude</p><span>￥0.50 / 1M tokens</span>
            </article>
            """,
            observed_at="2026-08-29T14:57:00Z",
        )

        self.assertEqual(capture.kind.value, "gateway_site")
        self.assertEqual(capture.rows[0]["normalized_site"], "api.cat.example")
        self.assertEqual(capture.rows[0]["site_name"], "Cat Gateway")
        key, _, state, _ = normalize_raw_observation(capture.rows[0], capture.source, capture.kind, batch_id="b", run_id="r")
        self.assertEqual(key, "gateway_site:api.cat.example")
        self.assertEqual(state, "valid")

    def test_unknown_card_markup_produces_no_untrusted_rows(self) -> None:
        capture = parse_priceai_page(
            get_source("priceai-transit-api"),
            "<article><a href='https://other.example'>untrusted</a></article>",
            observed_at="2026-08-29T14:57:00Z",
        )

        self.assertEqual(capture.rows, [])

    def test_channels_embedded_listing_maps_merchant_url_without_following_it(self) -> None:
        capture = parse_priceai_page(
            get_source("priceai-card-subscriptions"),
            r"""<script>window.__payload="{\"url\":\"https://aisou.pro/item/29\",\"price\":33,\"status\":\"in_stock\",\"currency\":\"CNY\",\"sourceTitle\":\"GPT Go 月卡\",\"sourceStoreName\":\"Aisou智充\"}";</script>""",
            observed_at="2026-08-29T14:57:00Z",
        )

        self.assertEqual(capture.rows[0]["normalized_site"], "aisou.pro")
        self.assertEqual(capture.rows[0]["canonical_sku"], "gpt-go")
        self.assertEqual(capture.rows[0]["site_name"], "Aisou智充")
        self.assertEqual(capture.rows[0]["price"], 33)
        key, _, state, _ = normalize_raw_observation(capture.rows[0], capture.source, capture.kind, batch_id="b", run_id="r")
        self.assertEqual(key, "shop_product:aisou.pro:gpt-go")
        self.assertEqual(state, "valid")

    def test_official_embedded_plan_and_api_map_to_official_contract(self) -> None:
        capture = parse_priceai_page(
            get_source("priceai-official-api"),
            """
            <script>{"id":"deepseek-official","name":"DeepSeek 官方 API","type":"official","url":"https://platform.deepseek.com/"}</script>
            <td>ChatGPT 官方订阅 Plus$20/月</td>
            """,
            observed_at="2026-08-29T14:57:00Z",
        )

        slugs = {row["plan_slug"]: row for row in capture.rows}
        self.assertEqual(slugs["chatgpt-plus"]["country_code"], "US")
        self.assertEqual(slugs["chatgpt-plus"]["price"], 20)
        self.assertEqual(slugs["deepseek-official"]["display_name"], "DeepSeek 官方 API")
        key, _, state, _ = normalize_raw_observation(slugs["chatgpt-plus"], capture.source, capture.kind, batch_id="b", run_id="r")
        self.assertEqual(key, "official_plan:chatgpt-plus:US")
        self.assertEqual(state, "valid")

    def test_official_split_spans_keep_family_and_standalone_plan_prices(self) -> None:
        capture = parse_priceai_page(
            get_source("priceai-official-api"),
            """
            <table>
              <tr><td><span>ChatGPT 官方订阅</span><span>Plus</span><span>$20/月</span></td></tr>
              <tr><td><span>Grok</span><span>Super</span><span>$100/月</span><span>Ultra</span><span>$200/月</span></td></tr>
              <tr><td><span>OpenCode Go</span><span>$10/月</span></td></tr>
            </table>
            """,
            observed_at="2026-11-20T13:19:42Z",
        )

        priced = {row["plan_slug"]: row for row in capture.rows if row.get("price") is not None}
        self.assertEqual(priced["chatgpt-plus"]["price"], 20)
        self.assertEqual(priced["grok-super"]["display_name"], "Grok Super")
        self.assertEqual(priced["grok-ultra"]["display_name"], "Grok Ultra")
        self.assertEqual(priced["opencode-go"]["price"], 10)
        self.assertEqual(priced["opencode-go"]["currency"], "USD")

    def test_transit_embedded_site_maps_gateway_without_following_downstream_link(self) -> None:
        capture = parse_priceai_page(
            get_source("priceai-transit-api"),
            """<script>{"name":"合聚API","url":"https://heju.example","price":0.04}</script>""",
            observed_at="2026-08-29T14:57:00Z",
        )

        self.assertEqual(capture.rows[0]["normalized_site"], "heju.example")
        self.assertEqual(capture.rows[0]["site_name"], "合聚API")
        key, _, state, _ = normalize_raw_observation(capture.rows[0], capture.source, capture.kind, batch_id="b", run_id="r")
        self.assertEqual(key, "gateway_site:heju.example")
        self.assertEqual(state, "valid")

