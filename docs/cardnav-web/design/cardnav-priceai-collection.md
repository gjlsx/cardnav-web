# CardNav 改版兼容与 PriceAI 同域一层详情采集设计规格

状态：初稿（待程序猿只读审核）  
Scope：`cardnav-web`  
工作树分支：`feat/cardnav-priceai-collection`（基线 `64359c9`）  
日期：2026-12-22（Asia/Hong_Kong）

## 1. 背景与目标

2026-12-22 数据刷新实测暴露两类问题：
1. **CardNav（`https://cardnav.xyz/llm-gateway`）**：
   - 列表页 SSR 表格已改版为 4 列（`序号 | 基本信息 | 支持模型 | 支付方式`），移除了旧版「评分」列；现行 `discover_gateway_listings()` 强校验 `cells[2]` 含数字并被第二个「详情」锚点覆盖站点名，导致 50 行仅误留 37 行且名称错乱；`LIST_ROW_SELECTOR` 也把站点表与模型表混在一起计数。
   - 翻页接口 `/api/llm-gateway/sites.json*` 与所有详情页 `/llm-gateway/<slug>` 均已返回 `HTTP 403` + `cf-mitigated: challenge`（Cloudflare Managed Challenge）。按安全红线与 `AGENTS.md`，**严禁绕过、破解或自动点击人机质询**。
2. **PriceAI（`priceai.cc`）**：
   - `priceai-transit-api`（`https://priceai.cc/api-transit`）与 `priceai-card-subscriptions`（`https://priceai.cc/channels`）均为 `HTTP 200` 无质询，但外链域名与逐模型/逐渠道报价均已下沉到同域一层详情页（`/api-transit/<slug>` 与 `/products/<slug>`）的 Next.js RSC 流（`self.__next_f.push`）中，导致只抓列表页时解析为 0 条。

本次按用户批准的**方案 1**执行，目标为：
- **不改变既有 raw-first 架构、不新增第二套 schema / staging 流水线、不绕过任何 Cloudflare / 访问控制、不跟随外部商家链接、保持浏览器并发 `MAX_CONCURRENCY = 1`**；
- **阶段 1**：修复 CardNav 新版列表解析与表格定位，显式识别并上报 `HTTP 403 / cf-mitigated: challenge`（不产出空成功或伪造记录）；
- **阶段 2**：在已批准域名 `priceai.cc` 内扩展同域一层详情白名单，修复 `priceai-transit-api`（中转站 + 模型覆盖/倍率报价）与 `priceai-card-subscriptions`（卡网商品报价）采集与解析，复用现有 `collection_raw_records` → `merge-once --batch` → 运行时表与快照链路；
- 合并回 `main` 后按 `howtorunvpsnew.md §9` 完成本机实采、显式合并、测试与 `http://127.0.0.1:3101/` 浏览器验收；线上发布前列出版本、变更与动作交用户确认。

## 2. 边界与约束

- 仅修改 `scripts/crawlee_collection/`（及相关测试与用户面文档），不改动前端 Astro 页面、`src/`、数据库表结构或 `scripts/collection/collection_lib/` 既有合并合同。
- `catch.config` 仍不能添加任意 URL；所有同域一层详情校验必须通过代码内严格白名单函数完成（禁止 query、fragment、路径穿越与跨站跳转）。
- 不得把未通过标准模型集合（`priceai-transit-models`）的模型写入中转站覆盖/价格；不得把倍率误标为 `USD / 1M tokens`；不得写入 `site.score`（运行时始终保持展示初始值 50）。
- `priceai-transit-api` 现有约 30 家活跃站；合并时遵循 24 小时新鲜度与按 `record_key` 合并规则，**不删除或清空原有未覆盖的 11 月 20 日 CardNav 中转站运行数据**。
- 严禁将原始响应正文、数据库凭据、Cookie 或导出 SQL 写入 Git 或 QA 文档。

## 3. 分阶段设计

### 阶段 1：CardNav 新版列表兼容与上游质询显式检测

涉及文件：
- `scripts/crawlee_collection/gateway.py`
- `scripts/crawlee_collection/crawler.py`
- `scripts/crawlee_collection/tests/test_cardnav_gateway.py`
- `scripts/crawlee_collection/tests/test_expand_paginated_table.py`

