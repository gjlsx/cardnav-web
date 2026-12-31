# January 1, 2027 Data Refresh — Production Data-Only Publication QA

Date: 2027-01-01, Asia/Hong_Kong. Result: **production data-only publication and read-only real-browser verification PASS**.

Authorized scope: user-requested data collection, local merge, and §4.0 data-only VPS public-data sync (`howtorunvpsnew.md#9` + `§4.0`), plus documentation update recording that co-hosted **LikeShop (`dtch.yg2022.top`, ports `8086 / 8090 / 8095`) has been retired by the user and should no longer be checked or maintained**. No production `dist` upload, no service restart, no `.env` change, no collector/timer installed on VPS, no code edits, and no `git push`.

## 1. Local Collection & Explicit Merges

| Source | New batch | Verified result |
|---|---|---|
| PriceAI official API (`priceai-official-api`) | `batch-20261231164120-180524` | 1 payload, 25/25 valid rows (13 priced), 0 failures; explicitly merged → `imported` (`runtime_writes=25`, `skipped_manual=0`) |
| PriceAI card subscriptions (`priceai-card-subscriptions`) | `batch-20261231164358-358264` | 69/69 detail pages (70 payloads), 838 valid in-stock CNY offers, 0 failures; explicitly merged → `imported` (`runtime_writes=838`, `skipped_manual=0`) |
| PriceAI transit (`priceai-transit-api`) | `batch-20261231164534-458135` | 30/30 detail pages (32 payloads), 30 valid gateway sites, 1,379 standard model quotes (`倍率` 1,246 / `CNY / 次` 125 / `CNY / image` 6 / `CNY / video` 2), 0 bad prices/models, 0 failures; explicitly merged → `imported` (`runtime_writes=30`, `skipped_manual=0`) |
| CardNav (`cardnav-gateway-details`) | `batch-20261231171743-828293` | 443/443 detail pages (445 payloads, 0 HTTP failures, runtime 31m02s), 299 valid gateway sites, 10,729 standard model quotes (primarily `USD / 1M tokens` 9,283, `USD / 次` 460, `倍率` 298, `CNY / 1M tokens` 241, `USD / image` 146; four-column prices & units spot-checked, 0 bad prices/models); explicitly merged → `imported` (`runtime_writes=297`, `skipped_manual=0`) |
| Hvoy reference JSON (`hvoyai-awesome-ai-api`) | none (`batch_id: null`) | Upstream `data.json` still returns HTTP 404; zero dirty records persisted; 2026-11-29 Hvoy snapshot (1,061 rows) retained |

- Historical queue protection: all **58** pre-existing `raw_completed` batch IDs remained 100% identical to preflight baseline.
- Local MySQL `max_allowed_packet` was already `67,108,864` (64 MiB) and left unchanged.
- Deployment TEMP-table regression suite (`CARDNAV_DEPLOY_MYSQL_TEST=1 python -B -m unittest discover -s scripts/deploy/tests -v`): **16/16 PASS** (4.288 s).
- Local browser verification (`http://127.0.0.1:3101/`, `ego-browser`): `/`, `/llm-gateway` (674 gateways, 412 priced, `2027-01-01 00:45:51`), `/llm-gateway/newapi-prorisehub-com` (`2027-01-01 00:45:51`), `/shops` & `/api/shop-products.json` (`pLen=pc=ipc=1712`, `l=1798735291000` / `2027-01-01 00:41:31`), `/official-price` (`2027-01-01 00:41:15`), `/ranking-reference?tab=transit` (`2026-11-29`) & `tab=prices`, `/en/llm-gateway`, and 390px mobile zh/en (`390/390`, 0 overflow) all PASS; tabs closed via `task.finish({ keep: [] })` and local Astro dev server stopped.

## 2. Production Data-Only Export, Backup, Import & Parity (`206.119.177.74`)

- Pre-import conflict check (preflight + immediate pre-write recheck): **0 conflicts** across all **40** remote-only gateway submissions and **26** remote-only shop submissions (checked `site_id`/`id`, `slug`, exact URL, 255-char URL prefix, normalized URL, and child rows in replaced tables: `0` child rows).
- Exported `public-runtime` 12-table SQL: `8,182,705` bytes, transaction-wrapped, zero schema DDL or non-public tables.
- Remote pre-import database backup: `/www/wwwroot/ai.lovemoney.live-backups/ailovemoney-20270101-012952.sql.gz` (`18,247,801` bytes), verified with `gzip -t` before import; previous SQL backup pruned after post-import verification; Dec 30 site archive `ai.lovemoney.live-20261230-045152.tar.gz` retained.
- Preservation & isolation verified:
  - All **40** remote-only gateway submissions and **26** remote-only shop submissions kept exact row content fingerprints (`gw_preserved_diffs: {}`, `shop_preserved_diffs: {}`).
  - All **13** non-public tables kept exact row counts and full content fingerprints (`excl_diffs: {}`).
  - New local batch IDs present in remote `collection_batches`: `[]` (0 remote raw uploaded).
  - Remote `dist` tree hash unchanged (`d9992a38d533848baa9cd467cb92c708918befe4e8e922a0a96794ca401345c4`); remote `.env` SHA-256 unchanged (`7796385f9649bb1f5c8a5c6fd63af15b3817b36f8e5f5a282bf1dfc6633ad4ef`).
  - `apache2` & `ai-lovemoney`: `active`; origin probes: `aigate.live` 80=`200`, 443=`200`, `ai.lovemoney.live` 443=`308`; zero production collector processes or timers.
  - Cleanup: local temp SQL and remote `/tmp/ailovemoney-data-refresh-6f3c6c4714cc` removed (`cleanup_errors: []`).

