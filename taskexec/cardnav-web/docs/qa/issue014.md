# ISSUE-014 — October 27 collection refresh and production data sync

Date: 2026-10-27, Asia/Hong_Kong. Result: passed.

User request: `更新采集数据,更新服务器数据`. This operation uses the configured five allowlisted sources once, saves raw locally, explicitly imports the new batches, and synchronizes the existing public-runtime export. The production build is unchanged. Existing sponsor-page edits and scratch files are preserved.

## Collection and recovery

| Source | Accepted raw records | Imported batch |
|---|---:|---|
| PriceAI subscriptions | 68 | batch-20261026184818-259911 |
| PriceAI official API | 12 | batch-20261026184842-420431 |
| PriceAI transit API | 0 | batch-20261026184848-383847 |
| Hvoy public JSON | 957 | batch-20261026184852-002432 |
| CardNav details | 451 | batch-20261026190418-511953 |

All five accepted batches are `imported`, totaling 1,488 source records. The 46 historical `raw_completed` batches remain unprocessed. PriceAI transit again produced no importable rows; no freshness claim is made for every retained historical price, App Store subscription sample or model-performance reference.

The first complete collection fetched all 451 CardNav detail pages successfully but failed during raw persistence with MySQL 1153. The largest payload is 4,194,727 bytes; the original local packet limit was 4,194,304 bytes. Temporarily raising the local runtime limit to 67,108,864 bytes allowed capture. Both global and a fresh session were verified back at 4,194,304 bytes afterward. Future captures of the same oversized page need the packet limit addressed before collection; no persistent MySQL configuration was changed.

The original CardNav batch `batch-20261026185957-267709` saved 451 parsed records and 453 payloads, but its runtime import rolled back with MySQL 1406. Real saved HTML confirmed the new `model / group / unit / four prices` table layout. The old parser treated group notes as units and shifted prices. The grouped-column regression failed before the repair, then passed. Saved payloads were reparsed with the repaired `build_cardnav_captures` and persisted with the existing `ReusableRepository.persist_captures` raw transaction, producing the corrected batch above without new HTTP requests. Original payloads/records remain local; the superseded batch is `failed` with the replacement ID in its error summary.

The shared collection test suite's existing live HTTP fixture left an empty local batch after its own cleanup. Its zero runs/records/payloads were verified and it was marked failed; no fixture entity or price remains and no historical batch was changed. Diagnostic scripts and payloads are not committed or uploaded.

Reproducible normal operation remains `python -B -m scripts.crawlee_collection collect --all`, followed by `python -B -m scripts.crawlee_collection merge-once --batch <verified-new-batch>`. Recovery used the saved local payloads and the same raw persistence/import APIs; no additional collector or publishing path was installed.

## Repair validation

- New grouped-column test: failed before the fix, passed afterward; distinct input/output/cache values and a long group note verify alignment. Existing seven-column regression still passes.
- `python -B -m unittest discover -s scripts/crawlee_collection/tests`: 46/46 passed.
- `python -B -m unittest discover -s scripts/collection/tests`: 59/59 passed, including the existing live local HTTP fixture and its cleanup.
- With `CARDNAV_DEPLOY_MYSQL_TEST=1`, `python -B -m unittest discover -s scripts/deploy/tests`: 12/12 passed on the refreshed dataset, including real session TEMPORARY-table import/rollback/idempotency and preserved-entity/hash assertions.
- Scoped `git diff --check` passed. No Astro code or production build changed, so no new Astro build is claimed.

## Production import and preservation

Preflight verified InnoDB public tables, matching columns and primary keys, snapshot replacement scope, and server-only URL/slug conflicts. It found server-submitted Sidrune AI (`https://sidrune.ai`, ID `e0f255d39c08fd04658769834277952a899d0e1e1104015d919d5e1600864a2a`, slug `sidrune`) overlapping the new collected entity (`collected-sidrune.ai`, slug `sidrune-ai`). The first preflight stopped before any server write. The user explicitly selected `允许合并并继续同步（推荐）` after being told the detail path would change. Only that identified collision was allowed. Sidrune currently has no captured model prices; none were invented.

