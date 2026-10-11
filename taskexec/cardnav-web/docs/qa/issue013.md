# 2026-10-11 approved collection and public website release

User scope: run collection once and update the online website. Existing five configured approved source tasks were run locally, serially, through the standard Crawlee CLI. Only this batch was merged; only the current build and the standard 12-table public-runtime export were published to AIGATE. No tasklist was requested or resumed; Grok tasks remain untouched.

## Collection and import

- `python -B -m scripts.crawlee_collection check-config`: valid existing allowlist/configuration; concurrency 1, collectors/workers default off.
- `python -B -m scripts.crawlee_collection collect --all`: exit 0, batch `batch-20261011143745-280247`, 1,418 valid raw records, zero invalid/manual-marked rows and no final source failures. All 439 CardNav detail pages completed; one connection-closed request recovered through the existing retry.
- Raw source counts: CardNav 439, Hvoy 903, PriceAI subscriptions 64, PriceAI official API 12. PriceAI transit produced no importable rows; gateway prices were obtained from CardNav details. This is not a claim that every upstream price or historical sample is fresh.
- `python -B -m scripts.crawlee_collection merge-once --batch batch-20261011143745-280247`: exit 0, 1,417 merged records processed, no manual skips, final batch `imported`. The other 46 `raw_completed` historical batches remain unprocessed. `runtime_writes` includes reference rows processed by the importer; it is not an inserted-entity count.

## Publisher repair and tests

- ISSUE-013: the original archive overlay retained deleted static paths. A temporary VPS archive reproduction failed stale-file absence, exit 1. The regression using the publisher's actual extraction command and local GNU tar then failed because the obsolete page remained.
- Minimal change: `tar --recursive-unlink` replaces the archived `dist` tree after site/database backup and gzip verification. The real extraction regression now verifies deleted-page removal, the new entry file and unchanged `.env` outside `dist`. Fix commit: `b0fceb9`.
- `pnpm test`: 156/156 passed. `pnpm run typecheck`: 147 files, zero errors/warnings/hints. Crawlee unittest suite: 45/45 passed. Deployment suite with `CARDNAV_DEPLOY_MYSQL_TEST=1`: 12/12 passed, no skips, including real temporary-table dump import, rollback, retry/idempotency, preserved entities and exact snapshot hashes.
- `pnpm run build` after this batch's merge: exit 0. Actual local Chrome checks passed through `http://127.0.0.1:3101/`, after `pnpm exec astro dev status`. Managed dev server remains running there.

## Publication and persisted data

- `python -B scripts/deploy/publish_ai_lovemoney.py`: exit 0. Retained site/database backup stamp `20261011-223927`; compressed database backup passed `gzip -t`. Exactly the latest site archive and compressed database backup remain alongside unrelated existing files. This does not close ISSUE-010's full-backup restore-parity investigation.
- Preflight: all public tables InnoDB; columns/types/keys compatible after the verified local JSON versus remote longtext representation normalization. No URL/slug collision with server-only submissions; no server-only child prices, coverage or products to preserve in the replaced tables.
- Production: 448 gateway entities (447 local + one preserved submission), 31 shops (27 local + four preserved submissions), 273 shop products, 4,499 gateway prices, 4,508 gateway coverage rows, 24 official prices, 11 public snapshots. Snapshot UI lists 447 approved gateways, 220 with prices and 77 model records.
- All 12 public-table counts match the expected local snapshot plus preserved entity submissions. All 11 snapshot payload SHA-256 hashes match local byte-for-byte. All five server-only submission fingerprints match preflight. Counts of all 13 excluded tables remain unchanged. The new batch has zero remote raw records; historical remote raw was preserved. See [persisted comparison](issue013-release.json).
- Server `.env` was kept; no local environment, raw/audit bodies or collector was uploaded. Unique remote upload directory and local publisher temporary directory were removed. `apache2` and `ai-lovemoney` active, Node bound to `127.0.0.1:3101`; no production collector or collection timer. LikeShop 8086/shop, 8090/mobile and 8095/admin each returned 200.

## Actual public browser acceptance and limitations

- Chrome with certificate validation enabled: homepage, shops, gateways, official prices, model leaderboard, ranking references, guide and English gateways all returned 200. Details and 20→40 pagination worked; desktop and 390px English layout checked, screenshot inspected; no page errors. [Public browser results](issue013-public-browser.json), [local browser results](issue013-local-browser.json).
- Removed `/ru/llm-gateway`, `/ru/guide/` and `/ru/about/` all returned 404; production `dist/client/ru` is absent. Chinese/English-only and ISSUE-012 builds are now published.
- With JavaScript disabled, `/shops` returned 100 product rows and valid JSON-LD; the first 20 ItemList names matched the rendered product order. Old-domain `/llm-gateway?model=gpt` arrived at the same path/query on `https://aigate.live` with final 200.
- Existing ISSUE-009 remains: production `PUBLIC_SITE_URL` and observed canonical point to `http://127.0.0.1:3101`; direct-origin new-domain TLS probe fails with curl 60 (certificate domain mismatch), while public Chrome HTTPS succeeds. No environment/TLS repair or telemetry activation was included. Existing English reference-copy and real-sponsored-entity coverage gaps remain.

Self-review: pass:no-refactor-needed for the authorized refresh and narrowly required publisher repair. No unrelated tracked edits were present initially; existing untracked Playwright/Python cache files remain untouched and uncommitted.
