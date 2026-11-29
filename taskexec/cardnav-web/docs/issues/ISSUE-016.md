# ISSUE-016 — CardNav list pagination exceeds the request-handler budget

Priority: P1. Status: partial; upstream interaction remains blocked. Date: 2026-11-29 (Asia/Hong_Kong).

The authorized collection/data refresh encountered four CardNav list-handler timeouts at the inherited 60-second limit. Crawlee exhausted its request retries, but the adapter returned an empty list and CLI reported success with zero records. Batch `batch-20261129144827-319984` contains only two payloads and no gateway records. It is retained locally and marked failed, never merged.

Read-only browser diagnosis observed a normal HTTP 200 list with 150 initial rows. One deferred load added 50 rows in 9.33 seconds; another click exceeded the diagnostic ten-second limit. Complete pagination can exceed a single-page 60-second handler budget. No challenge, login or page JavaScript error was observed.

The existing list crawler now has a bounded five-minute handler budget. An absent captured list after exhausted retries raises a source error. URL allowlists, source configuration, concurrency one, detail traversal and the raw/import boundary are unchanged.

Two regressions failed before their fixes and pass afterward: a paginated list requiring 100 seconds of modeled handler work completes; exhausted list requests produce an explicit error. Full Crawlee suite: 49 passed.

Runtime verification exposed an additional upstream interaction problem: normal mouse clicks time out at 30 seconds, and a separate normal keyboard diagnostic also times out. Increasing the handler budget alone does not establish complete capture. The repeated CLI attempt was stopped before raw persistence; its owned browser/process tree was closed and the packet setting restored. No partial CardNav rows were merged. Existing gateway entity, price and coverage hashes remain identical to the pre-refresh local baseline. The source requires investigation when normal pagination is responsive; no claim of a complete CardNav fix is made. Remaining-source publication evidence is recorded in [refresh QA](../qa/data-refresh-20261129.md).
