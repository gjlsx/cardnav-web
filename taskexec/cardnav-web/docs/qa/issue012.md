# ISSUE-012 SEO/GEO code review and refactor QA

Verified: 2026-10-05 06:28 Asia/Hong_Kong. Scope: existing Chinese/English pages, local implementation/build only.

## Findings and resulting behavior

- **P1 safe output:** PublicPage previously inserted JSON.stringify directly into an HTML script. Shared serializeJsonForHtml now escapes HTML delimiters and Unicode line separators for JSON-LD, shop bootstrap/messages and gateway JSON configuration. Closing tags in any case remain data; JSON parsing preserves original values.
- **P1 crawlable shop content:** Original /shops and SEO slug responses had zero tbody rows, while ItemList used the same unfiltered first 20 items. The page now filters complete canonical aggregates, applies the existing default price/sponsor ordering, renders at most 100 rows, and derives ItemList from the first 20 rendered results. URL query/stock/category/price inputs are honored before rendering. Query variants use noindex,follow and the clean canonical path.
- **P1 recoverable loading:** An API error previously awaited applyFilters from inside the promise that applyFilters was awaiting. The loader now settles with a boolean and clears pending/loading in finally; callers render or sort once. HTTP, network and JSON/payload failures preserve initial data and permit retry. Concurrent callers share one fetch.
- **P2 simpler boundaries:** Removed the unused inStockOnly option, duplicate display projection, redundant full SEO graph used only for a title, per-row query/bound parsing and duplicate text-sitemap route assembly. Shared filtering uses the existing Liqe parser and current approximate USD conversion (7); no new search engine or paging protocol.
- **P2 truthful discovery:** Added existing ranking-reference/partnership pages to both languages' XML/text/llms discovery lists. Gateway list declares WebPage, while the homepage retains WebSite. One sitemap date helper preserves explicit offsets, reduces timezone-free datetime to a date and omits invalid/unknown formats; it does not fabricate update times. Human Date.toString values in legacy snapshots are omitted rather than guessed.
- **P2 enhancement parity found during cross-review:** Aggregation retained the cheapest channel's refreshTime while refreshedAt represented the latest channel. SSR now uses the same packed price-unit and refresh-time accessors as the browser, fixing old-to-new time and CNY-to-¥ changes during enhancement. Complete SKU/channel aggregation and reference/sample disclosure remain intact.

## Regression and build evidence

- New loader tests: RED 7/7 failures (including three real self-await timeouts) -> GREEN 7/7. Covers HTTP503, rejected fetch, invalid JSON, null/malformed p/s, retention, subsequent success and concurrent single-fetch behavior.
- New safety/discovery tests: RED 6/6 -> GREEN 6/6. Includes mixed-case script closure, nested roundtrip, leap years, date/time/offset bounds, both-language entrances and WebPage semantics.
- Shared product-selection tests: RED 5/5 missing shared implementation -> GREEN 5/5. Covers a match after item 100, AND/OR/NOT, empty/invalid queries, stock/category controls, inclusive bounds, unsupported prices and stable default sorting. The additional two-channel currency/time parity regression failed at the page wiring check before correction, then passed. Final file: 6/6.
- Final `pnpm test`: **156/156 passed**. `pnpm run typecheck`: **147 Astro files, 0 errors/warnings/hints**, tsc passed. `pnpm run build`: passed.
- `git diff --check`: passed. Source changes were independently cross-reviewed; no remaining new P0/P1 or obvious unnecessary architecture was identified.

## Actual browser entry point

Managed status was checked with `pnpm exec astro dev status` before acceptance at http://127.0.0.1:3101/. Separate JavaScript-disabled and enhanced browser contexts were compared row by row, including name, price, stock label and refresh time. JSON-LD names/order matched the server body.

| Path | SSR rows | ItemList items | Robots | Enhancement parity |
|---|---:|---:|---|---|
| /shops | 100 | 20 | index,follow | pass |
| /en/shops | 100 | 20 | index,follow | pass |
| /shops/gpt-plus | 3 | 3 | index,follow | pass |
| /en/shops/claude-pro | 7 | 7 | index,follow | pass |
| /shops?q=GPT%20Plus&priceMin=10&priceMax=200 | 3 | 3 | noindex,follow | pass |
| /shops?q=no-matching-product-xyz | 0 | 0 | noindex,follow | pass, empty state visible |
| /shops/gpt-plus?q=Claude%20Pro | 7 | 7 | noindex,follow | pass |
| /shops?q=OpenAI&matchCategory=1&showSoldOut=1 | 2 | 2 | noindex,follow | pass |
| /shops?q=%28 | 0 | 0 | noindex,follow | pass, invalid-query empty state |

- Default page bootstrap remains 100 products/partial. Filtered and slug pages include complete client data, which their existing interactions already require, so clearing/changing filters remains correct. HTML remains bounded to 100 rows; full API remains the existing read-only endpoint.
- Browser network interception tested HTTP503 and network abort separately: GPT filter retained 7 initial matched rows; changing to Claude retried successfully and rendered 3 full-data matches. Each case attempted two requests. No page JavaScript errors occurred.
- English desktop: channel drill-down, price filter, show-sold-out, clearing query and loading more to 200 rows passed. Actual GPT Plus price-header sorting changed ¥19/¥113/¥114.02 to ¥114.02/¥113/¥19. 390px mobile: 7 Claude Pro rows, correct English locale and no horizontal document overflow. Screenshots: [no JS](issue012.no-js.png), [desktop](issue012.desktop.png), [mobile](issue012.mobile.png).
- Search-term/product-click POSTs were intercepted in testing to avoid persistent analytics writes. Full successful product responses came from the actual local read-only API. Only failure responses were simulated; no production measurement was enabled.
- One initial browser check timed out because its assertion expected the summary word “共”, while the existing UI says “当前显示 … / …”. The assertion was corrected to actual UI wording and all checks above passed; no product fix was made for this harness issue.

## Built runtime and discovery

Reproduce the read-only built-server smoke check from repository root after build:

`node taskexec/cardnav-web/docs/qa/issue012-built-check.mjs`

The script uses an ephemeral localhost port and terminates its child in finally. Seven shop paths and three discovery endpoints passed against dist/server/entry.mjs. Counts/robots/body-ItemList parity matched managed dev; all four existing Chinese/English ranking/cooperation entrances were present. Machine-readable evidence: [built HTTP](issue012.built-http.json).

Actual local discovery checks also returned 200 for sitemap-static.xml, sitemap-gateway-sites.xml, sitemap-gateway-models.xml, sitemap-shops.xml, sitemap.txt and llms.txt. The gateway site/model sitemaps contained 888/98 valid lastmod values, with zero invalid date strings; no Russian route appeared. English gateway JSON-LD contained Organization + WebPage. The shop sitemap omits an unrecognized legacy human-date timestamp rather than inventing a UTC value.

## Limits and handoff

No deployment, collection/import, database mutation, production configuration/certificate repair or telemetry activation occurred. Local canonical intentionally follows local PUBLIC_SITE_URL; production's known localhost canonical/origin certificate issue remains ISSUE-009 and must be repaired in the approved release/configuration scope. English ranking-reference content remains mostly Chinese, an existing content gap. No SEO traffic lift, crawler indexing or GEO citation lift is claimed by these code checks.

Only the current direct-fix issue is closed locally; no Grok-owned task row, historical task status or business milestone was changed. Existing untracked caches/Playwright scratch files remain excluded from the commit.
