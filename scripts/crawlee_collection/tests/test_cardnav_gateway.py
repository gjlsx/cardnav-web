from __future__ import annotations

import unittest
from unittest.mock import patch

from scripts.crawlee_collection.sources import get_source

from scripts.collection.collection_lib.publisher import PublicPublisher
from scripts.collection.collection_lib.contracts import RecordKind
from scripts.collection.collection_lib.pipeline import normalize_raw_observation
from scripts.crawlee_collection.gateway import (
    GatewayListing,
    build_cardnav_captures,
    discover_gateway_listings,
    normalize_gateway_model_id,
    parse_cardnav_gateway_detail,
    parse_priceai_standard_models,
)


PRICEAI_MODELS_HTML = """
<table><tbody>
  <tr><td>GPT   5.6 Luna<span>ChatGPT · 13 个站点</span></td></tr>
  <tr><td>Claude Sonnet 4.6<span>Claude · 14 个站点</span></td></tr>
</tbody></table>
"""

CARDNAV_LIST_HTML = """
<table><tbody><tr>
  <td>1</td>
  <td><a href="/llm-gateway/linkai">LinkAi</a><p>稳定的统一入口</p><a href="https://linkai.shop">打开</a></td>
  <td>263.21</td><td>GPT</td><td>2</td>
</tr></tbody></table>
<a href="/llm-gateway/models/gpt-5.6-luna">模型页不是详情</a>
<a href="https://merchant.example/llm-gateway/nope">外部链接</a>
"""

CARDNAV_DETAIL_HTML = """
<h1>LinkAi</h1>
<meta name="description" content="一个统一 API 入口">
<table><tbody>
  <tr><td>1</td><td>GPT  5.6   Luna</td><td>$ / 1M tokens</td><td>2.5</td><td>15</td><td>0.25</td><td>-</td></tr>
  <tr><td>2</td><td>Other Model</td><td>$ / 1M tokens</td><td>1</td><td>2</td><td>-</td><td>-</td></tr>
</tbody></table>
"""


class _RecordingRepository:
    def __init__(self) -> None:
        self.executed: list[tuple[str, tuple]] = []
        self.snapshots: dict[str, object] = {}

    def execute(self, sql: str, params: tuple = ()) -> None:
        self.executed.append((sql, params))

    def query(self, sql: str, params: tuple = ()):  # noqa: ANN001, ANN201
        return []

    def upsert_snapshot(self, key: str, payload: object) -> None:
        self.snapshots[key] = payload

    def hidden_keys(self, kind: str) -> set[str]:
        return set()


class _GatewaySnapshotRepository(_RecordingRepository):
    def query(self, sql: str, params: tuple = ()):  # noqa: ANN001, ANN201
        if "FROM gateway_sites" in sql:
            return [{
                "site_id": "collected-linkai-shop", "slug": "linkai-shop", "name": "LinkAi", "host": "linkai.shop",
                "family": "collected", "score": 50, "sampled_at": "2026-08-30 00:00:00", "is_sample": False,
                "source_id": "cardnav-gateway-details", "summary": "API", "url": "https://cardnav.xyz/llm-gateway/linkai",
                "availability_percent": 99.2, "avg_success_latency_ms": 281,
            }]
        if "FROM gateway_model_coverage" in sql:
            return [{"site_id": "collected-linkai-shop", "model_id": "gpt-5.6-luna", "model_family": "GPT"}]
        if "FROM gateway_model_prices" in sql:
            return [{"site_id": "collected-linkai-shop", "model_id": "gpt-5.6-luna", "fetched_at": "2026-08-30 00:00:00"}]
        return []


