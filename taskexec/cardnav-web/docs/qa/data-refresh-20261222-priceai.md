# December 22 PriceAI Transit & Shop Data Refresh — Production Publication QA

Date: 2026-12-22, Asia/Hong_Kong. Result: **production data publication and Step 5 real-browser verification 11/11 PASS**.

Authorized scope: Standard AI Workflow (`tasklist12220740`, merge `b880777ad752130e67ee775cf0db0b78f4ea9124`, local delivery `9df9a4e99346927a7558c81a83cc951d9230d686`) + user-confirmed data-only VPS publish, approved `hziai.cc` URL conflict merge, and `git push origin main`. No production `dist` upload, no service restart, no `.env` change, and no collector/timer installed on VPS. Pre-existing unrelated sponsor/SEO working-tree edits on `main` were preserved and excluded.

## 1. Local Collection & Explicit Merges

| Source | New batch | Verified result |
|---|---|---|
| PriceAI transit (`priceai-transit-api`) | `batch-20261222010102-333186` | 30/30 active gateway sites valid, 1,359 standard model quotes (`倍率` 1,245 / `CNY / 次` 106 / `CNY / image` 6 / `CNY / video` 2), 0 failures; explicitly merged → `imported` (`runtime_writes=30`, `skipped_manual=0`) |
| PriceAI card subscriptions (`priceai-card-subscriptions`) | `batch-20261222010455-007096` | 68/68 product pages, 810 valid in-stock CNY offers (`16688.com.cn` 480 / `wzyp.cn` 324 / `16688.store` 6), 0 failures; explicitly merged → `imported` (`runtime_writes=810`, `skipped_manual=0`) |
| CardNav (`cardnav-gateway-details`) | none (`batch_id: null`) | Explicitly failed with exit code 1 (`CardNav list blocked by upstream challenge (HTTP 403)`); zero dirty records persisted; prior CardNav sites preserved |

All 58 pre-existing `raw_completed` batches stayed `raw_completed`. Local `max_allowed_packet` remained `67,108,864` (unchanged). Crawlee suite: `96/96 PASS`; Deployment TEMP-table suite (`CARDNAV_DEPLOY_MYSQL_TEST=1`): `12/12 PASS`.

## 2. Production Data-Only Export, Backup, Import & Parity (`206.119.177.74`)

- Exported `public-runtime` 12-table SQL: `5,551,465` bytes, SHA-256 `54e650d126b9d6210c1517d4897f8de8c58c025f87a462a2ca8b0c72c0d75eb2`, transaction-wrapped, zero schema DDL or raw tables.
- Remote pre-import database backup: `/www/wwwroot/ai.lovemoney.live-backups/ailovemoney-20261222-170433.sql.gz` (`17,981,167` bytes), verified with `gzip -t` before import; previous SQL backup pruned after verification; Oct 11 site archive `ai.lovemoney.live-20261011-223927.tar.gz` retained.
- Approved URL conflict merge: server-only submission `1b354e59dc218254798afb707704dcebaa2abe7848500a28bd449a534694c4f2` (`slug=hziai`, `url=https://hziai.cc`) replaced by collected `collected-hziai.cc` (`slug=hziai-cc`, detail path `/llm-gateway/hziai-cc`).
- Preservation & isolation verified:
  - Remaining **41** remote-only gateway submissions and **25** remote-only shop submissions kept exact full-row fingerprints and had 0 rows in replaced child tables.
  - All **13** non-public tables kept exact row counts and content fingerprints.
  - Remote raw records matching new local batch IDs: `0`.
  - Remote `dist` tree hash unchanged (`3a2ca363af5577815fb48e3a9c5d14cc31a92598bfd04e923036b46893822128`); remote `.env` SHA-256 unchanged (`10c20a9f6792b4ee0546254cabad1f82445d972b6f75f52a37138e4503426b14`).
  - `apache2` & `ai-lovemoney`: `active`; origin HTTP 80: `aigate.live=200`, `ai.lovemoney.live=308`; LikeShop `8086/8090/8095`: all `200`; zero production collector processes or timers.
  - Local temp SQL and remote `/tmp/ailovemoney-data-refresh-6493b2c194de` removed.

