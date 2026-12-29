# ISSUE-016 — CardNav list pagination exceeds the request-handler budget

Priority: P1. Status: partial; upstream interaction remains blocked. Date: 2026-11-29 (Asia/Hong_Kong).

The authorized collection/data refresh encountered four CardNav list-handler timeouts at the inherited 60-second limit. Crawlee exhausted its request retries, but the adapter returned an empty list and CLI reported success with zero records. Batch `batch-20261129144827-319984` contains only two payloads and no gateway records. It is retained locally and marked failed, never merged.

Read-only browser diagnosis observed a normal HTTP 200 list with 150 initial rows. One deferred load added 50 rows in 9.33 seconds; another click exceeded the diagnostic ten-second limit. Complete pagination can exceed a single-page 60-second handler budget. No challenge, login or page JavaScript error was observed.

The existing list crawler now has a bounded five-minute handler budget. An absent captured list after exhausted retries raises a source error. URL allowlists, source configuration, concurrency one, detail traversal and the raw/import boundary are unchanged.

Two regressions failed before their fixes and pass afterward: a paginated list requiring 100 seconds of modeled handler work completes; exhausted list requests produce an explicit error. Full Crawlee suite: 49 passed.

Runtime verification exposed an additional upstream interaction problem: normal mouse clicks time out at 30 seconds, and a separate normal keyboard diagnostic also times out. Increasing the handler budget alone does not establish complete capture. The repeated CLI attempt was stopped before raw persistence; its owned browser/process tree was closed and the packet setting restored. No partial CardNav rows were merged. Existing gateway entity, price and coverage hashes remain identical to the pre-refresh local baseline. The source requires investigation when normal pagination is responsive; no claim of a complete CardNav fix is made. Remaining-source publication evidence is recorded in [refresh QA](../qa/data-refresh-20261129.md).


## 2026-12-22 Update (tasklist12220740)

Live diagnosis confirmed two upstream changes on `cardnav.xyz`:
1. The initial HTTP 200 list table dropped its score column (now 4 columns: sequence, info, models, payments) and added partner/supporter popover tooltips inside the info cell.
2. Both the list pagination endpoint (`/api/llm-gateway/sites.json*`) and all one-level detail pages (`/llm-gateway/<slug>`) now return `HTTP 403` with `cf-mitigated: challenge` (Cloudflare Managed Challenge).

Under `tasklist12220740` (merge `b880777ad752130e67ee775cf0db0b78f4ea9124`), `gateway.py` and `crawler.py` were updated to parse the redesigned 4-column list cleanly without leaking popover disclaimers, scope pagination to the first table, stop on disabled buttons, and fail explicitly on HTTP 403 / Cloudflare challenge without bypassing access controls or persisting empty batches (`CardNav list blocked by upstream challenge (HTTP 403)`). ISSUE-016 remains **open** while upstream Cloudflare 403 blocks CardNav pagination and detail pages; fresh gateway and shop updates now come from approved same-origin PriceAI one-level detail pages (`priceai-transit-api` and `priceai-card-subscriptions`). See [delivery-tasklist12220740.md](../qa/delivery-tasklist12220740.md).

## 2026-12-30 Resolution (tasklist12300256)

Status: **done**.

On 2026-12-29/30, `cardnav.xyz` stopped returning Cloudflare 403 on list/detail requests (441/441 pages returned HTTP 200), revealing detail-page parsing defects: `<span class="mobile-row-sequence">` leaked row numbers into `cells[1]`, hyphenated Claude version numbers (`claude-opus-5-6`) missed dotted PriceAI catalog IDs (`claude-opus-5.6`), and trailing unpriced `USD / composite` rows overwrote earlier priced channels.

Under `tasklist12300256` (Stage 1 SHA `eda03ad671e19941a09bc9c3eaef61742ae4fb36`, merged `d2d5e59`), `scripts/crawlee_collection/gateway.py` fixed nested ignore-stack cell noise filtering, exact-first hyphen-to-dot catalog matching, unpriced-row filtering before deduplication, and `MiniMax` family mapping (`99/99` Crawlee tests PASS). Full live collection (`batch-20261229193720-089656`) captured **298/298** valid gateway sites and **10,682** standard model quotes (merged cleanly and published to production with Step 5 live verification). See [release-20261230-issue009-016-sponsor.md](../qa/release-20261230-issue009-016-sponsor.md).
