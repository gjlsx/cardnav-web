# December 30 Full Release QA — ISSUE-016 CardNav Recovery, Sponsor/SEO, ISSUE-009 URL/TLS & Step 5 Verification

Date: 2026-12-30, Asia/Hong_Kong. Deployed SHA: `f39392d0774d201a1b658045ebc270343c337f80` (`main`, merging `tasklist12300256` via `--no-ff` `d2d5e59`, containing frozen product commits `eda03ad` and `7de5327`).

Result: **all release-scope items (ISSUE-016, Sponsor/SEO, ISSUE-009 URL/origin TLS, CardNav 298-site refresh) PASS**; Step 5 live read-only browser verification surfaced **2 pre-existing issues outside this release's code scope** (recorded transparently as open `ISSUE-017` for `/api/shop-products.json` stale `shop-products-packed` snapshot and a non-blocking `/llm-gateway` list UTC vs detail Beijing 8h display difference).

## 1. Local Code Delivery & CardNav Full Collection

- `tasklist12300256` completed via Standard AI Workflow (2/2 dual-track PASS, archived to `docs/backuptask/tasklist12300256.md`, merged `--no-ff` `d2d5e59`, managed worktree & temporary branch deleted). See [delivery-tasklist12300256.md](delivery-tasklist12300256.md).
- Post-merge local integration checks on `main`:
  - `pnpm test`: **158/158 PASS**
  - `pnpm run typecheck`: **150 files — 0 errors, 0 warnings, 0 hints**
  - `PUBLIC_SITE_URL=https://aigate.live pnpm run build` + `validate_dist_public_urls(Path('dist'))`: **PASS** (0 local URLs in `dist/client/`)
  - `python -B -m unittest discover -s scripts/crawlee_collection/tests`: **99/99 PASS**
  - `CARDNAV_DEPLOY_MYSQL_TEST=1 python -B -m unittest discover -s scripts/deploy/tests -v`: **16/16 PASS** (including real local MySQL TEMPORARY-table regression against final merged data)
- Full CardNav collection (`cardnav-gateway-details` with fixed `gateway.py`):
  - New batch: `batch-20261229193720-089656` (`raw_completed` → explicitly merged via `merge-once --batch` → `imported`, `runtime_writes=296`, `skipped_manual=0`).
  - Verified raw content: **298/298** valid gateway sites with real prices, **10,682** standard model quotes (44 new collected gateways added locally, raising local `gateway_sites` from `624` → `668` and `gateway_model_prices` from `9,082` → `13,349`).
  - All 58 pre-existing `raw_completed` batches stayed `raw_completed` (exact batch ID set verified identical to baseline).

## 2. VPS ISSUE-009 Repair & Full Publication (`206.119.177.74`)

- Config backups saved before changes: `/www/wwwroot/ai.lovemoney.live-backups/issue009-20261230-031953` (`.env.bak` + `ai.lovemoney.live.conf`).
- Origin TLS & Apache (`ISSUE-009`):
  - `certbot certonly --dry-run --webroot -w /var/www/letsencrypt -d aigate.live`: **PASS**.
  - Issued independent Let's Encrypt ECDSA certificate `/etc/letsencrypt/live/aigate.live/fullchain.pem` (`CN=aigate.live`, `SAN: DNS:aigate.live`, valid until `2027-03-29`).
  - Added and enabled `/etc/apache2/sites-available/aigate.live.conf` (`apache2ctl configtest` & `systemctl reload apache2` OK; `apache2ctl -S` explicitly serves `aigate.live` on `:80` and `:443`; LikeShop `8086/8090/8095`, `ai.yg2022.top`, and `tuoke.lovemoney.ink` untouched).
  - Updated only `PUBLIC_SITE_URL` in `/www/wwwroot/ai.lovemoney.live/.env` from `http://127.0.0.1:3101` to `https://aigate.live` (`sha256` changed from `10c20a9f...` to `7796385f...`, all other keys preserved).
- User-approved URL conflict merges (6 same-URL server-only submissions replaced with priced `collected-*` records via standard `REPLACE`):
  - `ai-panel` (`ai-dtok` → `ai-dtok-io`, 4 prices), `AI 百宝箱API` (`ai-xingchikaquan` → `ai-xingchikaquan-work`, 16 prices), `Impact Relay` (`impact-relay` → `impact-relay-com`, 29 prices), `梦幻AI` (`menghuan` → `menghuan-si`, 56 prices), `TokenCamel 骆驼词元` (`tokencamel` → `tokencamel-com`, 48 prices), `Wokey` (`wokey` → `wokey-ai`, 46 prices).
- Standard full publish (`python -B scripts/deploy/publish_ai_lovemoney.py`):
  - Packed `dist` (`2,230,074` bytes, passed `validate_dist_public_urls`) + exported 12-table `public-runtime` SQL (`7,654,037` bytes).
  - Verified pre-deploy backups retained after pruning: `ai.lovemoney.live-20261230-040847.tar.gz` (`54,743,412` bytes) and `ailovemoney-20261230-040847.sql.gz` (`18,164,161` bytes, `gzip -t` PASS). Remote temporary staging removed cleanly.
  - Services `apache2` & `ai-lovemoney`: `active`; `no_collector` / `no_collect_timer`; strict origin probes (no `-k`): `aigate_http80=200`, `aigate_https443=200`, `ai.lovemoney.live http80=308`, `https443=308`, LikeShop `8086/8090/8095` all `200`.

