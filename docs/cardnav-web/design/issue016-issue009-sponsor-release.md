# ISSUE-016 CardNav 解析修复、赞助页/SEO 合入与 ISSUE-009 发布门禁设计定稿

- **Scope**: `cardnav-web`
- **Worktree**: `D:\work\paseo-worktrees\1l0b7gf3\cardnav-issue016-009`（分支 `feat/issue016-issue009-sponsor`，基线 `56f467c6623d0531cbdeeda0e8d8c7be9aafbbcf`）
- **状态**: **已定稿（唯一生效）** — 已吸纳程序猿 · Astra（Codex Astra 账号 1 / lovemoney）阶段 0 全部审稿意见（B1–B4、S1–S4）

## 1. 背景与目标

按用户明确授权执行完整闭环：
1. 修复 **ISSUE-016**：CardNav 441 页无 403 拦截但详情页解析出 0 条有效报价。根因在于详情页模型列混入 `mobile-row-sequence` 移动端行号、部分 Claude 模型版本号使用连字符（`claude-opus-5-6` vs 目录 `claude-opus-5.6`），且同模型多渠道去重会被尾部全 `None`（`USD / composite`）行覆盖。
2. 合入并修齐主仓待发布的 **赞助页与 SEO 改动**（`src/layouts/PublicPage.astro`、`src/seo-routes.ts`、`src/components/SponsorPage.astro`、`src/pages/sponsor.astro`、`src/pages/[locale]/sponsor.astro`），解决 `activeNav` 类型、重复标题后缀、过期硬编码数字与测试同步问题。
3. 补齐 **ISSUE-009** 发布脚本防回退门禁（`scripts/deploy/publish_ai_lovemoney.py` 打包前扫描 `dist/client/` 禁止 `127.0.0.1` / `localhost` 残留 + 发布后无 `-k` 的 `aigate.live` 源站 HTTPS 探测），合入 `main` 后按 [ISSUE-009.md](../../../taskexec/cardnav-web/docs/issues/ISSUE-009.md) 与 [howtorunvpsnew.md](../../../howtorunvpsnew.md#9-标准更新流程) 完成 VPS 配置修复、全量数据刷新（含 CardNav）、`PUBLIC_SITE_URL=https://aigate.live` 重建发布与 Step 5 只读真浏览器核验。

## 2. 审稿意见裁定记录（B1–B4 / S1–S4）

| 编号 | 审稿发现 | 架构师裁定 |
|---|---|---|
| **B1** | `_MarkupParser` 的 `_ignored` 仅在 `self._info_cell` 生效且同类标签嵌套会被提前弹出；无差别跳过 `<button>` 可能误伤文本 | **全部采纳**：将 `_ignored` 改为支持嵌套计数的标签栈（进入忽略后，非 void 子标签全部入栈，外层闭合才退出）；在任意 `<td>`/`<th>` 内跳过明确的噪声节点：`class` 含 `mobile-row-sequence`、`merchant-badge*`，或带 `popover`、`role="dialog"`、`role="tooltip"`、`aria-hidden="true"` 的子树；`button` 在 `self._info_cell` 或表头 `<th>` 或弹层触发器（带 `popovertarget`/`aria-haspopup`/`aria-expanded`）内跳过，不吞掉普通数据单元格中非噪声文本。 |
| **B2** | 连续数字连字符需 `(?<=\d)-(?=\d)`；现有 `deduped` 后行覆盖前行会导致 `USD / composite` 全 `None` 行抹掉同模型真实报价 | **全部采纳**：1) 模型 ID 先精确匹配 `allowed_models`，未命中时仅将 `(?<=\d)-(?=\d)` 替换为 `.` 再查 `allowed_models`，命中才采纳标准目录 ID，绝不截断日期后缀；2) `parse_cardnav_gateway_detail` 中直接跳过 4 个 `_PRICE_FIELDS` 全为 `None` 的空报价行，绝不让全 `None` 行覆盖已解析的有效报价（同模型多条有效报价按既有稳定规则保留有价条目）。 |
| **B3** | `PublicPage.astro` 的 `activeNav` 缺少 `'sponsor'`；`sponsor.astro` 标题重复后缀；`SponsorPage.astro` 含过期数字且需通读 201–421 行；需同步 `test/` | **全部采纳**：补全 `activeNav` 联合类型含 `'sponsor'`；去掉 `sponsor.astro` / `[locale]/sponsor.astro` 手工 `- aigate.live` 后缀；通读并审校 `SponsorPage.astro` 201–421 行（清理过期硬编码 `249+`/`27+`/`170+` 为客观不误导表述，确保无旧域/无 `127.0.0.1`/无脚本或 TS 问题/390px 无溢出）；同步更新并补齐 `test/` 相关测试。 |
| **B4** | `pack_dist` 静态扫描门禁须兼容现有仅含 `dist/server/entry.mjs` 的精简单测；无 `-k` 的 `aigate.live` 探测要求部署前先完成 VPS 证书与 `aigate.live.conf` | **全部采纳**：`validate_dist_public_urls(dist_dir)` 扫描 `dist/client/` 下所有实际存在的 `robots.txt`、`sitemap*.xml`、`llms.txt` 与预渲染 `.html`（文本文件），出现 `http://127.0.0.1` 或 `http://localhost`（含带端口）即报错中止打包；`dist/client` 不存在时不阻断既有精简单测，同时新增含 `dist/client/` 正反例单测。`publish_ai_lovemoney.py` 增补 `aigate.live` HTTP 80 与无 `-k` HTTPS 443 探测并保留旧域 308 与 LikeShop 三端口探测；线上部署严格按 `ISSUE-009.md` 顺序（先配 VPS 证书与 `aigate.live.conf` 与 `.env`，再发布 `dist`）。 |
| **S1** | `_family()` 补全 `minimax` → `MiniMax` | **采纳**：在 `gateway.py:_family()` 增加 `"minimax": "MiniMax"`。 |
| **S2** | 详情页真实 8 列表格（含行号与表头弹层）回归夹具 | **采纳**：在 `test_cardnav_gateway.py` 增加脱敏后的真实 8 列详情夹具测试。 |
| **S3** | 核实 `/en/sponsor` 同时进入 `sitemap-static.xml` 与 `llms.txt` 且无重复 | **采纳**：纳入阶段 2 测试断言。 |
| **S4** | `SponsorPage.astro` 去除过期硬编码数字并核查移动端 | **采纳**：与 B3 合并落实。 |

