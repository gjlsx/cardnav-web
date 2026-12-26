# CardNav Web Agent Rules

## Scope and sources of truth

- This file adds concise project behavior rules. Task execution, locks, tasklist fields, commit checkpoints, and archival remain governed by `.agent-rules.md`, `tasklist_rules.md`, and `taskexec/cardnav-web/`.
- Before changing collection behavior, read the relevant current documents: `docs/data-nav-and-collection.md`, `docs/collection-data-lifecycle.md`, `docs/collection-capture-engine.md`, and `scripts/collection/README.md`. Verify any material claim in the actual source and tests.
- Keep durable architecture decisions in the existing project documents and task-specific evidence in taskexec detail, log, and QA files. Do not create duplicate architecture/status documents unless the user explicitly approves them.
- For future collection/server refreshes, follow the maintained [standard update workflow](howtorunvpsnew.md#9-标准更新流程): preflight before long collection, explicit new-batch imports, final server submission-conflict checks, verified backup/import and full preservation/browser/cleanup checks. Treat a data refresh as data-only unless code publication is also authorized; temporary recovery scripts are not permanent entry points.

## General operating guardrails

- Follow the global alert policy: schedule the prescribed alert when programmer intervention is needed and play one completion alert when entering idle. The standard completion alert is `powershell -NoProfile -Command "[console]::beep(1046,220)"`; delayed-alert implementation remains owned by the global rule.
- A message beginning `q:` is question-only: answer without modifying files, running task workflows, builds, or commits unless the user explicitly changes that scope.
- For multi-step work, give a brief `Step 1` / `Step 2` / `Validation` plan before edits. Prefer the smallest final-architecture-aligned solution; do not add one-off abstractions or temporary bypasses.
- For internal code evidence, use an absolute Windows path with an optional line number. Do not invent URL/URI-style local paths. User-facing final responses must still follow the platform's required clickable absolute file-link format.

## Tasklist execution completion

- When the user explicitly asks to execute a tasklist, continue through every task in that tasklist that is assigned to the current agent and whose dependencies are satisfied. Do not end the run merely because one task is complete.
- A task may be left unexecuted only when it belongs to another role, has an unfinished dependency, or is substantively impossible to complete and is recorded with a concrete reason as `blocked`, `partial`, or `pending`. Difficulty, elapsed time, or a need for ordinary verification is not a blocker.
- Before claiming that a user-requested tasklist execution is complete, re-read the active tasklist and inspect the current agent's locks. If any runnable task remains in `todo` or `doing`, continue it. Do not silently treat an unexecuted task as complete.
- This rule never expands user authorization: preserve approval gates, safety limits, and taskexec lock/commit/verification requirements. It does not require executing a tasklist that the user only asked to create, inspect, or review.

## Local targets and stack boundaries

- The managed local Astro/Node site is `http://127.0.0.1:3101/`. Before browser validation, check `pnpm exec astro dev status`.
- The local collection control surface is `python scripts/collection/gui.py`.
- MySQL defaults to `127.0.0.1:3306`, database `ailovemoney`; actual settings are read only from the local `.env` `MYSQL_*` values. Never expose them.
- The public Astro site only reads runtime tables and public snapshots. It must not collect sources or write collection data through a browser route.
- Current task state, resumable evidence, and verification live in `taskexec/cardnav-web/`. `docs/CURRENT_STATUS.md` is the canonical concise handoff for material project state, entry points, verification, blockers, and the advisory `Next TODO`; do not copy detailed task evidence into it.

## Confirmed collection architecture

- Collection is raw-first: approved public source -> `collection_raw_payloads` / `collection_raw_records` -> explicit independent merge/import -> existing runtime tables and public snapshots. Do not add a second schema, a second staging pipeline, or a direct runtime-write path.
- Real network collection runs locally only, after an exact source allowlist and approval are configured. Do not crawl from `ai.lovemoney.live`, follow downstream merchant links, bypass robots/access controls, handle login or CAPTCHA, or clear existing runtime data after a source failure.
- Crawlee + Playwright is the approved direction for new browser collection adapters. Preserve the existing collector files as legacy until a separately approved deletion task; new CLI and GUI paths must not invoke them.
- The merge/import worker remains default-disabled, local, singleton, and serial. It reads completed raw batches only; it does not perform browser collection.
- Collection and merge programs and their order stay hardcoded. Which allowlisted sources to run, item caps, recrawl sleep, and merge-worker intervals live in one `scripts/crawlee_collection/catch.config`. CLI, GUI buttons, and Linux one-shot/systemd all invoke that same CLI; config cannot add arbitrary URLs.

## Implementation and verification

- Keep new behavior aligned with the confirmed architecture. Do not add a fast-path script, mock-only protocol, UI-only operation, or alternate publish route that would bypass the normal raw -> merge/import lifecycle.
- Every new operational capability needs a reproducible one-line CLI path. Astro/Node changes need targeted `pnpm run typecheck`, `pnpm test`, or `pnpm run build` evidence as applicable. A browser-visible change also needs verification through the actual local browser entry point; route, build, or unit-test output alone is supporting evidence.
- Browser tooling split (`ego-browser` vs Playwright):
  - Prefer `ego-browser` (`ego-lite`; run `ego-browser skill` first) for daily browser debugging, checking UI/console/network errors, local `http://127.0.0.1:3101/` visual/interaction verification, and Step 5 post-publish read-only public site verification (`https://aigate.live` / `https://ai.lovemoney.live`). On Windows PowerShell, run `ego-browser nodejs` via a temporary UTF-8 `.mjs` file rather than multiline/Chinese `-e` strings, close tabs cleanly with `task.finish({ keep: [] })`, and do not clear profile-wide cookies/storage unless explicitly needed.
  - Keep **Crawlee + Playwright** for browser collection adapters (`scripts/crawlee_collection/`) and isolated, repeatable automated regression/E2E tests that require clean browser contexts or Playwright `route`/CDP interception. Do not migrate collection adapters or isolated automated test suites to `ego-browser`.
- Preserve unrelated working-tree edits. Prefer small scoped changes, remove only code made unused by the same approved change, and state pre-existing test failures separately.

## MySQL and sensitive data

- A collection batch uses one scoped MySQL session/transaction across reads, writes, and derived refreshes. Parameterize values, use bounded timeout/reconnect only for known transient failures, roll back before retry, and never reconnect per row or SQL statement.
- Never commit or log database credentials, connection strings, cookies, CAPTCHA data, tokens, private keys, exported dumps, or complete third-party response bodies. Raw public responses belong only in the local audit storage governed by the collection lifecycle.
