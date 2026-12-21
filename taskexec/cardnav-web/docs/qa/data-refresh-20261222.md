# December 22 collection and website data refresh

Date: 2026-12-22, Asia/Hong_Kong. Result: **website publication verified; source refresh partial**.

User request: “更新采集数据并发布”. Applied the maintained `howtorunvpsnew.md` section 9 data-only workflow. No production build upload, restart, collection schedule, new source, or merchant traversal was authorized or performed. Existing sponsor and SEO working-tree edits were preserved and not published.

## Collection and explicit imports

| Source | New batch | Verified result |
|---|---|---|
| PriceAI subscriptions | `batch-20261221221655-526222` | One payload, zero importable records; retained raw, not merged |
| PriceAI official API | `batch-20261221221709-162918` | One payload, 25 valid records, 13 with numeric prices; explicitly imported, 25 processed, zero manual skips |
| PriceAI transit | `batch-20261221221716-756677` | One payload, zero importable records; retained raw, not merged |
| Hvoy JSON | none | Allowlisted `data.json` returned HTTP 404 and was not persisted |
| CardNav details | `batch-20261221221920-246248` | List crawl finished with 37 discovered links; all 37 detail requests returned 403; zero gateway records, not merged |

The five December 12 `raw_completed` batches were older than the 24-hour freshness window and were not merged. All 55 pre-existing `raw_completed` batch IDs kept that status. After this run the local queue is 58 `raw_completed` batches: those 55 plus the three new empty batches above. No worker queue was drained.

Local `max_allowed_packet` was already 67,108,864 for both global and session at the start. It was not raised or lowered.

Official rows observed at `2026-12-21T22:17:04Z`. Priced plans include ChatGPT Plus 20, Claude Pro 20, Grok Plus 8, Grok Premium 30, Grok Super 100, and Grok Ultra 200 USD. Twelve other valid rows have a source price of 0. `official_prices` went from 36 to 37 rows. Gateway, shop, price, and coverage full-table fingerprints were not changed by this import.

## Server export, preservation and verification

Used the existing `export_sql` function and 12-table `public-runtime` allowlist. Final export: 4,119,111 bytes, SHA-256 `a749ff265c1173bfddffba96519a2f3cf5f2b72da00aeeb7747b51934ec48603`. Deployment tests imported that shape into session TEMPORARY tables: 12 passed.

Final checks found no stable-ID, full-URL, 255-character URL-prefix, or slug conflict. The 42 remote-only gateways and 25 remote-only shops had no rows in the replaced child tables. Their full-row fingerprints matched after import. All 13 non-public tables kept both counts and content fingerprints. None of this run's batch IDs exists in remote raw records.

Database backup `ailovemoney-20261222-062551.sql.gz` passed `gzip -t` before import and is retained (17,981,082 bytes). The October 11 site archive remains. The November 29 database backup was removed only after data and browser verification, by the existing one-backup retention. An unrelated vhost file and review directory were preserved.

| Production table | Final rows |
|---|---:|
| gateway_sites | 637 (595 local plus 42 retained submissions) |
| shop_sites | 52 (27 local plus 25 retained submissions) |
| gateway_model_prices | 7,649 |
| gateway_model_coverage | 7,834 |
| shop_products | 327 |
| official_prices | 37 |
| public_snapshot_entries | 11 |

All 11 snapshot keys and `SHA2(payload,256)` hashes match local. `official-prices` and `official-price-catalog` changed with this import. The other nine snapshot hashes match the November 29 publication. Production dist tar hash remains `8b7e412586ce8568e3c0ca4fdf967345ff3f60d0aeece062ea4c1e163958e62f`. The remote `.env` fingerprint is unchanged. No build was uploaded and no service restarted. The run's local SQL, remote SQL, and unique upload directory were removed.

## Browser and service acceptance

- Local managed dev server at `http://127.0.0.1:3101/`, started for this check because `pnpm exec astro dev status` reported no server. Official page shows refresh time `2026-12-21 22:17:04`, `grok-ultra`, and `alibaba-happyhorse`. Gateway list shows 595. English 390px home does not overflow.
- Public HTTPS without certificate bypass: `/`, `/shops`, `/llm-gateway`, `/official-price`, `/model-leaderboard`, and `/guide` return 200. Official page shows Beijing time `2026-12-22 06:17:04`, the new plan, and priced rows such as 20 USD. Gateway list shows 595.
- `https://ai.lovemoney.live/llm-gateway?model=gpt` arrives at `https://aigate.live/llm-gateway?model=gpt`.
- 390px Chinese and English public pages open a menu and do not overflow. Default official URL responded `cf-cache-status: MISS`. No cache-busting parameter or purge was used.
- Apache and AIGATE remain active. Origin HTTP 80 is 200 for the new domain and 308 for the old domain. LikeShop 8086 `/shop/`, 8090 `/mobile/`, and 8095 `/admin/` return 200. No production collector process or timer was observed.

## Tests and remaining scope

Deployment suite: 12 passed with `CARDNAV_DEPLOY_MYSQL_TEST=1` on the final data. No collector or frontend code changed, so the Crawlee suite and frontend build were not rerun.

Hvoy's registered file is no longer in the repository root. This run did not point the collector at another URL. CardNav details are blocked by HTTP 403, and the list did not expand beyond 37 links. ISSUE-016 remains open. Subscription and transit sources still have no importable merchant or gateway rows. ISSUE-009 origin TLS/canonical and ISSUE-010 full-backup restoration parity remain separate open work.

Exact counts, snapshot hashes, and excluded-table fingerprints: [data-refresh-20261222.json](data-refresh-20261222.json).