具体设计：
1. **`discover_gateway_listings(html)`（`gateway.py`）**：
   - 保留对旧版 5 列布局（含数字评分列）的向后兼容，同时支持新版 4 列布局（`序号 | 基本信息 | 支持模型 | 支付方式`）。
   - 解析一行时：
     - 取首个匹配 `is_allowed_cardnav_detail_url(href)` 的锚点作为 `(detail_url, name)`；若后续同 URL 锚点文本为 `"详情"` 或空，绝不覆盖首次取到的真实站点名（若首锚点文本为 `"详情"` 而同 URL 另有非 `"详情"` 锚点，则优先非 `"详情"` 文本）。
     - 仍要求同航内存在外部 `https://` 链接（host 非 `cardnav.xyz`）以提取规范 `host`。
     - 当 `cells[2]` 为纯数字评分（旧版，例如 `263.21`）时读取为 `score`；当 `cells[2]` 为模型列表（新版，无独立评分列）时不再丢弃该行，`score` 记为 `0.0`。
     - `summary` 清洗时同时剥离新版标签文案（`"访问 ↗"` / `"访问"` / `"详情"` / `"了解详情"` / `"参与赞赏"`）。
     - 自动跳过模型表行（无外部 `https://` 站链且详情链接为 `/llm-gateway/models/...`）。
2. **`expand_paginated_table(...)`（`crawler.py`）**：
   - 保持函数签名与既有单测兼容。
   - 每次点击前检查 `button.first.is_visible()` 且 **未禁用**（`is_disabled()` 为 True 时直接停止返回当前行数，避免在按钮被置灰后白等 30 秒点击超时；兼容 fake locator 未实现 `is_disabled` 的情况）。
   - CardNav 列表分页调用处将行选择器收窄为首表 `table:first-of-type tbody tr`（`LIST_ROW_SELECTOR`），避免把第二张 100 行模型表计入站点行计数。
3. **显式识别 Cloudflare / HTTP 403 质询（`crawler.py` & `gateway.py`）**：
   - 新增无副作用检测辅助函数 `is_challenge_response(status: int | None, headers: Mapping[str, str] | None, html: str)`：当 `status == 403` 且 `cf-mitigated == "challenge"`，或 HTML 标题含 `Just a moment...` / `challenges.cloudflare.com` 质询特征时返回 True。
   - 在 `_collect_cardnav_pages()` 中监听并记录列表分页 API 与详情页响应状态；若详情页返回 403/质询，不将其 HTML 放入 `detail_pages`（防止写入脏记录）。
   - 若列表发现了 `listings` 但因上游 403/质询导致 `detail_pages` 为空（`blocked_count > 0 and not detail_pages`），显式抛出带脱敏原因的 `RuntimeError`（例如 `"CardNav detail requests blocked by upstream challenge (HTTP 403 / cf-mitigated: challenge); collected 0/<N> details"`），由 CLI 汇总至 `failures` 并返回非零退出码，绝不伪装成空成功。

可测验收标准（阶段 1）：
- 新版 4 列 CardNav 列表 fixture（无评分列、含双 `/llm-gateway/<slug>` 锚点且第二个为 `"详情"`、含第二张模型表）能完整解析全部站点，`name` 为真实站名而非 `"详情"`。
- 既有旧版 5 列 fixture 测试保持通过。
- `expand_paginated_table` 遇到 `disabled` 按钮时立即停止且不抛点击超时。
- `_collect_cardnav_pages` 在详情全部返回 403/质询时抛出明确 `RuntimeError` 且不写入脏 `detail_pages`。

### 阶段 2：PriceAI 同域一层详情采集（中转站 + 卡网订阅）与文档同步

涉及文件：
- `scripts/crawlee_collection/sources.py`
- `scripts/crawlee_collection/parser.py`
- `scripts/crawlee_collection/crawler.py`
- `scripts/crawlee_collection/cli.py`
- `scripts/crawlee_collection/tests/test_sources.py`
- `scripts/crawlee_collection/tests/test_priceai_parser.py`
- `scripts/crawlee_collection/tests/test_cli.py`
- `scripts/crawlee_collection/README.md`
- `docs/collection-data-lifecycle.md`
- `docs/data-nav-and-collection.md`