| Production table | Final rows |
|---|---:|
| `gateway_sites` | 661 (620 local + 41 preserved submissions) |
| `shop_sites` | 53 (28 local + 25 preserved submissions) |
| `gateway_model_prices` | 8,907 |
| `gateway_model_coverage` | 9,101 |
| `shop_products` | 1,129 |
| `official_prices` | 37 |
| `public_snapshot_entries` | 11 (11/11 `SHA2(payload,256)` byte-identical to local) |

## 3. Step 5 Post-Publish Real-Browser Verification (Developer, Strictly Read-Only)

Verified by `程序猿 · Astra (smith)` (session `e063723c-5e46-49c0-9673-c2f5c0078047`) using Playwright 1.58.2 / Chromium 145.0.7632.6 with normal HTTPS certificate verification (TLS 1.3), default URLs (no cache-busting params), strictly read-only, deployed SHA `9df9a4e99346927a7558c81a83cc951d9230d686`:

- **11/11 PASS**:
  1. `https://aigate.live/` (`200 UPDATING→HIT`): home & navigation normal, 0 uncaught JS errors.
  2. `https://aigate.live/llm-gateway` (`200 UPDATING`): shows `620` gateways, `346` with prices, refresh time `2026-12-22 00:59:15`.
  3. `https://aigate.live/llm-gateway/api-wenyunai-top` (`200 UPDATING`): `问耘AI`, refreshed `2026-12-22 08:59:15`, `34` prices (`倍率` 0.2).
  4. `https://aigate.live/llm-gateway/hziai-cc` (`200 UPDATING`): `HZ AI` (`hziai.cc`), refreshed `2026-12-22 08:59:15`, `41` models, `42` prices (`倍率` 0.16).
  5. `https://aigate.live/shops` (`200 UPDATING→HIT`): `1,080` displayed products, in-stock CNY prices, refreshed `2026-12-22 09:01:19`.
  6. `https://aigate.live/official-price` (`200 UPDATING→HIT`): retains `grok-ultra` (200 USD) and `alibaba-happyhorse` (0 USD), `2026-12-22 06:17:04`.
  7. `https://aigate.live/ranking-reference?tab=transit` (`200 MISS`, reached by clicking `排名参考` → `中转参考`): retains all `1,061` Hvoy rows dated `2026-11-29` (`2026-11-29T14:43:14Z`); `tab=prices` (`200 MISS`) shows `1,391` rows including `282` updated `2026-12-22`; `/guide` (`200 EXPIRED`) normal.
  8. `https://ai.lovemoney.live/llm-gateway?model=gpt` → `308 DYNAMIC` → `https://aigate.live/llm-gateway?model=gpt` (`200 EXPIRED`), exact path & query preserved.
  9. `https://aigate.live/ru/llm-gateway` → `404 UPDATING`.
  10. Desktop (`1425/1440`) & 390px mobile (`/`, `/en`, `/llm-gateway`, `/shops`, `200 HIT`): real menu tap opens cleanly, `390/390` zero horizontal overflow.
  11. LikeShop HEAD probes (`http://dtch.yg2022.top:8086/shop/`, `:8090/mobile/`, `:8095/admin/`): all `200 text/html`.

## 4. Remaining Open Scope

- ISSUE-016 remains open while CardNav pagination/detail endpoints return Cloudflare HTTP 403 challenge.
- Hvoy `data.json` remains HTTP 404 (Nov 29 reference ranking retained).
- B1 shop limitation: only explicitly in-stock/low-stock offers are imported; existing runtime shop rows are not flipped to out-of-stock.
- ISSUE-009 (production canonical/origin TLS) and ISSUE-010 (full-backup restore byte parity) remain separate open issues.