class CardNavGatewayParserTests(unittest.TestCase):
    def test_standard_model_id_casefolds_and_collapses_spaces(self) -> None:
        self.assertEqual(normalize_gateway_model_id("  GPT   5.6  Luna  "), "gpt-5.6-luna")

    def test_priceai_catalog_is_the_only_allowed_model_set(self) -> None:
        self.assertEqual(
            parse_priceai_standard_models(PRICEAI_MODELS_HTML),
            {"gpt-5.6-luna", "claude-sonnet-4.6"},
        )
        self.assertEqual(
            parse_priceai_standard_models(
                "<table><tr><td>GPT 6.2 Sol ChatGPT</td><td>¥14.0</td></tr>"
                "<tr><td>Claude Opus 4.8 Claude</td></tr></table>"
            ),
            {"gpt-6.2-sol", "claude-opus-4.8"},
        )

    def test_cardnav_list_discovers_only_same_origin_site_detail_links(self) -> None:
        listings = discover_gateway_listings(CARDNAV_LIST_HTML)

        self.assertEqual(listings, [
            GatewayListing(
                slug="linkai",
                detail_url="https://cardnav.xyz/llm-gateway/linkai",
                host="linkai.shop",
                name="LinkAi",
                summary="稳定的统一入口",
                score=263.21,
            )
        ])

    def test_four_columns_keep_real_names_and_only_strip_ui_labels(self) -> None:
        html = """
        <section><table><tbody>
          <tr><td>1</td><td><a href="/llm-gateway/one">One</a>
            <p>支持访问详情，了解详情请咨询</p><a href="https://one.example">访问 <span>↗</span></a>
            <a href="/llm-gateway/one">详情</a><span>参与赞赏</span></td><td>GPT 5.6</td><td>卡</td></tr>
          <tr><td>2</td><td><a href="/llm-gateway/two">详情</a><a href="/llm-gateway/two">Two</a>
            <span>了解详情</span><a href="https://two.example">访问</a></td><td>Claude</td><td>卡</td></tr>
        </tbody></table></section>
        <section><table><tbody><tr><td>1</td><td><a href="/llm-gateway/models/gpt">GPT</a>
          <a href="https://other.example">访问</a></td><td>2</td><td>3</td></tr></tbody></table></section>
        """
        self.assertEqual(discover_gateway_listings(html), [
            GatewayListing('one', 'https://cardnav.xyz/llm-gateway/one', 'one.example', 'One', '支持访问详情，了解详情请咨询', None),
            GatewayListing('two', 'https://cardnav.xyz/llm-gateway/two', 'two.example', 'Two', '', None),
        ])

    def test_four_column_summary_prefers_description_over_badges_and_display_url(self) -> None:
        html = """
        <table><tr><td>1</td><td>
          <span class="mobile-row-sequence">1</span><a href="/llm-gateway/site">SiteName</a>
          <span class="merchant-badge-tooltip" popover="manual" role="dialog">
            该商家为本站固定合作伙伴。<a href="/partners">了解详情</a>
          </span>
          <span class="merchant-badge-tooltip" popover="manual" role="dialog">
            该商家已赞赏支持本站。<a href="/support">参与赞赏</a>
          </span>
          <span>其他展示文字</span><p class="data-entity-description">真实简介</p>
          <span class="break-all">https://api.example.com</span>
        </td><td>GPT</td><td><a href="https://api.example.com/start">访问</a></td></tr></table>
        """
        listing, = discover_gateway_listings(html)
        self.assertEqual(listing.summary, "真实简介")

    def test_summary_fallback_excludes_hidden_text_buttons_and_standalone_urls(self) -> None:
        html = """
        <table><tr><td>1</td><td>
          <span class="mobile-row-sequence">1</span><a href="/llm-gateway/site">SiteName</a>
          <span class="merchant-badge"><span>合作</span>说明</span>
          <span popover><a href="https://other.example">赞赏</a></span>
          <div role="dialog"><p>免责声明</p></div><button>复制链接</button>
          <span>备用简介</span><span>https://api.example.com</span>
          <a href="https://api.example.com/start">访问 ↗</a>
        </td><td>GPT</td><td>卡</td></tr></table>
        """
        listing, = discover_gateway_listings(html)
        self.assertEqual((listing.summary, listing.host), ("备用简介", "api.example.com"))

    def test_five_column_description_preserves_inline_text_and_site_name(self) -> None:
        html = CARDNAV_LIST_HTML.replace("稳定的统一入口", "LinkAi 提供<strong>稳定</strong>服务")
        listing, = discover_gateway_listings(html)
        self.assertEqual((listing.summary, listing.score), ("LinkAi 提供稳定服务", 263.21))

    def test_detail_discovery_rejects_unsafe_links_before_normalization(self) -> None:
        for href in ('/other/../llm-gateway/one', '/llm-gateway/one?q=1', '/llm-gateway/one#x',
                     'https://user@cardnav.xyz/llm-gateway/one', 'https://cardnav.xyz:8443/llm-gateway/one',
                     'https://other.example/llm-gateway/one'):
            with self.subTest(href=href):
                self.assertEqual(discover_gateway_listings(CARDNAV_LIST_HTML.replace('/llm-gateway/linkai', href)), [])

    def test_detail_keeps_only_priceai_models_and_keeps_price_columns(self) -> None:
        listing = GatewayListing("linkai", "https://cardnav.xyz/llm-gateway/linkai", "linkai.shop", "LinkAi", "", 0)
        row = parse_cardnav_gateway_detail(
            listing,
            CARDNAV_DETAIL_HTML,
            allowed_models={"gpt-5.6-luna"},
            observed_at="2026-08-30T00:00:00Z",
        )

        self.assertEqual(row["normalized_site"], "linkai.shop")
        self.assertEqual(row["metadata_json"]["models"], [{
            "model_id": "gpt-5.6-luna",
            "model_family": "GPT",
            "billing_unit": "$ / 1M tokens",
            "input_price": 2.5,
            "output_price": 15.0,
            "cache_input_price": 0.25,
            "cache_output_price": None,
        }])

    def test_detail_group_column_does_not_shift_units_or_prices(self) -> None:
        listing = GatewayListing("linkai", "https://cardnav.xyz/llm-gateway/linkai", "linkai.shop", "LinkAi", "", 0)
        html = """<table><thead><tr><th>序号</th><th>模型</th><th>分组</th><th>单位</th>
        <th>输入价格 <span>价格仅供参考</span></th><th>输出价格</th><th>缓存读取价格</th><th>缓存写入价格</th></tr></thead>
        <tbody><tr><td>1</td><td>GPT 5.6 Luna</td><td>default <span>""" + "公开分组备注 " * 30 + """</span></td>
        <td>USD / 1M tokens</td><td>2.5</td><td>15</td><td>0.25</td><td>3.125</td></tr></tbody></table>"""
        row = parse_cardnav_gateway_detail(listing, html, allowed_models={"gpt-5.6-luna"}, observed_at="2026-10-27T00:00:00Z")
        self.assertEqual(row["metadata_json"]["models"], [{
            "model_id": "gpt-5.6-luna", "model_family": "GPT", "billing_unit": "USD / 1M tokens",
            "input_price": 2.5, "output_price": 15.0, "cache_input_price": 0.25, "cache_output_price": 3.125,
        }])

    def test_eight_column_detail_ignores_ui_and_keeps_priced_channel(self) -> None:
        html = """
        <table><thead><tr><th>序号</th><th>模型<button>说明</button></th>
          <th>分组<div popover><div>渠道<br>说明</div>仅供参考</div></th>
          <th>单位<span role="tooltip">计费说明</span></th>
          <th>输入价格</th><th>输出价格</th><th>缓存读取价格</th><th>缓存写入价格</th>
        </tr></thead><tbody>
          <tr><td>1</td><td><span class="mobile-row-sequence">1</span>
            <button>claude-opus-5-6</button><span class="merchant-badge-label">推荐</span>
            <button popovertarget="info">详情</button>
            <div id="info" role="dialog"><div><img src="icon.svg">说明</div>更多说明</div></td>
            <td>default</td><td>USD / 1M tokens<span aria-hidden="true">*</span></td>
            <td>2.5<button aria-haspopup="dialog">?</button></td>
            <td>15<button aria-expanded="false">展开</button></td><td>0.25</td><td>3.125</td></tr>
          <tr><td>2</td><td>claude-opus-5.6</td><td>mixed</td><td>USD / composite</td>
            <td>-</td><td>-</td><td>-</td><td>-</td></tr>
          <tr><td>3</td><td><span class="mobile-row-sequence">3</span>MiniMax-M2.5</td>
            <td>default</td><td>USD / 1M tokens</td><td>1</td><td>2</td><td>-</td><td>-</td></tr>
        </tbody></table>
        """
        listing, = discover_gateway_listings(CARDNAV_LIST_HTML)
        row = parse_cardnav_gateway_detail(
            listing, html, allowed_models={"claude-opus-5.6", "minimax-m2.5"}, observed_at="2026-12-30T00:00:00Z",
        )
        self.assertEqual(row["metadata_json"]["models"], [{
            "model_id": "claude-opus-5.6", "model_family": "Claude", "billing_unit": "USD / 1M tokens",
            "input_price": 2.5, "output_price": 15.0, "cache_input_price": 0.25, "cache_output_price": 3.125,
        }, {
            "model_id": "minimax-m2.5", "model_family": "MiniMax", "billing_unit": "USD / 1M tokens",
            "input_price": 1.0, "output_price": 2.0, "cache_input_price": None, "cache_output_price": None,
        }])

    def test_model_version_fallback_requires_full_catalog_match_and_prefers_exact_id(self) -> None:
        listing, = discover_gateway_listings(CARDNAV_LIST_HTML)
        for label, allowed, expected in (
            ("model-1-2", {"model-1-2", "model-1.2"}, ["model-1-2"]),
            ("model-1-2-3", {"model-1.2.3"}, ["model-1.2.3"]),
            ("claude-opus-5-6-20261201", {"claude-opus-5.6"}, []),
            ("other-5-6", {"claude-opus-5.6"}, []),
        ):
            with self.subTest(label=label):
                html = CARDNAV_DETAIL_HTML.replace("GPT  5.6   Luna", label)
                row = parse_cardnav_gateway_detail(
                    listing, html, allowed_models=allowed, observed_at="2026-12-30T00:00:00Z",
                )
                self.assertEqual([model["model_id"] for model in row["metadata_json"]["models"]], expected)

    def test_unpriced_rows_cannot_replace_zero_cache_price_or_add_coverage(self) -> None:
        html = """<table>
          <tr><td>1</td><td>GPT 5.6 Luna</td><td>USD / 1M tokens</td><td>-</td><td>-</td><td>-</td><td>0</td></tr>
          <tr><td>2</td><td>GPT 5.6 Luna</td><td>USD / composite</td><td>-</td><td>-</td><td>-</td><td>-</td></tr>
          <tr><td>3</td><td>Claude Sonnet 4.6</td><td>USD / composite</td><td>-</td><td>-</td><td>-</td><td>-</td></tr>
        </table>"""
        listing, = discover_gateway_listings(CARDNAV_LIST_HTML)
        row = parse_cardnav_gateway_detail(
            listing, html, allowed_models=parse_priceai_standard_models(PRICEAI_MODELS_HTML),
            observed_at="2026-12-30T00:00:00Z",
        )
        self.assertEqual(row["metadata_json"]["models"], [{
            "model_id": "gpt-5.6-luna", "model_family": "GPT", "billing_unit": "USD / 1M tokens",
            "input_price": None, "output_price": None, "cache_input_price": None, "cache_output_price": 0.0,
        }])

    def test_capture_builder_keeps_catalog_raw_but_only_detail_rows_publishable(self) -> None:
        captures = build_cardnav_captures(
            get_source("priceai-transit-models"),
            PRICEAI_MODELS_HTML,
            get_source("cardnav-gateway-details"),
            CARDNAV_LIST_HTML,
            {"https://cardnav.xyz/llm-gateway/linkai": CARDNAV_DETAIL_HTML},
            observed_at="2026-08-30T00:00:00Z",
        )

        self.assertEqual([capture.source["id"] for capture in captures], [
            "priceai-transit-models", "cardnav-gateway-details", "cardnav-gateway-details",
        ])
        self.assertEqual(captures[0].rows, [])
        self.assertEqual(captures[-1].rows[0]["metadata_json"]["models"][0]["model_id"], "gpt-5.6-luna")

    def _build(self, pages, catalog=PRICEAI_MODELS_HTML):
        return build_cardnav_captures(
            get_source('priceai-transit-models'), catalog, get_source('cardnav-gateway-details'),
            ''.join(CARDNAV_LIST_HTML.replace('linkai', slug) for slug in pages),
            {f'https://cardnav.xyz/llm-gateway/{slug}': html for slug, html in pages.items()},
            observed_at='2026-12-22T00:00:00Z',
        )

    def test_empty_catalog_or_no_publishable_details_fails_closed(self) -> None:
        with self.assertRaisesRegex(RuntimeError, 'model catalog'):
            self._build({'one': CARDNAV_DETAIL_HTML}, catalog='<table></table>')
        with self.assertRaisesRegex(RuntimeError, 'no valid'):
            self._build({'one': '<h1>Empty</h1>'})

    def test_empty_unmatched_and_unpriced_details_are_audit_only(self) -> None:
        def prices(first):
            return CARDNAV_DETAIL_HTML.replace('<td>2.5</td><td>15</td><td>0.25</td>',
                                               f'<td>{first}</td><td>-</td><td>-</td>')

        pages = {'empty': '', 'unknown': CARDNAV_DETAIL_HTML.replace('Luna', 'Unknown'),
                 'missing': prices('-'), 'negative': prices('-2'), 'overflow': prices('9' * 350),
                 'malformed': prices('1,2,3'), 'ratio': prices('0.5x'), 'valid': prices('0')}
        captures = self._build(pages)[2:]
        self.assertEqual([capture.body for capture in captures], list(pages.values()))
        self.assertEqual([len(capture.rows) for capture in captures], [0, 0, 0, 0, 0, 0, 1, 1])
        self.assertEqual(captures[-2].rows[0]['metadata_json']['models'][0]['input_price'], 0.5)
        self.assertEqual(captures[-1].rows[0]['metadata_json']['models'][0]['input_price'], 0)

    def test_single_parse_failure_keeps_raw_and_other_valid_site(self) -> None:
        with patch('scripts.crawlee_collection.gateway.parse_cardnav_gateway_detail',
                   side_effect=[ValueError('bad field'), {'metadata_json': {'models': [{'output_price': 1}]}}]):
            captures = self._build({'bad': 'malformed', 'good': CARDNAV_DETAIL_HTML})
        self.assertEqual(captures[2].body, 'malformed')
        self.assertEqual(captures[2].rows, [])
        self.assertEqual(len(captures[3].rows), 1)

    def test_gateway_publisher_writes_all_approved_coverage_and_prices(self) -> None:
        repository = _RecordingRepository()
        row = {
            "record_kind": "gateway_site",
            "source_id": "cardnav-gateway-details",
            "payload": {
                "normalized_site": "linkai.shop",
                "site_name": "LinkAi",
                "observed_at": "2026-08-30T00:00:00Z",
                "metadata_json": {"models": [{
                    "model_id": "gpt-5.6-luna", "model_family": "GPT", "billing_unit": "$ / 1M tokens",
                    "input_price": 2.5, "output_price": 15.0, "cache_input_price": 0.25, "cache_output_price": None,
                }]},
            },
        }

        publisher = PublicPublisher()
        publisher.publish_merged_row(repository, row)
        publisher.rebuild_snapshots(repository, {RecordKind.GATEWAY_SITE})

        statements = "\n".join(sql for sql, _ in repository.executed)
        self.assertIn("gateway_model_coverage", statements)
        self.assertIn("gateway_model_prices", statements)
        self.assertIn("gateway-sites", repository.snapshots)
        self.assertIn("gateway-models", repository.snapshots)

    def test_raw_pipeline_keeps_gateway_model_metadata_for_merge(self) -> None:
        key, payload, state, _ = normalize_raw_observation(
            {"normalized_site": "linkai.shop", "metadata_json": {"models": [{"model_id": "gpt-5.6-luna"}]}},
            {"id": "cardnav-gateway-details", "public_url": "https://cardnav.xyz/llm-gateway"},
            RecordKind.GATEWAY_SITE,
            batch_id="batch-1",
            run_id="run-1",
        )

        self.assertEqual((key, state), ("gateway_site:linkai.shop", "valid"))
        self.assertEqual(payload["metadata_json"]["models"][0]["model_id"], "gpt-5.6-luna")

    def test_gateway_snapshot_exposes_observed_prices_and_detail_metadata(self) -> None:
        repository = _GatewaySnapshotRepository()

        PublicPublisher().rebuild_snapshots(repository, {RecordKind.GATEWAY_SITE})

        site = repository.snapshots["gateway-sites"]["sites"][0]
        model = repository.snapshots["gateway-models"]["models"][0]
        self.assertEqual(site["url"], "https://cardnav.xyz/llm-gateway/linkai")
        self.assertEqual(site["priceCount"], 1)
        self.assertEqual(site["availabilityPercent"], 99.2)
        self.assertEqual(model["priceCount"], 1)


if __name__ == "__main__":
    unittest.main()