| Production table | Final rows |
|---|---:|
| `gateway_sites` | 714 (674 local + 40 preserved submissions) |
| `shop_sites` | 54 (28 local + 26 preserved submissions) |
| `gateway_model_prices` | 13,601 |
| `gateway_model_coverage` | 13,697 |
| `shop_products` | 2,084 |
| `official_prices` | 37 |
| `public_snapshot_entries` | 11 (11/11 `SHA2(payload, 256)` byte-identical to local) |

Updated snapshots (4 of 11 changed; 7 unchanged; all 11 verified byte-identical on VPS):
- `gateway-models`: `d401c6675256e7ea20fa82c6187dcb4b7c62566d8dde399043a5b4c5f4d1026f`
- `gateway-sites`: `396faed77d67993ec21955196ca6bbb2b82d214d54e27db48d287a0274d98c3c`
- `official-prices`: `cd0704504f39c19735a8f750b1e78cdbe7f3ce2f502177076cb703abd4196275`
- `shop-products`: `dbb2dc739fea60c05b46ba94b81941269abc45a2d582871327101a7819d2081a`

## 3. Post-Publish Live Read-Only Verification (`ego-browser` + Public HTTP Probes)

- Public HTTP/cache probes (`curl.exe -sI`, normal TLS validation, default URLs):
  - `https://aigate.live/` (`200 OK`, `cf-cache-status: EXPIRED`)
  - `https://aigate.live/llm-gateway` (`200 OK`, `cf-cache-status: MISS`)
  - `https://aigate.live/shops` (`200 OK`, `cf-cache-status: EXPIRED`)
  - `https://aigate.live/official-price` (`200 OK`, `cf-cache-status: MISS`)
  - `https://aigate.live/api/shop-products.json` (`200 OK`, `cf-cache-status: MISS`)
  - `https://aigate.live/ru` (`404 Not Found`, `cf-cache-status: MISS`)
  - `https://ai.lovemoney.live/llm-gateway?model=gpt` (`308 Permanent Redirect` → `https://aigate.live/llm-gateway?model=gpt`, `DYNAMIC`)
- Live Chromium (`ego-browser`) read-only checks — **all PASS**:
  1. `https://aigate.live/`: normal render, shows `2027-01-01 00:41:31`.
  2. `https://aigate.live/llm-gateway`: shows `674` gateways, `412` priced, `104` models, timestamps `2027-01-01 00:45:51` / `00:44:05`.
  3. `https://aigate.live/llm-gateway/newapi-prorisehub-com`: detail renders with `2027-01-01 00:45:51` (892 models / 2,259 prices).
  4. `https://aigate.live/shops` & `/api/shop-products.json`: `cf-cache-status: HIT`, `pLen=pc=ipc=1712`, `l=1798735291000` (`2027-01-01 00:41:31`).
  5. `https://aigate.live/official-price`: shows `2027-01-01 00:41:15`.
  6. `https://aigate.live/ranking-reference?tab=transit` (`2026-11-29` Hvoy preserved), `tab=prices`, `/model-leaderboard`, `/guide`, `/en/llm-gateway`: all normal.
  7. `https://ai.lovemoney.live/llm-gateway?model=gpt` → redirected to `https://aigate.live/llm-gateway?model=gpt` (389 filtered GPT gateways).
  8. 390px mobile zh/en (`/llm-gateway`, `/en/shops`): `390/390`, 0 horizontal overflow. Tabs closed cleanly.

## 4. Operational Notes & Follow-ups

- **LikeShop retirement recorded**: Preflight observed ports `8086 / 8090 / 8095` not listening on `206.119.177.74`. User confirmed LikeShop (`dtch.yg2022.top`) has been shut down and will not be reinstalled; documented in `howtorunvpsnew.md`, `docs/CURRENT_STATUS.md`, and `README.md` so future refreshes and verifications ignore LikeShop ports. Note that `scripts/deploy/publish_ai_lovemoney.py` still contains legacy 8086/8090/8095 probes — remove them in a scoped code change before the next full code deployment via that script.
- Hvoy `data.json` remains HTTP 404 (2026-11-29 reference ranking retained).
- `ISSUE-010` (full-backup restore byte parity) remains an independent open issue.
