# Final Delivery Closure — tasklist12220740

- Scope: `cardnav-web`
- Tasklist (archived): [tasklist12220740.md](../backuptask/tasklist12220740.md)
- Active design specification: [docs/cardnav-web/design/cardnav-priceai-collection.md](../../../../docs/cardnav-web/design/cardnav-priceai-collection.md)
- Delivery date: `2026-12-22 09:08 Asia/Hong_Kong`
- Local delivery status: **COMPLETED & VERIFIED**
- Remote push / production publish status: **COMPLETED & VERIFIED (Step 5 real-browser 11/11 PASS + `git push origin main`)** — 详见 [data-refresh-20261222-priceai.md](data-refresh-20261222-priceai.md)

## 1. Git Merge & SHA Reachability

- Baseline on `main`: `64359c9`（合并时主分支无任何产品/依赖/规格漂移）
- `--no-ff` Merge SHA on `main`: `b880777ad752130e67ee775cf0db0b78f4ea9124`
- Local tag: none（数据同步任务，不单独打产品构建 tag）
- Referenced product SHAs reachability (`git merge-base --is-ancestor <SHA> main`):
  - `a3a3019ac235404f71cf06e5c5d4cccd8e2390ae`（Stage 1 r1）：`True`
  - `110d387c6f0198894c6fe0547570f392d4770624`（Stage 1 r2 final PASS）：`True`
  - `d4b5fc0044c8eaeee1225a5113c43855f15c2088`（Stage 2 r1）：`True`
  - `47bf9ca8a1b7070d6186b972d74ead4a6a7f87b4`（Stage 2 r2 final PASS）：`True`

## 2. Main-Branch Verification & Real Local Collection

- Crawlee unit & contract suite on `main`:
  - `python -B -m unittest discover -s scripts/crawlee_collection/tests` → **96/96 PASS**（2.987s）
- Deployment real MySQL TEMP-table suite on final local data:
  - `CARDNAV_DEPLOY_MYSQL_TEST=1 python -B -m unittest discover -s scripts/deploy/tests` → **12/12 PASS**（3.363s，导出 `public-runtime` SQL 5,551,465 bytes）
- Real local serial collections & explicit merges (`howtorunvpsnew.md §9`):
  - Local `max_allowed_packet`: `67,108,864`（global & session，原值已达 64 MiB 未改动）
  - `priceai-transit-api`: `batch-20261222010102-333186` → `raw_completed`（30/30 站有效、1,359 条标准模型报价：倍率 1,245 / `CNY / 次` 106 / `CNY / image` 6 / `CNY / video` 2，0 失败）→ 显式 `merge-once` 后 `imported`（`runtime_writes=30`, `skipped_manual=0`）。
  - `priceai-card-subscriptions`: `batch-20261222010455-007096` → `raw_completed`（68/68 页、810 条有效在售 CNY 商品、分布 `16688.com.cn` 480 / `wzyp.cn` 324 / `16688.store` 6，0 失败）→ 显式 `merge-once` 后 `imported`（`runtime_writes=810`, `skipped_manual=0`）。
  - `cardnav-gateway-details`: 实采明确输出 `{"failures": [{"source_id": "cardnav-gateway-details", "error": "CardNav list blocked by upstream challenge (HTTP 403)"}], "batch_id": null, "stats": {"raw_records": 0}}`（退出码 `1`，未写入脏批次，未清空既有中转站数据）。
  - Historical `raw_completed` queue: **58 → 58**（零历史批次被误清空）。
- Local runtime tables after merge:
  - `gateway_sites`: `595 → 620`（其中 30 站更新至 `2026-12-22`）
  - `gateway_model_prices`: `7,649 → 8,907`（1,359 条更新至 `2026-12-22`）
  - `gateway_model_coverage`: `7,834 → 9,101`
  - `shop_sites`: `27 → 28`（新增 `collected-16688.store`，既有 `collected-16688.com.cn` 与 `collected-wzyp.cn` 复用无重复）
  - `shop_products`: `327 → 1,129`（810 条更新至 `2026-12-22`）
  - `official_prices`: `37`（保持不变）
  - `public_snapshot_entries`: `11`（全部 `SHA2(payload, 256)` 已记录）
