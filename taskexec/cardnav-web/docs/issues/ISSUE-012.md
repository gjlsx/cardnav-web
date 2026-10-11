# ISSUE-012 [P1] Align existing SEO/GEO content, discovery and safe output

Date: 2026-10-05 (Asia/Hong_Kong)
Status: done (local implementation/build/browser verification; production publication pending)

The user requested review and refactoring of the existing SEO/GEO code for under-design and over-design. Only Chinese and English are supported.

## Verified findings and scope

- P1: JSON-LD uses unescaped HTML script content. Data-derived closing script tags can escape the JSON container. Share one safe JSON serializer with the existing packed shop bootstrap.
- P1: Shop HTML contains zero server-rendered product rows; SEO-slug ItemList describes an unfiltered first batch while browser results use the query. Share query/stock/price/order rules, filter complete aggregates before limiting HTML, and derive structured data from those rendered results.
- P1: On HTTP/network/JSON failure, the deferred shop loader waits for applyFilters, which waits for the same loader promise. Settle and clean up the loader; let the caller render existing rows and retry.
- P2: An unused inStockOnly parameter promises filtering the loader does not perform; duplicate projection, price/filter logic and a second SEO graph only used for a title complicate the page. Remove the unused paths without changing aggregation or the API protocol.
- P2: Invalid sitemap dates, missing existing ranking/cooperation entrances and a gateway-list WebSite declaration need localized corrections. Reuse the existing locale-route builder and a single date normalizer.

## Acceptance and boundaries

- Meaningful regression tests, full Node suite, typecheck/build and actual local desktop/mobile browser checks, including disabled JavaScript, filtered/empty views, JSON-LD/body parity and API failure/retry.
- Preserve complete SKU/channel aggregation, current approximate price conversion, index thresholds, sitemap shards, robots policies and source attribution. No second search engine, routing registry or schema.
- No deployment, production URL/TLS repair, collection/import, database mutation or telemetry activation. Production publication remains pending.
- No new tasklist or changes to Grok-owned tasks. The documented missing scripts/new_issue.sh fallback uses the next issue index ID.

## Verification

All identified scoped defects were corrected with targeted regressions and independent cross-review. Final Node tests 156/156, typecheck 0 errors/warnings/hints and build passed. Nine real local page variants preserve SSR/enhanced name/price/stock/time and JSON-LD parity; HTTP503/network failures retain initial rows and allow retry. English desktop/mobile controls and a separate actual built-server smoke check passed.

Cross-review also caught and corrected SSR currency/aggregate-refresh display mismatch. Detailed evidence and reproduction: [QA](../qa/issue012.md), [built HTTP](../qa/issue012.built-http.json). Production publication, ISSUE-009 and existing English ranking-reference content gaps remain outside this local fix.

Publication follow-up, 2026-10-11: the separately authorized public-data refresh deployed this build. Public Chrome verified main pages, detail/pagination, English mobile layout and no-JavaScript product/ItemList name/order parity. ISSUE-009 and existing English reference-copy gaps remain. [Release QA](../qa/issue013.md).
