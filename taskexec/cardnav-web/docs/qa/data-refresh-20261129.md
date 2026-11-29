# November 29 collection and website data refresh

Date: 2026-11-29, Asia/Hong_Kong. Result: **website publication verified; source refresh partial**.

User request: “update and renew 采集数据 and 更新网站”. Applied the maintained `howtorunvpsnew.md` section 9 data-only workflow. No production build upload, restart, collection schedule, new source or merchant traversal was authorized or performed. Existing sponsor/SEO working-tree edits were preserved.

## Collection and explicit imports

| Source | New batch | Verified result |
|---|---|---|
| PriceAI subscriptions | `batch-20261129144240-182248` | One payload, zero importable records; retained raw, not merged |
| PriceAI official API | `batch-20261129144258-464322` | One payload, 24 valid records, 12 with numeric prices; explicitly imported, 24 processed, zero manual skips |
| PriceAI transit | `batch-20261129144309-675009` | One payload, zero importable records; retained raw, not merged |
| Hvoy JSON | `batch-20261129144320-872560` | One payload, 1,061 valid reference records; explicitly imported, 1,061 processed, zero manual skips |
| CardNav details | `batch-20261129144827-319984` | Two payloads, zero gateway records after exhausted list retries; marked failed and never merged |

The corrected CardNav CLI attempt encountered a normal-button click timeout and was stopped before persistence. Its owned browser/process tree was stopped and the wrapper restored MySQL packet settings. Mouse and keyboard diagnostics also timed out after the first deferred page loaded. No login, CAPTCHA or access-control bypass was attempted. The timeout/error-reporting repair and remaining upstream limitation are tracked in [ISSUE-016](../issues/ISSUE-016.md).

Exactly 1,085 valid new records were processed through the existing explicit `merge-once --batch` CLI, sequentially. All 81 pre-existing local batch IDs retained their original statuses, including all 48 pre-existing `raw_completed` batches (46 older batches and two zero-row November 20 batches). No worker queue was drained. The failed new CardNav batch is isolated from that queue. Gateway entity/price/coverage and shop entity/product full-table fingerprints are unchanged locally, so missing source results did not erase or falsely refresh old data.

Each capture wrapper raised the local packet limit from 4,194,304 to 67,108,864 and restored it in `finally`. Final fresh connection: both global/session = 4,194,304. The first wrapper's console encoding failed after the subscription capture had already persisted; its JSON result was recovered from the local log, and that source was not recrawled.

## Server export, preservation and verification

Used the existing `export_sql` function and 12-table `public-runtime` allowlist, with transaction boundaries and no schema DDL or raw/audit tables. Final export: 4,117,963 bytes, SHA-256 `16425c8343409da031f6b2155155553c3f63d31cbb53013fed753d5e540fc869`. Final-data deployment tests imported into actual session TEMPORARY tables, including rollback/idempotency and snapshot-byte checks.

Preflight verified column order, unique/primary index definitions and InnoDB engines. Final checks found no stable-ID, URL/index-prefix, canonical-URL or slug conflict. The 20 remote-only gateways and 19 remote-only shops had no independently retained records in the four replaceable child tables. All 39 submission rows retained their full-row fingerprints after import. All 13 non-public tables retained both counts and content fingerprints, including 5,341 historical remote raw records. None of this run's batches exists on the server.

Database backup `ailovemoney-20261129-225710.sql.gz` passed `gzip -t` before import and is retained (17,973,606 bytes). The October 11 site archive remains. Only prior matching database backups were pruned after successful data/browser verification; an unrelated existing vhost backup was preserved.

| Production table | Final rows |
|---|---:|
| gateway_sites | 615 (595 local plus 20 retained submissions) |
| shop_sites | 46 (27 local plus 19 retained submissions) |
| gateway_model_prices | 7,649 |
| gateway_model_coverage | 7,834 |
| shop_products | 327 |
| official_prices | 36 |
| public_snapshot_entries | 11 |

All 11 snapshot keys and `SHA2(payload,256)` hashes match local byte-for-byte. Production dist hash remains `33085b54a77082b36a604e75a56566c94e85301052650a6baf7ce27b951c7b1a`; the remote `.env` fingerprint is unchanged. No build was uploaded and no service restarted. The run's local SQL, remote SQL and unique upload directory were removed; connections closed.

## Browser and service acceptance

- Actual local managed dev server at `http://127.0.0.1:3101/`, checked with `pnpm exec astro dev status`. Navigated home → gateway list → detail, exercised load-more, inspected shops/official/model-reference/help and 390px English, and opened the Chinese mobile menu. Hvoy reference rows show `2026-11-29T14:43:14Z`.
- Actual public browser, normal HTTPS: home → ranking reference → transit tab shows 1,061 rows and the new observation time. The default official page shows November 29. Default gateway shows 595 and the existing November 20 detail prices; product page displays 302 products from 327 stored rows.
- Public gateway site-specific pagination selector verifies 20 → 40 rows and “当前显示 40 / 595 个”. Detail `/llm-gateway/adgql-kukuai-fyi` shows existing four-direction prices in `USD / 1M tokens`. Earlier generic table row counts also included hidden model rows; those counts are not used as the pagination acceptance evidence.
- `/`, `/shops`, `/llm-gateway`, `/official-price`, `/model-leaderboard`, `/guide` render successfully in the actual public browser. Checked default URLs; no cache-busting parameter or purge was used. Main-page responses observed `cf-cache-status: MISS`.
- 390×844 public zh/en menus open and show their respective navigation text without document overflow. Old-domain `/llm-gateway?model=gpt` arrives at the new domain with path/query intact.
- Apache and AIGATE active; new-domain origin HTTP 80 = 200, old-domain = 308. Origin HTTPS routing probes with `-k` = 200/308, which do not establish origin certificate validity. LikeShop 8086 `/shop/`, 8090 `/mobile/`, 8095 `/admin/` = 200. No matching production collector process or timer was observed.

## Tests and remaining scope

Crawlee suite: 49 passed, including two regressions observed failing before their changes. Deployment suite: 12 passed with `CARDNAV_DEPLOY_MYSQL_TEST=1` on the final data. No frontend code was published, so no new frontend build is claimed.

CardNav remains unavailable for complete automated pagination this run; its existing entity and price data is retained. Subscription and transit sources yielded no importable records, so shop products and those transit prices were not refreshed. Historical model-performance/App Store samples were not recaptured. ISSUE-009 origin TLS/canonical and ISSUE-010 full-backup restoration parity remain separate open work. ISSUE-016 remains open for the upstream interaction failure; its local guard tests passing do not mean full CardNav capture passed.

Exact counts, snapshot/excluded-table hashes, backup and cleanup summary: [data-refresh-20261129.json](data-refresh-20261129.json).
