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