- Local Snapshot `SHA2(payload, 256)`:
  - `gateway-models`: `c1882230d6deb52da2921be41e5fbcaef5c3e29a8268f0a4c59333b2dbc8b255`
  - `gateway-reference-ranking`: `ed827abc7d05372ed887aa6f6d5af00a66161dddb2b360b6f63ef490062a4fcf`
  - `gateway-sites`: `b995e96a38bae8a635eecf9ec5b8a1b445f92dfb7337d12e1d590d3706e9418f`
  - `homepage-announcement`: `9bb4ec64bf29846b0da5d20f6626d030ac8cc49bbb419296ad10202c413eea11`
  - `model-leaderboard-task-slugs`: `c3300ebd1d38fe91c3a171364047674a5763a34575bbdd29f087101038b2d813`
  - `model-leaderboards`: `10be4959427d2f01de2d412a3e435467f6d9edf2bf6da5d89c53e4f2a9dc950b`
  - `official-price-catalog`: `fbe45afab91094df77d854e8c99e1128ab131ad7d34c90badad6a1aa666fb0c1`
  - `official-prices`: `33874f51ec88614c5cf6f836929ba07e27720b3cd0f7348f2320e75b4a845d0b`
  - `popular-search-terms`: `f232e2d1dcc990e37102a379d5e29bea696a6f2c0637da8a7d0e9d8500d8836c`
  - `shop-products`: `e73469d61da8aecceacfa5f014f7c50ffdef2ac24ab0cbfa548a6532a9091772`
  - `shop-products-packed`: `bbcb42e93b57179f01e1ccb15db0293563c0348e390473ba44fd1bd1f89d3ed9`
- Local browser check (`http://127.0.0.1:3101/`, Playwright):
  - `/`, `/llm-gateway`（显示 `620` 及 `2026-12-22`）, `/llm-gateway/api-wenyunai-top`（显示 `问耘AI`、`倍率`、`34` 报价）, `/shops`（显示 `2026-12-22`）, `/official-price`（`grok-ultra` / `alibaba-happyhorse`）, `/model-leaderboard`, `/en` 均返回 `200`；
  - 390px 移动端 `/`, `/en`, `/llm-gateway`, `/shops` 全部 `overflow=False`。

## 3. Worktree / Session Cleanup & Preservation

- Paseo temporary workspace `wks_a49ff46059de7008` archived and directory removed (`removedDirectory: true`); 6 child agent sessions archived.
- Temporary local branch `feat/cardnav-priceai-collection` deleted (`git branch -d`).
- Pre-existing unrelated working-tree edits on `main`（sponsor pages & SEO edits in `src/`）preserved untouched and excluded from commits/publication.

## 4. Production Publish & Step 5 Post-Publish Verification (Completed)

- Confirmed by user (`确认发布，合并冲突，Git push`).
- Data-only SQL sync (`5,551,465` bytes, SHA-256 `54e650d126b9d6210c1517d4897f8de8c58c025f87a462a2ca8b0c72c0d75eb2`) completed on `206.119.177.74` with pre-import verified backup `ailovemoney-20261222-170433.sql.gz` (`17,981,167` bytes).
- Approved `hziai.cc` submission replaced cleanly by `collected-hziai.cc` (`/llm-gateway/hziai-cc`); remaining 41 remote-only gateways, 25 remote-only shops, 13 non-public tables, `dist`, and `.env` preserved with verified fingerprints; 11/11 snapshots byte-identical to local.
- Step 5 real Chromium verification on `https://aigate.live` by `程序猿 · Astra (smith)` (session `e063723c-5e46-49c0-9673-c2f5c0078047`): **11/11 PASS** (archived after completion).
- Full publish QA: [data-refresh-20261222-priceai.md](data-refresh-20261222-priceai.md).
- External evidence / screenshots: none outside repository; all QA receipts stored inside `taskexec/cardnav-web/docs/qa/`.
- Cross-project changes: none.
- Known limitations: B1（卡网仅入库在售/低库存商品，不把历史在售商品改标为缺货）；CardNav 上游翻页与详情仍被 Cloudflare 403 质询阻断（ISSUE-016 保持 open）；Hvoy `data.json` 仍 404（保留 11 月 29 日参考榜）。
