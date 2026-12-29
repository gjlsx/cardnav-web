# ISSUE-017 `/api/shop-products.json` 同源修复与 `/llm-gateway` 北京时间显示统一设计定稿

- **状态**：唯一生效定稿（已吸纳程序猿 · Astra 只读审稿意见并完成取舍）
- **基线**：`main` (`5cda6c1b3f9f77972e4d01cb1eb2a191ef431b3f`)
- **任务清单**：`taskexec/cardnav-web/tasklist12300430.md`（`t12300430.p001`）
- **关联问题**：`ISSUE-017`（P1，open）、2026-12-30 Step 5 发现 #2（`/llm-gateway` 列表与详情刷新时间差 8 小时）

## 一、问题根因与审稿取舍

1. **ISSUE-017（`/api/shop-products.json` 命中陈旧 8 条 `shop-products-packed` 快照）**：
   - `src/pages/api/shop-products.json.ts:14` 在 `target` 为空时优先读 `loadPackedShopProductsSnapshot()`（键 `'shop-products-packed'`，仅由 `scripts/seed-reference-samples.ts` 写入，线上停留在 `2026-08-28 17:11:24` 的 8 条样例），而 `scripts/collection/collection_lib/publisher.py` 每次入库只刷新 `'shop-products'`（1,774 条 / 1,501 在售）与运行时表。
   - **审稿取舍（采纳程序猿最简可靠方案）**：初稿拟用 `updated_at` 门禁无法保证同秒写入顺序与内容一致性，且在 `'shop-products'` 缺失时仍会放行孤立 `shop-products-packed`（而 SSR 回退到运行时表），且在生产环境下 `shop-products-packed` 永不刷新导致门禁分支几乎成死代码。全仓确认 `/api/shop-products.json` 是 `loadPackedShopProductsSnapshot` 的唯一业务消费点，打包 1,774 条仅需毫秒级且路由已有 `max-age=14400` 缓存。**架构师正式批准**：
     - `src/pages/api/shop-products.json.ts` 一律走 `packShopProductsData(await loadShopProductsData({ target }))`，从架构上确保 SSR `/shops` 与 `/api/shop-products.json` 100% 同源（无论命中 `'shop-products'` 快照还是回退 MySQL 运行时表）。
     - 移除 `src/store.ts` 中不再使用的 `loadPackedShopProductsSnapshot()` 及无用 import/类型（若 `'shop-products-packed'` 键仅存于种子脚本，则在 `PublicSnapshotKey` 同步清理未用项）。
     - **明确批准同步更新** `test/mysql-snapshot-priority.test.ts`：将其校验更新为「保留其余 8 个活跃快照的 `loadPublicSnapshot(...)` 优先路径 + 锁定 `src/pages/api/shop-products.json.ts` 必须通过 `loadShopProductsData` 打包、不再优先读陈旧 `shop-products-packed`」；`scripts/seed-reference-samples.ts` 与 `test/reference-samples.test.ts` 不动。
2. **商品快照 `latestRefreshedAt` / `latestRefreshTime` 缺失**：
   - `publisher.py:183-184` 写 `latestRefreshedAt: None`、`latestRefreshTime: ""`，导致 `src/pages/index.astro:269`、`src/pages/sitemap-shops.xml.ts:13` 与 `packed.l`（`src/shop-products-data.ts:185`）拿不到最新刷新时间。
   - **审稿取舍（采纳）**：在 `loadShopProductsData()` 命中 `'shop-products'` 快照分支时，按 `loadMySqlShopProductsData()`（`src/store.ts:448-457`）同口径，在 `limit`/`target` 裁剪前优先取有效 `snapshot.latestRefreshedAt`；若为空/无效，则取全量 `snapshot.sites` 中有效 `lastProductRefreshSuccessAt` 的最大瞬时（按 UTC 毫秒比较，不用快照表 `updated_at`），再派生 `latestRefreshTime = formatBeijingRefreshTime(latestRefreshedAt) || snapshot.latestRefreshTime || ''`；若均无有效来源则 `latestRefreshedAt = null`、`latestRefreshTime = ''`。行级未在页面直接显示的 `refreshTime` 等不做全量 `Intl` 格式化；`packShopProductsData` 继续基于 `*At` 解析毫秒并由 `formatBeijingTime` 展示北京时间。