具体设计：
1. **严格同域一层 URL 白名单（`sources.py`）**：
   - `is_allowed_priceai_transit_detail_url(url: str) -> bool`：仅允许 `https://priceai.cc/api-transit/<slug>`，`slug` 匹配 `^[a-z0-9][a-z0-9-]{0,120}$` 且 `slug != "models"`，禁止 query/fragment。
   - `is_allowed_priceai_product_detail_url(url: str) -> bool`：仅允许 `https://priceai.cc/products/<slug>`，`slug` 匹配 `^[a-z0-9][a-z0-9-]{0,120}$`，禁止 query/fragment。
   - 保持 `list_sources()` 现有 6 项固定不变，不新增外部域名。
2. **Next.js RSC 流重建与列表链接发现（`parser.py`）**：
   - `extract_nextjs_rsc_stream(html: str) -> str`：提取全部 `self.__next_f.push([1,"..."])` 片段并经 `json.loads` 还原转义后拼接，解决单对象被 Next.js 分片截断的问题。
   - `discover_priceai_transit_detail_urls(html: str) -> list[str]`：从 `/api-transit` 列表页提取并去重所有通过 `is_allowed_priceai_transit_detail_url` 校验的链接（保持页面出现顺序）。
   - `discover_priceai_product_detail_urls(html: str) -> list[str]`：从 `/channels` 列表页提取并去重所有通过 `is_allowed_priceai_product_detail_url` 校验的链接（保持页面出现顺序）。
3. **PriceAI 中转站详情解析与采集链路（`parser.py`, `crawler.py`, `cli.py`）**：
   - 解析函数 `parse_priceai_transit_detail(detail_url, html, *, allowed_models: set[str], observed_at: str) -> dict[str, Any] | None`：
     - 从重建的 RSC 流中定位 `"station":{...}` 与 `"prices":[...]`（使用 `json.JSONDecoder().raw_decode` 精确解码，避免脆弱正则）。
     - 校验 `station.websiteUrl`（回退 `station.apiBaseUrl`），提取规范 `host = parsed.hostname.casefold()`，跳过 `_SKIP_HOSTS`；输出规范站点根地址 `url = f"https://{host}"`（剥离推广参数与路径）。
     - 提取 `site_name = station["name"]`、`summary = station.get("summary") or ""`。
     - 提取可用率与延迟：`availability = station.get("availability") or {}`；若 `sevenDayRate` 为 `(0, 1]` 区间小数则换算为百分比 `round(rate * 100, 2)`，若已在 `(1, 100]` 则直接使用；`avgLatency7dMs`（回退 `latestLatencyMs`）取整写入 `avg_success_latency_ms`。
     - 遍历 `prices` 数组：
       - 将 `standardModel` 经 `normalize_gateway_model_id` 标准化，**仅保留命中 `allowed_models`（来自 `priceai-transit-models`）的模型**；
       - 计费单位与价格映射：
         - 当 `billingMode == "fixed"` 且 `fixedPrice` 为有效数字：`billing_unit = f"{fixedPriceCurrency or 'CNY'} / {fixedPriceUnit or '次'}"`，`input_price = float(fixedPrice)`，其余价格列为 `None`；
         - 否则当 `billingMode == "token"` 且 `inputPrice` / `outputPrice` / `cacheReadPrice` / `cacheWritePrice` 至少一项为有效数字：由于 PriceAI 中转详情 `prices` 的 token 报价口径为相对倍率（与 `modelMultiplier` / `stationGroupMultiplier` 对应），`billing_unit = "倍率"`（与现有 `gateway_model_prices` 中已有 556 条 `"倍率"` 口径一致，前端 `store.ts` 按 `(model_id, unit)` 分组比较，绝不与 `USD / 1M tokens` 混比）。
       - 同站点同 `model_id` 多分组去重：优先保留有效数值价格中最低 `(input_price, output_price)` 的分组记录（数值优于 `None`）。
     - 返回符合现有 `GATEWAY_SITE` raw 合同的字典（`provenance="priceai-browser"`，`metadata_json` 含 `availability_percent`、`avg_success_latency_ms`、`models`）。
   - `build_priceai_transit_captures(...)` 与 `PlaywrightPageFetcher.fetch_priceai_transit_captures(model_source, list_source, observed_at, max_items_per_run)`：
     - 串行抓取 `priceai-transit-models`（建标准模型集合，raw payload `rows=[]`）→ `priceai-transit-api` 列表页（raw payload `rows=[]`）→ 串行抓取白名单内一层详情页（`max_concurrency=1`，`retry_on_blocked=False`，受 `max_items_per_run` 上限约束），每个详情页生成 1 条 `SourceCapture`（`rows=[row]` 若解析有效）。
   - `cli.py`：对 `source.page_type == "transit_api"` 调用 `fetcher.fetch_priceai_transit_captures(get_source("priceai-transit-models"), source, observed_at, cap)`（若 `fetcher` 为旧 mock 未提供该方法则回退旧 `fetch_html` + `parse_priceai_page`，保持现有 CLI mock 测试兼容）。
