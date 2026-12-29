# December 29 Data Refresh — Production Data-Only Publication QA

Date: 2026-12-29, Asia/Hong_Kong. Result: **production data-only publication and read-only real-browser verification PASS**.

Authorized scope: user-requested data refresh and website update (`howtorunvpsnew.md#9` + `§4.0` data-only VPS sync). No production `dist` upload, no service restart, no `.env` change, no collector/timer installed on VPS, and no `git push`. Pre-existing unrelated sponsor/SEO working-tree edits on `main` were preserved and excluded.

## 1. Local Collection & Explicit Merges

| Source | New batch | Verified result |
|---|---|---|
| PriceAI official API (`priceai-official-api`) | `batch-20261229150314-488345` | 25/25 valid rows (13 priced), 0 failures; explicitly merged → `imported` (`runtime_writes=25`, `skipped_manual=0`) |
| PriceAI card subscriptions (`priceai-card-subscriptions`) | `batch-20261229150801-155865` | 69/69 pages, 913 valid in-stock CNY offers (`16688.store` 394 / `wzyp.cn` 325 / `16688.com.cn` 194), 0 failures; explicitly merged → `imported` (`runtime_writes=913`, `skipped_manual=0`) |
| PriceAI transit (`priceai-transit-api`) | `batch-20261229154146-183653` | 30/30 active gateway sites valid (4 new collected sites: `TIBO`, `77WAI`, `贝贝`, `悟空AI`), 1,329 standard model quotes (`倍率` 1,213 / `CNY / 次` 108 / `CNY / image` 6 / `CNY / video` 2), 0 failures on retry after transient catalog empty error; explicitly merged → `imported` (`runtime_writes=30`, `skipped_manual=0`) |
| Hvoy reference JSON (`hvoyai-awesome-ai-api`) | none (`batch_id: null`) | Upstream `data.json` still returns HTTP 404; zero dirty records persisted; Nov 29 Hvoy snapshot (1,061 rows) preserved |
| CardNav (`cardnav-gateway-details`) | none (`batch_id: null`) | Crawled 441/441 pages with 0 HTTP errors, then failed explicitly (`CardNav: no valid gateway details with standard model prices`); zero dirty records persisted; prior CardNav sites preserved (tracked under open `ISSUE-016`) |

All 58 pre-existing `raw_completed` batches stayed `raw_completed` (exact batch ID set verified identical to preflight baseline). Local `max_allowed_packet` remained `67,108,864` (unchanged). Deployment TEMP-table regression suite (`CARDNAV_DEPLOY_MYSQL_TEST=1 python -B -m unittest discover -s scripts/deploy/tests`): **12/12 PASS**.

Local browser verification (`http://127.0.0.1:3101/`, `ego-browser`): `/`, `/llm-gateway` (624 gateways, `2026-12-29`), `/llm-gateway/tibochatgpt-com` (`TIBO`, 15 models / 15 prices), `/shops` (`1,501` displayed products, `2026-12-29`), `/official-price` (`2026-12-29`), `/ranking-reference?tab=transit` (1,061 Nov 29 Hvoy rows), `/en`, and 390px mobile (`390/390`, 0 overflow) all PASS; local Astro dev server stopped cleanly afterward.

## 2. Production Data-Only Export, Backup, Import & Parity (`206.119.177.74`)

- Pre-import server submission conflict check: **0 conflicts** across all 43 remote-only gateway submissions and 26 remote-only shop submissions (checked ID, slug, 255-char URL prefix, normalized URL, and child rows in replaced tables: `gateway_model_prices=0`, `gateway_model_coverage=0`, `shop_products=0`, `shop_site_model_coverage=0`).
- Exported `public-runtime` 12-table SQL: `6,479,299` bytes, SHA-256 `5931bba3b406dd4aeed36e0c3ce957fbcad77419167fad3766bdd430c8e1fae9`, transaction-wrapped, zero schema DDL or excluded tables.
- Remote pre-import database backup: `/www/wwwroot/ai.lovemoney.live-backups/ailovemoney-20261229-234736.sql.gz` (`18,088,369` bytes), verified with `gzip -t` before import; previous SQL backup pruned after verification; Oct 11 site archive `ai.lovemoney.live-20261011-223927.tar.gz` retained.
- Preservation & isolation verified:
  - All **43** remote-only gateway submissions (SHA-256 `0d678898b28789775e6bc3e3a431269db72a1fbc9d37c731f06300325504b035`) and **26** remote-only shop submissions (SHA-256 `f0a48ebbc483642ba15aa5e369d3603533a37b868fd2936329661e6494a9cf8a`) kept exact full-row fingerprints.
  - All **13** non-public tables kept exact row counts and full content fingerprints (`diffs: {}`).
  - Remote raw records matching the 3 new local batch IDs: `0`.
  - Remote `dist` tree hash unchanged (`12c33a056648eafe12c4c9ae051e6ec2d6a36075d6e19a55da5711b2290eecca`); remote `.env` SHA-256 unchanged (`10c20a9f6792b4ee0546254cabad1f82445d972b6f75f52a37138e4503426b14`).
  - `apache2` & `ai-lovemoney`: `active`; origin HTTP 80: `aigate.live=200`, `ai.lovemoney.live=308`; LikeShop `8086/8090/8095`: all `200`; zero production collector processes or timers.
  - Local temp SQL and remote `/tmp/ailovemoney-data-refresh-ac21c73c4544` removed.