3. **`/llm-gateway` 列表与 `/api/llm-gateway/sites.json` 北京时间不一致**：
   - `publisher.py:190-236` 将 MySQL UTC 无时区时间字符串（如 `'2026-12-29 19:19:51'`）原样写入 `gateway-sites` 与 `gateway-models` 快照的 `createdTime` / `latestGatewayRefreshTime`。`loadGatewaySites`、`loadGatewaySiteBySlug`、`loadGatewayModels` 命中快照时未重新格式化，而详情页走 MySQL（`timezone: 'Z'`）并经 `formatBeijingRefreshTime` 输出北京时间 `'2026-12-30 03:19:51'`，相差 8 小时。
   - **审稿取舍（采纳）**：
     - 区分「时区显示一致」与「数据源字段一致」：`publisher.py` 当前站点 `createdAt`/`latestGatewayRefreshAt` 取 `sampled_at`、模型取有价 `fetched_at`，而 `loadMySqlGatewayDetail` 取真实 `created_at` 与 coverage/price 最新时间。本轮只修同一瞬时的北京时间格式化一致性，不改 `publisher.py` 字段口径，验收按同 slug / 同瞬时对照，不把无报价模型或不同源字段混为一谈。
     - 仅从有效 `*At` 派生 `*Time`，原始 `*At` 与 `sponsor: site.sponsor === true` 原样保留（不破坏 `src/seo-routes.ts:323` 的 sitemap 日期提取契约）；若 `*At` 为空/无效，原样保留既有 `*Time` 兜底，严禁对已有 `*Time` 二次 `+8h`（兼容 `seed-reference-samples.ts` 已经写好的北京时间）。

## 二、详细实现规格

### R1：共享无 Node 依赖的严格 UTC 时间解析模块（`src/time-format.ts`）

- 新建轻量纯模块 `src/time-format.ts`（零 Node 内置依赖，可供浏览器侧使用的 `src/shop-products-data.ts` 与服务端 `src/store.ts` 共同导入；**严禁**从 `src/shop-products-data.ts` 导入 `src/store.ts`）：
  - `parseUtcTimestampMs(input: string | Date | number | null | undefined): number | null`：
    - `null` / `undefined` / 空串返回 `null`；若为有效有限数字（含 `0`）直接返回该毫秒值，区分 `0` 与 `null`。
    - `Date` 实例：校验 `Number.isFinite(input.getTime())`。
    - 字符串先 `trim()`：
      - 匹配无时区日期时间 `YYYY-MM-DD[ T]HH:MM:SS(.fraction)?`：严格校验真实日历合法性（年/月/日/时/分/秒不溢出，拒绝 `2026-02-30`、`2026-13-01`、`24:00:00` 等 JS 自动进位），小数秒截取至毫秒，按 `Date.UTC(...)` 转为毫秒。
      - 匹配带时区 ISO 字符串 `YYYY-MM-DD[ T]HH:MM:SS(.fraction)?(Z|[+-]HH:MM)`：同样严格校验日期时间日历分量不溢出，保留显式 `Z` / `±HH:MM` 偏移语义。
      - 其他标准日期串（例如 `String(new Date(...))` 自带 `GMT` 的 MySQL/JS 字符串）：仅在明确可解析且无 ISO 溢出风险时交 `Date.parse`，非法返回 `null`。
  - `formatBeijingTimeMs(ms: number | null | undefined): string`：使用 `Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai', ... })` 格式化；严格判断 `typeof ms === 'number' && Number.isFinite(ms)`（保留 epoch `0` -> `'1970-01-01 08:00:00'`）。
  - `formatBeijingRefreshTime(input: string | Date | null | undefined): string`：基于 `parseUtcTimestampMs` + `formatBeijingTimeMs`，非法返回 `''`。
- `src/store.ts` 复用并继续导出 `formatBeijingRefreshTime`（兼容现有全部导入方）。
- `src/shop-products-data.ts` 复用 `parseUtcTimestampMs` 与 `formatBeijingTimeMs`（替代原 `new Date(input).getTime()` 及重复的 `beijingDateFormatter`），保证 `l`、`s[3]`、`p[8]`、`p[17]` 在 Windows (`+08:00`) 与 Linux (`UTC`) 下结果完全一致。

### R2：`/api/shop-products.json` 同源修复与 `shop-products` 快照最新时间补齐

- `src/pages/api/shop-products.json.ts`：
  - 移除 `loadPackedShopProductsSnapshot` 优先分支，统一执行：
    ```ts
    const payload = packShopProductsData(await loadShopProductsData({ target }));
    ```
  - 保留原有 `target` 参数、响应头（`content-type`、`cache-control`、`cloudflare-cdn-cache-control`、`cache-tag`）。
- `src/store.ts`：
  - 移除已无调用方的 `loadPackedShopProductsSnapshot()` 及无用 `PackedShopProductsData` import（以及 `PublicSnapshotKey` 中不再读取的 `'shop-products-packed'`，如确认无任何 TS 引用）。
  - 在 `loadShopProductsData()` 命中 `'shop-products'` 快照分支中，在 `limit`/`target` 裁剪前计算 `latestRefreshedAt`（有效 `snapshot.latestRefreshedAt` 优先，否则取全量 `snapshot.sites` 中有效 `lastProductRefreshSuccessAt` 最大瞬时，按毫秒比较，无则 `null`）和 `latestRefreshTime = formatBeijingRefreshTime(latestRefreshedAt) || snapshot.latestRefreshTime || ''`。