The existing `publish_ai_lovemoney.export_sql` / `export-mysql.ps1 -Scope public-runtime` produced a 3,101,760-byte SQL file. The operation followed the documented backup and MySQL import procedure for data only; it did not invoke the build publisher, upload dist or restart unrelated services. SQL has the existing 12-table allowlist, one transaction, ten snapshot-table replacements and stable entity REPLACE statements; no raw, audit, measurement, search, schema DDL or environment file was uploaded.

Backup: `/www/wwwroot/ai.lovemoney.live-backups/ailovemoney-20261027-031155.sql.gz`, `gzip -t` passed before import. Temporary upload and local dump directories were removed. Final server check confirms one retained SQL gzip backup, the existing October 11 site archive, and no refresh upload directory.

| Table | Local | Production |
|---|---:|---:|
| gateway_sites | 464 | 465 |
| gateway_model_prices | 4,752 | 4,752 |
| gateway_model_coverage | 5,120 | 5,120 |
| shop_sites | 27 | 35 |
| shop_products | 327 | 327 |
| official_prices | 24 | 24 |
| model_leaderboards | 12 | 12 |
| public_snapshot_entries | 11 | 11 |

All 11 public snapshot payload SHA-256 hashes exactly match local. Apart from the explicitly approved Sidrune replacement, the remaining one gateway and eight shop submissions retain their full-row content fingerprints. All 13 excluded tables retain both counts and content fingerprints. This proves that new raw and local test artifacts were not uploaded. The production dist tree SHA-256 remains `3a2ca363af5577815fb48e3a9c5d14cc31a92598bfd04e923036b46893822128`.

Compact machine-readable evidence: [counts, batch IDs and hashes](issue014-refresh.json).

## Browser and service checks

Actual local browser entry `http://127.0.0.1:3101/` was checked after `pnpm exec astro dev status`; the managed dev server was started because none was running. Local and public gateway pages show 464 approved snapshot sites, 235 with prices and 83 model records. Local and production pagination grew from 103 to 123 table rows, and following an internal detail link displayed current units, prices and the October 27 refresh time. The shops page shows 302 filtered/displayed products; the runtime table contains 327 including entries outside that displayed selection. The transit reference page renders 957 rows with the new observation time.

Public Chrome HTTPS checks passed for gateway list/detail/pagination, shops, official-price, model-leaderboard, transit reference, and 390px English gateway view. The initial refresh-query checks were followed by actual default-URL checks: `https://aigate.live/llm-gateway` shows 464 and `/shops` shows 302. Legacy `https://ai.lovemoney.live/llm-gateway?model=gpt` arrives at the same path/query on `aigate.live`. Sidrune's new detail path returns 200; the old path returns the existing missing-detail 302 redirect at origin, rather than the former submitted detail.

Origin new-domain HTTP 80 returns 200; old-domain HTTP 80 returns 308 to the new domain. Seven actual origin content routes return 200. Apache and AIGATE services are active; LikeShop 8086, 8090 and 8095 each return 200. There is no production collection process or collection timer. Existing direct-origin TLS certificate-name mismatch remains ISSUE-009; public Chrome HTTPS succeeds. ISSUE-010 backup restore parity is not claimed resolved. CDN still advertises up to four hours of caching; tested default URLs are fresh, not a claim that all edge caches were purged.

Self-review: the requested collection and server data update is complete; raw stayed local; source limits and source model allowlisting remain; only the concrete grouped-column bug was repaired; regression and real entry-point evidence passed; server data preservation and cleanup passed; no required refactor remains in this repair. Historical samples, unavailable Sidrune prices, origin TLS, backup restore parity and untouched sponsor edits are explicitly distinguished from the refreshed data.