| Production table | Final rows |
|---|---:|
| `gateway_sites` | 667 (624 local + 43 preserved submissions) |
| `shop_sites` | 54 (28 local + 26 preserved submissions) |
| `gateway_model_prices` | 9,082 |
| `gateway_model_coverage` | 9,277 |
| `shop_products` | 1,774 |
| `official_prices` | 37 |
| `public_snapshot_entries` | 11 (11/11 `SHA2(payload, 256)` byte-identical to local) |

## 3. Post-Publish Live Read-Only Verification (`ego-browser` + Public HTTP Probes)

Verified strictly read-only with normal HTTPS certificate validation on default URLs (no cache-busting query params):

- Public HTTP/cache probes (`curl.exe -sI`):
  - `https://aigate.live/` (`200 OK`, `cf-cache-status: UPDATING`)
  - `https://aigate.live/llm-gateway` (`200 OK`, `cf-cache-status: UPDATING`)
  - `https://aigate.live/shops` (`200 OK`, `cf-cache-status: MISS`)
  - `https://aigate.live/official-price` (`200 OK`, `cf-cache-status: MISS`)
  - `https://ai.lovemoney.live/llm-gateway?model=gpt` (`308 Permanent Redirect` → `https://aigate.live/llm-gateway?model=gpt`, `DYNAMIC`)
  - `https://aigate.live/ru/llm-gateway` (`404 Not Found`, `MISS`)
  - LikeShop `http://dtch.yg2022.top:8086/shop/`, `:8090/mobile/`, `:8095/admin/`: all `200 OK` (`text/html`).
- Live Chromium (`ego-browser`) checks — **all PASS**:
  1. `https://aigate.live/`: normal render & navigation.
  2. `https://aigate.live/llm-gateway`: shows `624` gateways & `2026-12-29 15:39:48` refresh timestamp.
  3. `https://aigate.live/llm-gateway/tibochatgpt-com`: new gateway `TIBO` live (`2026-12-29 23:39:48`, 15 models, 15 prices, 93.4% availability, 2.57 s latency).
  4. `https://aigate.live/shops`: shows `1,501` displayed products & `2026-12-29 23:03:54` refresh timestamp.
  5. `https://aigate.live/official-price`: shows `2026-12-29 23:03:09` refresh timestamp.
  6. `https://aigate.live/ranking-reference?tab=transit`: retains all `1,061` Nov 29 Hvoy rows; `tab=prices`: shows `1,402` rows.
  7. `https://aigate.live/guide` & `https://aigate.live/en`: normal render.
  8. `https://ai.lovemoney.live/llm-gateway?model=gpt` → `https://aigate.live/llm-gateway?model=gpt` exact path/query preserved.
  9. `https://aigate.live/ru/llm-gateway` → `404: Not Found`.
  10. 390px mobile (`/`, `/en`, `/llm-gateway`, `/shops`): all `390/390` zero horizontal overflow.

## 4. Open Follow-ups

- `ISSUE-016` remains open: CardNav no longer returned Cloudflare 403 on list/detail requests (441/441 pages returned HTTP 200), but detail price parsing yielded zero valid standard model quotes (`CardNav: no valid gateway details with standard model prices`), indicating upstream detail page markup/data structure change to investigate separately.
- Hvoy `data.json` remains HTTP 404 (Nov 29 reference ranking retained).
- `ISSUE-009` (production canonical/origin TLS) and `ISSUE-010` (full-backup restore byte parity) remain separate open issues.