- `test/mysql-snapshot-priority.test.ts`：
  - 保留其余 8 个活跃快照的 `loadPublicSnapshot(...)` 断言。
  - 新增明确断言：`src/pages/api/shop-products.json.ts` 通过 `loadShopProductsData` 打包且不再调用 `loadPackedShopProductsSnapshot` / `'shop-products-packed'`。

### R3：Gateway 快照北京时间规范化

- 在 `src/store.ts` 抽出纯函数（如 `normalizeGatewaySiteSnapshotRow`、`normalizeGatewayModelSnapshotRow`）并应用于以下 3 个快照读路径：
  1. `loadGatewaySites()`（同时服务 `/llm-gateway` SSR 与 `/api/llm-gateway/sites.json`）
  2. `loadGatewaySiteBySlug()`
  3. `loadGatewayModels()`（同时服务 `/llm-gateway/models` 与 `/api/llm-gateway/models.json`）
- 规范化规则：
  - 保留原始 `createdAt`、`latestGatewayRefreshAt`、`sampledAt` 不变，保留 `sponsor: site.sponsor === true`。
  - `createdTime`：`formatBeijingRefreshTime(site.createdAt) || site.createdTime || ''`
  - `latestGatewayRefreshTime`：`formatBeijingRefreshTime(row.latestGatewayRefreshAt) || row.latestGatewayRefreshTime || ''`
  - 若 `*At` 为空或非法（含 `null` / `''`），回退保留原 `*Time`（不二次 +8h）。

### R4：回归测试与端到端核验

1. **自动化测试**（在 `test/` 下补充/新增）：
   - 时间解析与格式化：覆盖无时区空格/`T`、微秒截断、带 `Z`/`+08:00`/`-05:00`、`Date` 与 `String(Date)` GMT 串、epoch `0`、非法日历溢出（`2026-02-30 12:00:00`、`2026-12-29 24:00:00`）拒收、并在 `TZ=UTC` 与 `TZ=Asia/Shanghai` 双时区下断言输出一致。
   - `/api/shop-products.json` 与 `loadShopProductsData`：覆盖实际路由/读路径语义（含 `target` 参数、聚合后 `pc`/`ipc`/`p.length`/`x`/`l`/`s[3]`/`p[8]`/`p[17]`、`shop-products` 快照 `latestRefreshedAt` 为空时从全量 `sites` 派生最大时间不受 `productLimit`/`target` 截断、无有效时间留空、不读取陈旧 8 条 `shop-products-packed`、保留缺表回退）。
   - Gateway 快照规范化与读路径：覆盖原始 UTC `2026-12-29 19:19:51` -> `2026-12-30 03:19:51`、已有北京 `seed` 快照不二次 +8h、坏/空 `*At` 兜底原 `*Time`、模型无报价（`latestGatewayRefreshAt: null`）、站点分页与自然排序不被破坏。
   - `test/mysql-snapshot-priority.test.ts` 与全套 `pnpm test`、`pnpm run typecheck`、`PUBLIC_SITE_URL=https://aigate.live pnpm run build` 全绿。
2. **本机实测（独立只读本机 MySQL）**：
   - 在本机启动构建后的 Node standalone（只读子进程注入主仓本机 `MYSQL_*`，不在工作树写 `.env`），实测：
     - `GET /api/shop-products.json` 返回全量同批商品（与 SSR `/shops` 一致，非 8 条），`l` 非空且对应 `2026-12-29 23:03:54`（或当前本机库最新时间）。
     - `GET /api/llm-gateway/sites.json` 中 `menghuan-si` / `wokey-ai` 刷新时间与详情页 `/llm-gateway/menghuan-si` 一致为北京时间 `2026-12-30 03:19:51`。
     - 用 `ego-browser` 打开本机 `/shops` 点击「最近刷新」（升序/降序）确认不退化至 `8/8`、保持同批在售数；打开 `/llm-gateway` 与详情页确认时间一致；测试完毕关闭页面与本机测试进程。

## 三、明确不做（范围边界）

- 不改动 `scripts/collection/collection_lib/publisher.py`、`scripts/seed-reference-samples.ts`、`test/reference-samples.test.ts`、`scripts/deploy/publish_ai_lovemoney.py` 或数据库表结构。
- 本轮不改与本次缺陷无关的既有旁路时间逻辑（`src/pages/ranking-reference.astro:23`、官方价与排行榜页 `new Date` 比较、`src/catalog.ts:49` 与 `src/store.ts:552-553` 字符串排序），不声称全站所有时间比较已统一。
- 不修改 `taskexec/` 内文件（仅由架构师维护），不访问生产服务器，不执行 commit/merge/push/deploy。