4. **PriceAI 卡网订阅详情解析与采集链路（`parser.py`, `crawler.py`, `cli.py`）**：
   - 解析函数 `parse_priceai_product_detail(detail_url, html, *, observed_at: str) -> list[dict[str, Any]]`：
     - 从重建的 RSC 流中定位 `"offers":[...]` 精确解码；若未找到则回退到既有 `_parse_live_rows` 逻辑以兼容旧 fixture。
     - 过滤 `hidden is True` 的记录；提取 `url`（回退 `shopUrl`）的 `hostname`（跳过 `_SKIP_HOSTS`）、`sourceStoreName`、`sourceTitle`、`price`、`currency`（默认 `CNY`）、`categorySlug`（写入 `platform_family`）。
     - `stock_status`：当 `effectiveStatus` 或 `status` 为 `out_of_stock` / `sold_out` / `unavailable` / `缺货` 时记 `"out_of_stock"`，其余有效在售/低库存记 `"in_stock"`。
     - 按 `(normalized_site, canonical_sku)` 去重并取最低数值价（无数值价不覆盖有数值价）。
   - `build_priceai_subscription_captures(...)` 与 `PlaywrightPageFetcher.fetch_priceai_subscription_captures(list_source, observed_at, max_items_per_run)`：
     - 串行抓取 `https://priceai.cc/channels`（raw payload `rows=[]`）→ 发现同域 `/products/<slug>` 链接 → 串行抓取详情页（`max_concurrency=1`，`retry_on_blocked=False`），汇总去重并按 `max_items_per_run` 截断。
   - `cli.py`：对 `source.page_type == "card_subscriptions"` 调用 `fetcher.fetch_priceai_subscription_captures(source, observed_at, cap)`（同样在自定义 mock 仅实现 `fetch_html` 时平滑兼容）。
5. **文档同步**：
   - 更新 `scripts/crawlee_collection/README.md`、`docs/collection-data-lifecycle.md`、`docs/data-nav-and-collection.md`，准确记录 PriceAI 同域一层详情白名单、PriceAI 中转 `"倍率"` 价格口径与 CardNav 质询检测边界。

可测验收标准（阶段 2）：
- `python -B -m unittest discover -s scripts/crawlee_collection/tests` 全部通过（覆盖所有旧测试 + 新增 RSC 分片、白名单拒斥、中转站详情解析/倍率单位/最低价去重/标准模型过滤、卡网商品详情解析/隐藏跳过/去重与 cap、CLI 分派测试）。
- `CARDNAV_DEPLOY_MYSQL_TEST=1 python -B -m unittest discover -s scripts/deploy/tests` 在最终本机数据上全部通过。

## 4. 验证与交付计划

1. 每阶段由 `程序猿 · Astra (smith)` 在本工作树实现与自测 → `架构师 · Neon` 冻结纯产品 40 位 SHA → 干净树下由 `架构师 · Neon`（专业把关）与全新会话 `大法师 · Astra (smith)`（无阻塞即 PASS）并行双路独立验收。
2. 全部阶段双路 PASS 后归档 tasklist、`--no-ff` 合入 `main`、验证历史 SHA 可达与集成测试。
3. 在 `main` 按 `howtorunvpsnew.md §9` 执行本机实采（`priceai-official-api`、`priceai-transit-api`、`priceai-card-subscriptions`，并核查 `cardnav-gateway-details` 显式报错行为）、抽查字段与单位、显式 `merge-once --batch`、检查 `http://127.0.0.1:3101/` 真浏览器页面与部署回归测试。
4. 汇总数据变化、服务器预检结果与发布动作，**等待用户明确确认后**仅执行服务器公开数据同步，并在发布后派程序猿使用真实浏览器直连 `https://aigate.live` 逐项复验。
