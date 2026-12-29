---
scope: cardnav-web
updated_at: 2026-12-29 23:55 Asia/Hong_Kong
timezone: Asia/Hong_Kong
tags: [aigate, roadmap, collection, deploy, taskexec]
summary: December 29 data-only refresh published to production (206.119.177.74) with 0 server conflicts. Production now has 667 gateways (624 local + 43 preserved submissions; 4 new collected PriceAI gateways), 54 shops (28 local + 26 preserved submissions), 9,082 gateway prices, 9,277 coverage rows, 1,774 shop products (1,501 displayed), 37 official prices, and 11/11 byte-identical snapshots. CardNav crawled 441/441 pages but parsed 0 valid standard-model details (ISSUE-016 open); Hvoy data.json remains 404 (Nov 29 retained). Production dist/env unchanged; live ego-browser and LikeShop checks PASS.
---

# Current Status

## Current product and approved direction

- Brand/domain: **AIGATE**, [aigate.live](https://aigate.live/). Latest release 2026-10-11: actual public Chrome HTTPS pages returned 200; legacy `/llm-gateway?model=gpt` arrived on the new domain with path/query preserved. Removed Russian dynamic/prerendered paths returned 404. Direct-origin new-domain certificate failure remains separate from successful public-browser HTTPS evidence.
- Product goal: credible AI purchasing decisions and measurable referrals. SEO/GEO are acquisition methods.
- Monetization order: fixed sponsorship, labeled paid placement and advertising; then referrals to specified operator-owned gateway/commercial sites with affiliation disclosure.
- Organic ranking and scoring remain independent of sponsorship or ownership. Gateway natural/sponsored split from tasklist09122137 is now deployed and locally/production verified within available data; no real sponsor=true gateway exists for browser branch coverage. Transparent composite scoring remains a direction, with formula/evidence still pending.
- Priority innovations: purchasing assistant and merchant growth system. The primary metric is weekly qualified outbound-referral users after a credible comparison.
- Current documents: [PRODUCT_STRATEGY](PRODUCT_STRATEGY.md) and [ROADMAP](ROADMAP.md). The historical August 31 strategy and combined roadmap were consolidated and removed by user request; Git retains their history.
- September 8–9 review preserves those decisions: M0 minimum measurement and M1 core trust may progress together, while full scores and growth evidence are separate outputs. Qualified official-site referrals count equally; fixed sponsorship needs review, expiry/pause and delivery checks. [Design review](../taskexec/cardnav-web/docs/issues/ISSUE-005.md)

- September 10 sequencing clarification: external leaderboard references first, open-source self-tests afterward; scoring remains a product requirement. Competitor parity plus focused differentiators, first-party measurement and attributed external platform aggregates are recorded in the two canonical documents.
- September 10 code review corrected the local measurement's Hong Kong day boundary, concurrent idempotency, consented channel/outbound events, report aggregation and retention cleanup. The repair is tracked in [ISSUE-006](../taskexec/cardnav-web/docs/issues/ISSUE-006.md); it does not enable telemetry or create a real baseline.

## Implemented foundation and remaining gaps

- October 5 existing-page SEO/GEO review/refactor is complete: safe HTML JSON, filtered shop SSR/ItemList parity, recoverable API errors, bilingual discovery entrances, valid sitemap dates and WebPage semantics. Node 156/156, typecheck/build, nine actual no-JS/enhanced page variants, desktop/mobile/API failure-retry and the actual built server passed. Published October 11; public no-JS product/ItemList parity passed. The refactor added no ranking formula, collection/import or telemetry. English ranking-reference content remains mostly Chinese. [ISSUE-012 QA](../taskexec/cardnav-web/docs/qa/issue012.md)
- Current source/build language scope: only Chinese and English, following the user's October 5 removal request. Russian translations, content, menus and SEO discovery entries are removed. The October 5 local verification passed Node 137/137, typecheck/build, real desktop/mobile bilingual navigation and discovery endpoints. **Published October 11**; old Russian dynamic and prerendered paths now return 404 in production. Earlier three-language release evidence below is historical. [ISSUE-011 QA](../taskexec/cardnav-web/docs/qa/issue011.md)
- Public surfaces: standard-SKU shops, gateway/model details, official subscription references, ranking-reference tabs, help/tools, cooperation/submission, sponsor and community entries. Chinese/English/Russian gateway switching and desktop/390px layouts passed actual local/public browser checks on October 5; some English/Russian reference copy remains Chinese.
- September 3 added a shared back-to-top control and refreshed the allowlisted data through the existing local raw → merge/import → runtime/snapshot lifecycle.
- Gateway natural/sponsored ranking separation is implemented; existing sponsor pinning and partial Umami/search/click events remain reusable. They do not prove complete trust governance, qualified referral attribution, advertiser billing, recurring revenue or a merchant analytics system.
- No verified traffic/Search Console baseline, GEO citation trend, new composite-score method, owned-site asset list or revenue baseline is recorded. These remain ROADMAP M0-M7 work.
- READMEs and current data/deployment docs align with the approved documents. Historical technical plans are explicitly marked as such; old checkboxes and brand wording are not active execution instructions. Routine deployment excludes sample seed.

## Runtime boundaries and entry points

- Local site: http://127.0.0.1:3101/; check managed state with `pnpm exec astro dev status` before browser validation.
- Tracked collector CLI: `python -m scripts.crawlee_collection check-config`; [collector commands](../scripts/crawlee_collection/README.md).
- Tracked GUI: `python -B scripts/crawlee_collection/gui.py`; it invokes the same CLI. Legacy console: `python scripts/collection/gui.py`.
- MySQL database: ailovemoney; settings only from local .env MYSQL_* values. No secrets in docs or task evidence.
- Exact approved sources feed existing raw tables; explicit local singleton/serial merge/import writes runtime tables and snapshots. All operational controls use catch.config; no arbitrary source URLs.
- 当前运营节奏：每天一次，由本机 GUI 或同一 CLI 手动选择批准模块运行；核对 raw 结果后再显式执行对应 batch 的 merge/import。不得据此启用 `--loop`、计划任务、生产采集器或并行 worker。
- Single-worker operation is a required constraint. The current worker guard is process-local, not proof of cross-process exclusion; do not launch simultaneous import commands. Default-off configuration does not block explicitly invoked CLI collection/import.
- Production serves public data and does not run a collector/scheduler. LikeShop ports 8086/8090/8095 stay isolated. Public browser routes do not collect or write collection data.
- Source facts, upstream ranks, editorial judgment and sponsorship are distinct. Do not present upstream rank or initial score 50 as a newly verified AIGATE score.

## Latest verified data sync — 2026-12-29 (PriceAI official, shops & transit)

- Data-only refresh through the standard local raw → explicit merge → 12-table `public-runtime` export (`howtorunvpsnew.md#9` + `§4.0`). No production `dist` upload, restart, `.env` edit, collector/timer, or `git push`. Pre-existing unrelated sponsor/SEO working-tree edits on `main` were preserved.
- Explicitly imported three new verified batches: `batch-20261229150314-488345` (`priceai-official-api`, 25 valid rows / 13 priced), `batch-20261229150801-155865` (`priceai-card-subscriptions`, 913 valid in-stock CNY offers across 69 pages), and `batch-20261229154146-183653` (`priceai-transit-api`, 30 active gateways / 1,329 standard model quotes, including 4 new collected sites `TIBO`, `77WAI`, `贝贝`, `悟空AI`). All 58 pre-existing `raw_completed` batches stayed untouched. `hvoyai-awesome-ai-api` remained HTTP 404 (Nov 29 snapshot retained); `cardnav-gateway-details` crawled 441/441 pages with 0 HTTP errors but parsed zero valid standard-model details (explicit failure, no dirty batch; `ISSUE-016` open).
- Production (`206.119.177.74`, backup `ailovemoney-20261229-234736.sql.gz` gzip-tested and retained alongside Oct 11 site archive; Deployment TEMP-table tests `12/12 PASS`): **0 conflicts**; **667 gateways** (624 local + 43 preserved submissions), **54 shops** (28 local + 26 preserved submissions), **9,082 gateway prices**, **9,277 coverage rows**, **1,774 shop products**, **37 official prices**, and **11/11 byte-identical snapshots**. All 13 excluded tables, remote `dist` hash, and `.env` hash are unchanged.
- Live read-only `ego-browser` & HTTP probes on `https://aigate.live` PASS (`/llm-gateway` 624 & `2026-12-29`, `/llm-gateway/tibochatgpt-com` 15 models/prices, `/shops` 1,501 displayed & `2026-12-29`, `/official-price` `2026-12-29`, `/ranking-reference?tab=transit` 1,061 Nov 29 rows & `tab=prices` 1,402 rows, old-domain 308 redirect, `/ru` 404, 390px zh/en 0 overflow, LikeShop 8086/8090/8095 all 200). [Data refresh QA](../taskexec/cardnav-web/docs/qa/data-refresh-20261229.md).

## Historical collector upgrade & data sync — 2026-12-22 (PriceAI one-level details)

- Completed under `tasklist12220740` (Standard AI Workflow, `--no-ff` merge `b880777`, Crawlee `96/96 PASS`, Deployment TEMP-table `12/12 PASS`): adapted CardNav 4-column list parsing & explicit Cloudflare 403/challenge detection without bypass, and enabled same-origin one-level detail collection for `priceai-transit-api` (`/api-transit/<slug>`) and `priceai-card-subscriptions` (`/products/<slug>`).
- Explicitly imported `batch-20261222010102-333186` (`priceai-transit-api`: 30 active gateways, 1,359 standard model quotes) and `batch-20261222010455-007096` (`priceai-card-subscriptions`: 810 valid in-stock CNY offers). All 58 pre-existing `raw_completed` batches stayed untouched. `cardnav-gateway-details` failed explicitly with HTTP 403 upstream challenge (no dirty batch); prior CardNav data and Nov 29 Hvoy snapshot stayed intact.
- Data-only VPS publication verified (`206.119.177.74`, backup `ailovemoney-20261222-170433.sql.gz` gzip-tested and retained alongside Oct 11 site archive): production has **661 gateways** (620 local + 41 preserved submissions; approved `hziai.cc` merged to `collected-hziai.cc` / `/llm-gateway/hziai-cc`), **53 shops** (28 local + 25 preserved submissions), **8,907 gateway prices**, **9,101 coverage rows**, **1,129 shop products**, **37 official prices**, and **11/11 byte-identical snapshots**. All 13 excluded tables, remote `dist` hash, and `.env` are unchanged; no service restart.
- Step 5 real Chromium browser checks on `https://aigate.live` passed **11/11** (`/`, `/llm-gateway` showing 620 & 2026-12-22, `/llm-gateway/api-wenyunai-top` 34 quotes, `/llm-gateway/hziai-cc` 42 quotes, `/shops` 1,080 products & 2026-12-22, `/official-price`, `/ranking-reference?tab=transit` 1,061 Nov 29 Hvoy rows & `tab=prices` 1,391 rows, old-domain 308 redirect, `/ru` 404, 390px zh/en menus & 0 overflow, LikeShop 8086/8090/8095 all 200). [Publish QA](../taskexec/cardnav-web/docs/qa/data-refresh-20261222-priceai.md) · [Delivery](../taskexec/cardnav-web/docs/qa/delivery-tasklist12220740.md).

## Historical partial-source refresh and verified data sync — 2026-12-22 (morning official API)

- Data-only refresh through the standard local raw → explicit merge → public-runtime export. No production build, restart, collector, or new source URL. Unrelated sponsor and SEO working-tree edits were not published.
- Imported only official API batch `batch-20261221221709-162918` (25 valid rows, 13 with numeric prices, 25 processed, zero manual skips). Official prices are now 37. Subscription batch `batch-20261221221655-526222` and transit batch `batch-20261221221716-756677` had no importable rows and were not merged.
- Hvoy `data.json` returned HTTP 404 and was not persisted. The November 29 Hvoy snapshot remains. CardNav list discovery stopped at 37 links and every detail request returned 403; empty batch `batch-20261221221920-246248` was not merged. Gateway prices, coverage, and shops keep their prior fingerprints. ISSUE-016 remains open.
- The five December 12 raw batches stayed `raw_completed`. All 55 pre-existing `raw_completed` batch IDs are unchanged. Local packet size was already 64 MiB and was left there.
- Production: 637 gateways (595 local plus 42 preserved submissions), 52 shops (27 local plus 25 submissions), 327 products, 7,649 prices, 7,834 coverage rows, 37 official prices, and 11 snapshots. All snapshot bytes match local. No URL, 255-character URL-prefix, or slug conflict. The remote-only submissions have no child rows in the replaced tables. All 13 excluded tables and the remote `.env` fingerprint are unchanged. None of this run's batches exists on the server. Dist hash is unchanged.
- Public browser shows official data refreshed at Beijing time 2026-12-22 06:17:04, including `alibaba-happyhorse` and `grok-ultra`. Gateway list still shows 595. Main routes, old-domain path/query redirect, and 390px zh/en passed. LikeShop ports remain 200. Default official URL returned `cf-cache-status: MISS`. Backup `ailovemoney-20261222-062551.sql.gz` passed gzip verification. [QA](../taskexec/cardnav-web/docs/qa/data-refresh-20261222.md).

## Historical partial-source refresh and verified data sync — 2026-11-29

- Imported only the explicit new official API batch `batch-20261129144258-464322` (24 valid rows, 12 priced) and Hvoy batch `batch-20261129144320-872560` (1,061 reference rows). All 81 pre-existing batch statuses, including 48 pending raw batches, are unchanged.
- CardNav exhausted list retries and then normal pagination clicks timed out on recollection. The empty batch `batch-20261129144827-319984` is isolated as failed; the subsequent attempt stopped before persistence. No CardNav rows were imported. The bounded list-handler/error-reporting changes pass regression tests, but [ISSUE-016](../taskexec/cardnav-web/docs/issues/ISSUE-016.md) remains open for the actual upstream interaction problem. Subscription and transit sources again had no importable records. Gateway prices/coverage and shop data retain their prior fingerprints and dates.
- Production: 615 gateways (595 local plus 20 preserved submissions), 46 shops (27 local plus 19 submissions), 327 products, 7,649 prices, 7,834 coverage rows, 36 official prices and 11 snapshots. All snapshot bytes match local; all 39 server-only submissions and all 13 excluded-table content fingerprints are preserved. No new raw was uploaded. Dist and `.env` hashes are unchanged; no restart.
- Public browser shows 1,061 Hvoy rows dated November 29 and refreshed official data. Main routes, gateway detail, site pagination 20→40, old-domain path/query redirect and 390px zh/en menus passed. LikeShop ports remain 200 and services active. Crawlee 49 and real-TEMP-table deployment 12 tests passed. No new frontend build is claimed.
- Backup `ailovemoney-20261129-225710.sql.gz` verified and retained alongside the October 11 site archive. This run's SQL/staging removed, connections closed and packet limit restored to 4 MiB. [QA and limitations](../taskexec/cardnav-web/docs/qa/data-refresh-20261129.md).

## Historical verified data refresh — 2026-11-20

- User-authorized data-only refresh completed through local raw, explicit merge/import, and the existing 12-table public-runtime export. Imported batches: official API `batch-20261120133438-444729` (25 rows), Hvoy `batch-20261120132150-063616` (1,040 rows), and corrected CardNav `batch-20261120141721-975991` (474 details, 258 priced sites). The 46 historical `raw_completed` batches were not merged. Subscription and transit pages were saved but had no importable merchant or gateway rows, so shop data and historical transit prices were not replaced.
- Production has 602 gateway entities (595 local plus seven preserved submissions), 41 shops (27 local plus 14 submissions), 327 products, 7,649 gateway prices, 7,834 coverage rows, 36 official prices, and 11 snapshots. All snapshot payload hashes match local. The same-URL submissions for aiinide, Code By AI, and CodeI Lab were replaced by the collected rows; their detail slugs are `aiinide-com`, `www-codebyai-net`, and `www-codeilab-com`.
- Local packet limit was temporarily 64 MiB and is restored to 4 MiB. Database backup `ailovemoney-20261120-230353.sql.gz` passed gzip verification and is the retained SQL backup. The October 11 site archive remains. The production dist hash is unchanged. [QA](../taskexec/cardnav-web/docs/qa/issue015.md)

## Historical verified data refresh — 2026-10-27

- User-authorized data-only operation completed through local raw → explicit merge/import → the existing 12-table public-runtime export and server MySQL import. Accepted records: 68 subscription products, 12 official API references, 957 Hvoy reference sites and 451 CardNav details, totaling 1,488 across five imported batches. PriceAI transit again yielded zero importable rows. All 46 historical raw_completed batches remain unprocessed.
- Production now contains 465 gateway entities (464 local approved entries plus one preserved server-only submission), 35 shops (27 local plus eight submissions), 327 products, 4,752 gateway prices, 5,120 coverage rows and 11 snapshots. All snapshot payload hashes match local; the other nine server-only submissions and all 13 excluded tables retain content fingerprints. The same-URL Sidrune submission was merged only after explicit user approval; its new detail path is `/llm-gateway/sidrune-ai`, with no captured prices currently available.
- ISSUE-014 fixes the upstream table's new group column, which had shifted units and prices. The failing raw batch was retained and superseded by corrected raw parsed from the saved payloads, then imported normally. A 4,194,727-byte payload also required a temporary local packet-limit increase; the limit is restored to 4 MiB. Future captures of that page need the local packet limit addressed before running.
- Crawlee 46/46, shared collection 59/59, deployment 12/12 with real temporary MySQL tables passed. Actual local/public default gateway and shop pages show 464 gateways and 302 displayed products; gateway detail/pagination, 957 transit-reference rows and 390px English passed. LikeShop ports remain 200, services active, no production collector/timer. Server build hash is unchanged; unrelated sponsor-page edits were preserved. No new Astro build is claimed.
- Database backup `ailovemoney-20261027-031155.sql.gz` passed gzip verification and is the sole retained SQL backup; the existing October 11 site archive remains because no build changed. Upload/dump temporary files were removed. Direct-origin certificate-name mismatch remains ISSUE-009 despite public Chrome HTTPS success. Historical model-performance/App Store samples are not newly refreshed. [QA and exact batch/hash evidence](../taskexec/cardnav-web/docs/qa/issue014.md)

## Historical verified release — 2026-10-11

- User-authorized single capture: batch `batch-20261011143745-280247`, 1,418 valid raw records, zero final source failures; 439 CardNav details completed with one recovered connection retry. Explicit merge processed 1,417 records; the 46 other historical raw_completed batches remain unprocessed. PriceAI transit again yielded no importable rows; gateway prices came from CardNav details.
- Production: 448 gateway entities (447 local plus one preserved submission), 31 shops (27 local plus four preserved submissions), 273 products, 4,499 gateway prices, 4,508 coverage rows, 24 official prices and 11 snapshots. Public snapshot UI lists 447 gateways. All 11 payload SHA-256 hashes match local; all five server-only submission fingerprints and all 13 excluded-table counts are unchanged. No raw from the new batch was uploaded.
- Current Chinese/English and ISSUE-012 builds are deployed. Public Chrome HTTPS, eight main page/language variants, detail/pagination, desktop/390px and no-JS product/ItemList parity passed. Removed `/ru/llm-gateway`, `/ru/guide/` and `/ru/about/` return 404. Standard archive overlay retained removed files; ISSUE-013 fixes this in the existing publisher with a real archive regression, commit `b0fceb9`.
- Node 156/156, Crawlee 45/45, deployment 12/12 including real TEMP MySQL and archive extraction regressions, typecheck/build passed. Site/database backup stamp `20261011-223927`; gzip validated, temporary uploads removed, latest backup of each kind retained. LikeShop ports each 200, services active, no production collector/timer. Managed local dev remains at 3101.
- ISSUE-009 remains confirmed: production canonical uses localhost and direct-origin new-domain TLS has a certificate-name mismatch. Public Chrome HTTPS success does not resolve origin TLS. ISSUE-010 full-backup restore parity and the existing English/sponsor-entity acceptance gaps remain open. [Release QA](../taskexec/cardnav-web/docs/qa/issue013.md)

## Historical verified release — 2026-10-05

- One approved local capture: batch `batch-20261004165548-093021`, 1,382 valid raw records, no source failures; explicit merge imported 1,381 runtime records. Other 46 historical raw_completed batches were not drained. PriceAI transit yielded no importable rows; updated gateway prices came from CardNav details, so not all upstream prices are claimed fresh.
- Production database: 445 gateway entities (444 local plus one preserved server-only submission), 30 shops (27 local plus three preserved submissions), 229 shop products, 4,443 gateway price rows, 4,452 coverage rows, 24 official price rows and 11 snapshots. Public snapshot UI lists 444 gateways; preserved server submissions were not silently added to the approved collected snapshot.
- All 11 public payload SHA-256 hashes match local; four server-only submission content fingerprints remain unchanged. All 13 excluded-table counts remain unchanged; the new batch has zero remote raw records. Historical raw already on the VPS was preserved, not deleted.
- Export remains the same standard publisher: 12-table allowlist; stable entity tables merge by key, other 10 public tables replace the complete snapshot in one transaction. No raw/audit/measurement/search tables, .env or collectors uploaded. Complete local backup is a separate explicit scope.
- Node 134/134, Crawlee 45/45, deployment 11/11 including real TEMP MySQL dump import/rollback/idempotency/hash checks, operations 3/3; typecheck/build passed. Public and local navigation/detail/pagination/three-language/desktop/mobile checks passed. LikeShop 8086/8090/8095 returned 200, services active, no production collector/timer, measurement disabled.
- First publish failed price-count parity and was rolled back; corrected re-publish passed. Latest retained site/database backup stamp: `20261005-012742`, gzip validated; upload/probe temporary files removed. Complete rollback byte parity for three old JSON snapshots was not proven, though final fresh public snapshots are byte-identical to local. [Release QA](../taskexec/cardnav-web/docs/qa/p0_codex_t10050042.p009.md)
- Existing blockers outside this data-refresh scope: production canonical/OG uses localhost and origin certificate SAN omits aigate.live ([ISSUE-009](../taskexec/cardnav-web/docs/issues/ISSUE-009.md)); full-backup round-trip requires isolated investigation ([ISSUE-010](../taskexec/cardnav-web/docs/issues/ISSUE-010.md)). Public browser HTTPS succeeds; direct-origin -k and Python-client failures do not establish origin TLS correctness.
- M0 measurement foundation stays default-off/session-level, no weekly unique-user baseline. M1 gateway split deployment is a component delivery; full score/trust governance, real sponsor branch coverage and business milestones remain uncompleted.

## Historical verification before October 5

The following is historical repository evidence, not product tests rerun in the September 7–9 documentation work.

- September 3 collection QA: configured allowlisted sources completed without source failures; 1,269 raw records, 1,268 runtime writes; Crawlee suite 42 tests passed. [Data QA](../taskexec/cardnav-web/docs/qa/p0_codex_t09030447.p002.md)
- September 3 release QA: Node tests 106/106, typecheck 0 errors/warnings/hints, successful build; 426 gateway sites, 2,344 gateway model-price rows and 11 public snapshots.
- Browser verified old-domain arrival at aigate.live/llm-gateway and the back-to-top interaction. LikeShop 8086/8090/8095 returned 200; no production collector/timer. [Release QA](../taskexec/cardnav-web/docs/qa/p0_codex_t09030447.p003.md)
- September 7 task is documentation only. Link, decision-coverage, backup and Git checks are recorded in [documentation QA](../taskexec/cardnav-web/docs/qa/p1_codex_t09070222.p003.md).
- Follow-up documentation/source consistency checks are recorded in [closure QA](../taskexec/cardnav-web/docs/qa/p1_codex_t09070820.p001.md). This corrects the earlier documentation claim that Russian was unsupported; no language code was changed.

## Task state and preserved local changes

- [Task index](../taskexec/cardnav-web/tasklistall.md) is authoritative for active/archive locations.
- [tasklist09100118](../taskexec/cardnav-web/docs/backuptask/tasklist09100118.md) is archived after implementing traceable sample/reference display and default-off local session-level measurement. New-source crawling, self-tests, public telemetry activation and deployment remain excluded.
- tasklist08300447 remains active: grok p001-p007 remain todo; p008-p022 done. Do not claim those grok rows under this documentation task.
- tasklist08311831 and tasklist09030447 are archived and complete as documentation/release tasks respectively; that does not mark business milestones complete.
- tasklist09070222 delivers the approved strategy/roadmap and README/status closure; its implementation/status commits and final archive are recorded in the task index.
- tasklist09070820 closes related technical/deployment docs and historical-plan status; see the task index for its implementation/status/archive record.
- tasklist10050042 records this approved capture/merge/public-only release and its corrective follow-ups; completion/archival location is resolved from the task index. Original failed publication and rollback evidence remain in QA/Git rather than being rewritten as first-attempt success.
- This run started without unrelated tracked source edits. Untracked Python caches and Playwright scratch snapshots are excluded from commits/publication. Cache deletion was rejected by automatic approval review; no alternate removal was attempted.

## Next TODO

后续“更新采集数据、更新服务器数据”统一按[标准更新流程](../howtorunvpsnew.md#9-标准更新流程)执行；README/采集 README 和 AGENTS 已接入同一入口。流程先区分数据更新与代码发布，提前检查包大小，分来源落 raw，只合并明确新批次，并在服务器写入前确认人工提交冲突。本轮实际更新见上方 12 月 29 日记录。

12 月 29 日已完成仅数据刷新并发布 PriceAI 官方 API（25 条）、卡网在售商品（913 条）与中转站（30 站 / 1,329 条报价，含 4 个新收录站点）；生产构建与环境未变，0 冲突，43 条中转与 26 条商户独有提交完整保留。CardNav 441/441 页已无 403 但详情页未解析出有效标准模型报价（`ISSUE-016` 保持 open，待独立排查上游详情结构变化）；Hvoy 登记的 `data.json` 仍 404（保留 11 月 29 日 1,061 条参考榜）。卡网仅入库明确在售/低库存商品（不改标历史缺货）。不要启动 worker 清空 58 个历史 `raw_completed` 队列；本机 `max_allowed_packet` 保持 64 MiB。

仅中英及 ISSUE-012 新构建已于 10 月 11 日发布，旧 `/ru` 404、无脚本商品正文/JSON-LD 一致性已验收。优先在独立批准的配置修复任务处理 ISSUE-009（生产 canonical/构建公开 URL 与新域源站 TLS），并在隔离环境查清 ISSUE-010 的完整备份恢复字节差异。之后维护既有适配器和价格来源覆盖、补齐赞助/英文翻译验收；外部榜单继续只作来源参考。自测仍需用户提供并批准开源仓库、revision、数据使用、执行模型/服务商和费用上限；生产统计启用不进入本次后续范围，会话数不能冒充周唯一用户，北极星 unavailable。路线仍为 M0 最小计量/M1 核心信任→M3 可信比较→M5a 小范围商业交付，须按各自证据验收，不由本次数据发布代替。

## Durable references

- [Data/navigation](data-nav-and-collection.md)
- [Collection lifecycle](collection-data-lifecycle.md)
- [Capture engine](collection-capture-engine.md)
- Runtime table notes are currently an untracked local document; do not rely on them being in a fresh checkout.