## 3. 分阶段任务拆分

### 阶段 1（`t12300256.p001`，`collection/cardnav`）
- 文件：`scripts/crawlee_collection/gateway.py`、`scripts/crawlee_collection/tests/test_cardnav_gateway.py`
- 交付：B1 嵌套忽略栈与单元格噪声过滤、B2 版本连字符→小数点归一化与过滤全 `None` 报价防覆盖、S1 `minimax` 家族映射、S2 脱敏 8 列真实详情夹具与回归单测。
- 验证：`python -B -m unittest discover -s scripts/crawlee_collection/tests` 全绿。

### 阶段 2（`t12300256.p002`，`site/seo-sponsor-deploy`）
- 文件：`src/layouts/PublicPage.astro`、`src/seo-routes.ts`、`src/components/SponsorPage.astro`、`src/pages/sponsor.astro`、`src/pages/[locale]/sponsor.astro`、相关 `test/*.test.ts`、`scripts/deploy/publish_ai_lovemoney.py`、`scripts/deploy/tests/test_publish_boundaries.py`
- 交付：B3/S3/S4 赞助页与 SEO 改动迁入与全量修齐、B4 `dist/client/` 禁止本机 URL 打包门禁与 `aigate.live` 无 `-k` 源站探测及正反例单测。
- 验证：`pnpm test`、`pnpm run typecheck`、`PUBLIC_SITE_URL=https://aigate.live pnpm run build`（`dist/` 0 处 `127.0.0.1:3101` / `localhost:3101`）、`CARDNAV_DEPLOY_MYSQL_TEST=1 python -B -m unittest discover -s scripts/deploy/tests` 全绿。

## 4. 安全与边界约束
- 严守 raw-first 采集架构，不改数据库 schema、不改共享 Publisher、不改 `catch.config` 白名单、不绕过 Cloudflare。
- 任务树内禁止修改生产环境或直接执行部署；数据刷新与 VPS 配置/发布在 `--no-ff` 合入 `main` 后按 [ISSUE-009.md](../../../taskexec/cardnav-web/docs/issues/ISSUE-009.md) 与 [howtorunvpsnew.md](../../../howtorunvpsnew.md#9-标准更新流程) 执行，完成后派程序猿执行 Step 5 线上只读真浏览器核验。