### Post-Publish Database Parity & Origin SEO Verification

| Production table | Final rows | Parity / Preservation |
|---|---:|---|
| `gateway_sites` | 705 | 668 local + 37 preserved remote-only submissions (exact SHA-256 `8c2e2ed4...` match; 6 approved old IDs replaced) |
| `shop_sites` | 54 | 28 local + 26 preserved remote-only submissions (exact SHA-256 `f0a48ebb...` match) |
| `gateway_model_prices` | 13,349 | Exact match with local |
| `gateway_model_coverage` | 13,445 | Exact match with local |
| `shop_products` | 1,774 | Exact match with local |
| `official_prices` | 37 | Exact match with local |
| `public_snapshot_entries` | 11 | **11/11** `SHA2(payload,256)` byte-identical to local |
| 13 excluded tables | unchanged | **0 diffs** across all 13 tables; new local batch raw on remote = `0` |

- Strict origin HTTPS (`--resolve aigate.live:443:127.0.0.1`, no `-k`) verified `https://aigate.live` with **0** occurrences of `127.0.0.1` / `localhost` on: `/`, `/en`, `/llm-gateway`, `/shops`, `/official-price`, `/guide`, `/en/guide`, `/sponsor`, `/en/sponsor`, `/robots.txt`, `/sitemap.xml`, `/sitemap-static.xml`, `/sitemap-guide.xml`, `/sitemap-gateway-sites.xml`, `/llms.txt`.

## 3. Step 5 Post-Publish Read-Only Real-Browser Verification (Developer)

Verified by `程序猿 · Astra (smith)` (session `6d98b2c6-8387-4478-8595-713af06011a9` / Pi `01a2c36c-f948-70fb-bf30-fc7167838884`) using `ego-browser` (normal HTTPS validation, default URLs, strictly read-only, closed space 54 cleanly) + `curl.exe -sI`:

- **Release-scope items PASS (9/11 fully compliant + 2 pre-existing findings recorded)**:
  - `#1` `/` (`200`, `UPDATING→HIT`):「我要赞助」→ `/sponsor`, `canonical`/`og:url`=`https://aigate.live/`, 0 JS errors.
  - `#2` `/llm-gateway` (`200`, `UPDATING→HIT`): `668` gateways, load-more `20→40`→`100`, contains both sampled CardNav sites, `canonical` exact. *Pre-existing display note*: list timestamps render UTC (`2026-12-29 19:19:51`, no tz label) while details render Beijing time (`2026-12-30 03:19:51`, exact 8h offset).
  - `#3` `/llm-gateway/menghuan-si` & `/llm-gateway/wokey-ai` (`200`, `MISS→HIT`): `2026-12-30 03:19:51`, `56`/`46` unique models & quotes, 102/102 rows aligned 7 columns, 0 leading row-number prefixes, `canonical` exact.
  - `#4` `/shops` (`200`, `UPDATING→HIT`): default SSR shows `100/1,501` in-stock products (`2026-12-29 23:03:54`) and exact `canonical`. **Pre-existing bug discovered (`ISSUE-017`)**: clicking "最近刷新" triggers client-side `GET /api/shop-products.json` (`200 MISS→HIT`), which prioritizes `shop-products-packed` (stale Aug 28 snapshot with only `8` products), dropping table rows from `100/1,501` to `8/8`.
  - `#5` `/official-price` (`200`, `UPDATING→HIT`): `2026-12-29 23:03:09` (Beijing), `canonical` exact.
  - `#6` `/sponsor` & `/en/sponsor` (`200`, `MISS→HIT`): titles `赞助与支持 - AIGATE` & `Support & Sponsorship - AIGATE` (single brand suffix), exact `canonical`/`og:url`, radio toggle regular↔yearly (`¥9.9/68/299`↔`¥88/68/2999`), 0 stale numbers, FAQ opens, `/partnership` & `/en/partnership` links exact.
  - `#7` `/ranking-reference?tab=transit` (`200`, `EXPIRED→HIT`): 1,061 Nov 29 Hvoy rows intact; `/guide` & `/en/guide` exact `canonical`, 0 loopback URLs.
  - `#8` `/robots.txt`, `/sitemap.xml`, `/sitemap-static.xml`, `/llms.txt`: all `200`, 100% `https://aigate.live/`, 0 loopback URLs, `/sponsor` & `/en/sponsor` unique (`1` loc each in static sitemap and `1` link each in `llms.txt`).
  - `#9` `https://ai.lovemoney.live/llm-gateway?model=gpt` → `308 DYNAMIC` → `https://aigate.live/llm-gateway?model=gpt` (`200`); `/ru/llm-gateway` → `404`.
  - `#10` 390px mobile (`/`, `/en`, `/llm-gateway`, `/shops`, `/sponsor`, `/en/sponsor`): all `390/390`, 0 overflow, mobile menu opens `false→true` (`0→10` links), 0 JS errors.
  - `#11` LikeShop `8086/8090/8095`: all `200 OK`.
