# Delivery Report — tasklist12300430

- **Tasklist**: [tasklist12300430.md](../backuptask/tasklist12300430.md)
- **Overall Task**: ISSUE-017 `/api/shop-products.json` 同源修复与 `/llm-gateway` 北京时间显示统一
- **Design Source of Truth**: [docs/cardnav-web/design/issue017-shops-packed-and-gateway-tz.md](../../../../docs/cardnav-web/design/issue017-shops-packed-and-gateway-tz.md)
- **Frozen Product SHA (C1)**: `d35425dae18197f4e52fbf03a346e6d38f00818b`
- **Main Merge SHA (`--no-ff`)**: `aab8120b49f12abe7d12d43cf1c0db4ecde572bb`
- **Branch / Worktree Cleanup**: `wks_6076679843c5b59d` 已归档回收，临时分支 `fix/issue017-shops-packed-and-gateway-tz` 已在确认 `git merge-base --is-ancestor` 后删除。

## 交付内容摘要

1. **修复 `ISSUE-017`（P1）**：`src/pages/api/shop-products.json.ts` 移除陈旧 `shop-products-packed` 快照优先读取，一律由 `packShopProductsData(await loadShopProductsData({ target }))` 生成，与 `/shops` SSR 100% 同源；清理无用 `loadPackedShopProductsSnapshot()` 并同步更新 `test/mysql-snapshot-priority.test.ts` 锁定新契约。
2. **补齐 `shop-products` 快照最新时间**：`loadShopProductsData()` 命中 `shop-products` 快照时在 `productLimit`/`target` 裁剪前派生 `latestRefreshedAt` 与 `latestRefreshTime`（与运行时表 `MAX(last_product_refresh_success_at)` 同口径）。
3. **统一 Gateway 快照北京时间与浏览器安全 UTC 解析**：新增零 Node 依赖模块 `src/time-format.ts`（严格日历合法性校验防进位、区分 `0` 与 `null`），`src/store.ts` 与 `src/shop-products-data.ts` 共用；`loadGatewaySites`、`loadGatewaySiteBySlug`、`loadGatewayModels` 命中快照时统一把有效 `*At` 格式化为北京时间 `*Time`，异常/空 `*At` 回退原 `*Time` 不二次 `+8h`。

## 实测与验收结果

- **双路并行验收**：`t12300430.p001` 获 **2/2 PASS**（[t12300430.p001-dual-review.md](t12300430.p001-dual-review.md)），0 阻塞缺陷，1 条非阻塞记录（手工非法日历 GMT 字符串由 `Date.parse` 兜底，不影响 SQL/ISO 与真实 `String(Date)`）。
- **主仓合入后全量回归**：
  - `pnpm test`：**168/168 PASS**（0 skipped）
  - `pnpm run typecheck`：153 文件 **0 errors / 0 warnings / 0 hints**
  - `PUBLIC_SITE_URL=https://aigate.live pnpm run build`：通过，`validate_dist_public_urls(Path('dist'))` 通过
  - `CARDNAV_DEPLOY_MYSQL_TEST=1 python -B -m unittest discover -s scripts/deploy/tests -v`：**16/16 PASS**
  - `python -B -m unittest discover -s scripts/crawlee_collection/tests`：**99/99 PASS**
- **跳过 / Waiver**：无（1/1 任务 `done`）。
- **后续运维动作**：按用户授权（「修复把,然后推送」）执行生产重建部署、Step 5 真浏览器只读核验、关闭 `ISSUE-017` 并 `git push origin main`。
