# ISSUE-015 — November 20 collection refresh and production data sync

Date: 2026-11-20, Asia/Hong_Kong. Result: passed.

User request: update collection data, then update the server. This was a data-only refresh. The production build was not uploaded and `ai-lovemoney` was not restarted.

## Collection

| Source | Result | Batch |
|---|---|---|
| PriceAI subscriptions | Page saved, 0 importable merchant rows | `batch-20261120131146-679848` left `raw_completed` |
| PriceAI official API | 25 valid rows, 12 priced plans | `batch-20261120133438-444729` imported |
| PriceAI transit API | Page saved, 0 importable site rows | `batch-20261120132046-773327` left `raw_completed` |
| Hvoy public JSON | 1040 valid rows | `batch-20261120132150-063616` imported |
| CardNav details | 474 valid rows, 258 sites with prices, 6525 priced models | `batch-20261120141721-975991` imported |

The 46 historical `raw_completed` batches were not merged. Local MySQL `max_allowed_packet` was raised from 4,194,304 to 67,108,864 before collection and restored to 4,194,304 afterward. A fresh session confirmed both global and session values.

PriceAI's subscription page now exposes aggregate products without merchant URLs, so those rows were not turned into shop products. Existing shop data stays at 27 sites and 327 products. The transit page again had no importable gateway rows. Official plan prices were in separate spans; the first parse saved the API list without monthly prices and was marked failed as `batch-20261120131942-678088`. The corrected batch was parsed from that saved page.

CardNav's first batch `batch-20261120140022-902828` saved all 474 detail pages but matched no prices: the PriceAI model catalog now appends the family name without the old `·` separator, so model ids did not match the detail table. That batch was marked failed and was not imported. Importing it would have deleted existing gateway prices. The corrected batch was rebuilt from the saved pages with the same observation time.

Sampled gateway prices use `USD / 1M tokens` and keep distinct input, output, cache-read, and cache-write values. Parser tests: `scripts.crawlee_collection.tests.test_priceai_parser` and `scripts.crawlee_collection.tests.test_cardnav_gateway`, 17 passed.

## Production import

The question about three same-URL submissions was dismissed, so the sync continued with the recommended replacement and preserved every other server-only submission. Backup `ailovemoney-20261120-230353.sql.gz` passed `gzip -t` before import. The upload and local SQL were removed. The newest SQL backup and the existing October 11 site archive remain.

Replaced because the URL unique key collided and the server rows had no price rows:

| URL | Old slug | New slug | Collected prices |
|---|---|---|---:|
| `https://aiinide.com` | `aiinide` | `aiinide-com` | 7 |
| `https://www.codebyai.net` | `codebyai` | `www-codebyai-net` | 14 |
| `https://www.codeilab.com` | `codeilab` | `www-codeilab-com` | 8 |

Seven other server-only gateway submissions and all 14 server-only shop submissions kept their full-row fingerprints. Production now has 602 gateway entities (595 local plus those seven) and 41 shops (27 local plus 14 submissions). Prices 7,649, coverage 7,834, products 327, official prices 36, and 11 snapshots. All 11 snapshot `SHA2(payload,256)` values match local. The new batches have zero remote raw records. Excluded-table counts are unchanged, including 5,341 historical raw records. The production dist hash stayed `33085b54a77082b36a604e75a56566c94e85301052650a6baf7ce27b951c7b1a`.

## Browser and service checks

Local `http://127.0.0.1:3101/llm-gateway` returned 200 and contained 595. The three new local and public detail paths returned 200 with the collected site titles. Public `https://aigate.live/llm-gateway` and `/shops` returned 200; the gateway page contained 595. `https://ai.lovemoney.live/llm-gateway?model=gpt` returned 308 to `https://aigate.live/llm-gateway?model=gpt`. Origin new-domain HTTP 80 returned 200 and old-domain HTTP 80 returned 308. LikeShop 8086, 8090, and 8095 returned 200. Apache and AIGATE are active. No production collector or timer is present. A full click-through of pagination was not repeated in a desktop browser. ISSUE-009 and ISSUE-010 remain open.

Compact counts and hashes: [issue015-refresh.json](issue015-refresh.json).
