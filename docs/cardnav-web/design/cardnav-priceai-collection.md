# CardNav 改版兼容与 PriceAI 同域一层详情采集设计规格（定稿）

状态：已定稿（已吸纳程序猿只读审稿 B1–B5 / I1–I7 / S1–S4 全部裁定）  
Scope：`cardnav-web`  
工作树分支：`feat/cardnav-priceai-collection`（基线 `64359c9`；初稿历史见 `9adedd1421a1ded3b155e3f5bc4ff9d2d46e1292`）  
日期：2026-12-22（Asia/Hong_Kong）

## 1. 背景与目标

2026-12-22 实测确认两类上游变化：
1. **CardNav（`https://cardnav.xyz/llm-gateway`）**：
   - 首屏 SSR 站点表已改版为 4 列（`序号 | 基本信息 | 支持模型 | 支付方式`），移除了旧版「评分」列；现行 `discover_gateway_listings()` 强校验 `cells[2]` 含数字并被第二个「详情」锚点覆盖站点名，导致 50 行仅误留 37 行且名称错乱；分页计数也未限定首张站点表。
   - 翻页接口 `/api/llm-gateway/sites.json*` 与所有一层详情页 `/llm-gateway/<slug>` 均已返回 `HTTP 403` + `cf-mitigated: challenge`（Cloudflare Managed Challenge）。按系统安全红线与 `AGENTS.md`，**严禁绕过、破解或自动点击人机质询**。
2. **PriceAI（`priceai.cc`）**：
   - `priceai-transit-api`（`https://priceai.cc/api-transit`）与 `priceai-card-subscriptions`（`https://priceai.cc/channels`）及其同域一层详情页（`/api-transit/<slug>`、`/products/<slug>`）均返回 `HTTP 200` 且无质询，真实站点域名、可用率、逐模型报价与卡网渠道报价均以结构化 Next.js RSC 流（`self.__next_f.push`）存在一层详情页中。

本次按用户批准的**方案 1**分两阶段交付：
- **阶段 1（`t12220740.p001`）**：修复 CardNav 新版列表解析、首表分页作用域、禁用按钮停止与 Crawlee 403/质询显式检测（含未进入业务 handler 的 403 阻断）。
- **阶段 2（`t12220740.p002`）**：在既有已批准域 `priceai.cc` 内扩展同域一层详情白名单，实现 `priceai-transit-api` 与 `priceai-card-subscriptions` 的 RSC 解析与串行采集，并同步更新用户面采集文档。

## 2. 架构边界与关键裁定（回应审稿 B1–B5 / I1–I7 / S1–S4）

1. **不动共享层与前端**：严禁修改 `src/`、数据库 schema 及 `scripts/collection/collection_lib/`（保留既有 raw-first 事务与 `PublicPublisher` / `RuntimeImporter` 合同），严禁新增第二套流水线或绕过防护。浏览器采集并发固定 `MAX_CONCURRENCY = 1`。
2. **B1（卡网库存真实性裁定）**：因既有 `PublicPublisher._publish_shop()` 将 `shop_products.in_stock` 固定写为 `TRUE`，本轮严守不改共享 Publisher 的范围，**仅在报价明确为在售/低库存（`effectiveStatus` 属于 `{"available", "in_stock", "low_stock"}` 或未给 `effectiveStatus` 时 `status` 属于 `{"available", "in_stock", "low_stock"}`）、未隐藏（`hidden is not True`）且价格为合法非负有限数字时输出可导入记录**；缺货、未知状态、隐藏商品只留在原始 payload，不生成可导入记录。已知限制：该策略不会把历史已入库的在售商品改标为缺货，须在文档与验收中明示。
3. **B2（中转站历史有效价格保护与覆盖边界裁定）**：
   - 标准模型集合（`parse_priceai_standard_models(model_html)`）为空时，整个来源直接抛出 `RuntimeError` 失败，不生成空批次或误删数据。
   - 对 CardNav 与 PriceAI 两个中转详情解析链路：单站详情结构缺失、解析异常、标准模型命中为 0 或可识别有效报价为 0 时，**只保留 raw payload（`rows=[]`），不生成该站可导入记录**，防止空模型/无报价记录经 `PublicPublisher` 清空同站历史价格。
   - 当发现的候选站点 `> 0` 但最终有效可导入站点数为 0 时，显式抛出 `RuntimeError`，绝不返回空成功。
   - **数据覆盖精确口径**：未受影响的既有稳定键（例如原 CardNav 474 站中未被 PriceAI 覆盖的站点）在运行库中原样保留；若某中转站与 PriceAI 命中同一稳定键且 PriceAI 产出有效完整报价，则按既有 `PublicPublisher` 合同整站刷新（PriceAI 聚合优先级高于 CardNav）。
4. **B3（商品站点键与 SKU 身份合同裁定）**：
   - 站点归一：保留有意义子域（如 `pay.ldxp.cn`、`shop.mfttai.com`、`faka.redeemgpt.com`），仅剥离前导 `www.`（当 `host.startswith("www.") and host.count(".") >= 2`，例如 `www.16688.com.cn` → `16688.com.cn`），确保与既有 `collected-16688.com.cn` 站点键一致且不重复加 `collected-`。
   - SKU 与展示字段：使用与 `contracts.py` 一致的 Unicode slug（`re.sub(r"[^\w]+", "-", text.strip().casefold(), flags=re.UNICODE).strip("-_")`）处理 `canonical_sku`，保留纯中文标题而不丢失；`model_or_plan` 与 `display_name` 均写入清洗后的非空 `sourceTitle`（与既有 `shop_products.standard_product` 和前端 `catalog.ts` 兼容），`platform_family` 写入 `categorySlug`。
   - 全局去重（回应 I4）：在构建 captures 前按来源全局去重，同时防止同 `(normalized_site, canonical_sku)` 及同 `(normalized_site, model_or_plan)` 重复写入（取最低有效数值价，获选记录仍挂接其真实来源详情页 payload）。
5. **B4（PriceAI 中转报价口径、多单位去重与模型家族裁定）**：
   - 经 2026-12-22 实测 3 家 PriceAI 中转站共 343 条 `prices` 数据验证：
     - `billingMode == "token"`：实测 317/332 条中 `inputPrice == outputPrice == cacheReadPrice == cacheWritePrice == modelMultiplier`，其余 15/332 条四列为空但提供 `modelMultiplier` / `stationGroupMultiplier`。定稿规则：仅当存在合法非负有限数字 `modelMultiplier` 或 `stationGroupMultiplier`（拒绝 `bool`、负数、`NaN`、`Inf`，保留合法 `0`）且 token 四价列与之语义一致（或四价列全空时由 `modelMultiplier` 填入 `input_price`/`output_price`，`cache_*` 为 `None`），写入 `billing_unit = "倍率"`，**严禁二次乘算**。若 `billingMode == "token"` 但既无 multiplier 线索也无明确单位说明，则跳过不推测。
     - `billingMode in {"per_request", "fixed"}`：必须具备合法非负有限数字 `fixedPrice`、非空 `fixedPriceCurrency` 与非空 `fixedPriceUnit`；其中 `fixedPriceUnit == "request"` 映射为 `"次"`，生成 `billing_unit = f"{currency} / 次"`（其他明确单位为 `f"{currency} / {unit}"`），写入 `input_price = float(fixedPrice)`，其余三列为 `None`。
     - 未知 `billingMode`、非法数值或单位不明：一律跳过，不生成推测报价。
   - **同站多分组去重**：去重键改为 `(model_id, billing_unit)`（绝不跨单位混比！），同单位内按 `(input_price, output_price)` 最小优先（有效数字优于 `None`），**整组完整保留获选分组的四列价格，禁止跨分组拼接字段**。
   - **`model_family` 映射**：复用共享模型家族映射（覆盖 `gpt`、`claude`、`gemini`、`grok`、`glm`、`deepseek`、`kimi`、`qwen`、`doubao`、`minimax`、`llama`、`mistral` 等，避免一律落为 `Other`）。
6. **B5（Crawlee 1.9.3 HTTP 403 / 质询检测裁定）**：
   - 在 `PlaywrightCrawler` 注册 `pre_navigation_hook` 绑定 `page.on("response", ...)`，并配置错误处理回调（`error_handler` / `failed_request_handler`），捕获在业务 handler 尚未执行前即由 Crawlee 抛出 `HttpClientStatusCodeError` 拦截的 HTTP 403 / `cf-mitigated: challenge` 响应，以及列表分页 XHR 403/质询与 200 质询页（标题 `Just a moment...` 或 `challenges.cloudflare.com`）。
   - 普通 403 与带 `cf-mitigated: challenge` 的 403 均视为上游阻断，**一旦确认质询/403 阻断即停止继续批量抓剩余受阻详情（不重试、不绕过）**；当 `listings > 0` 且有效详情数为 0 时，无论是否成功拿到响应头均抛出明确脱敏 `RuntimeError`。
7. **其他架构约束（I1–I7、S1–S4）**：
   - **I1（首表精确作用域）**：CardNav 站点表定位与 `wait_for_function` 行数等待统一使用同一首表作用域（例如 `page.locator("table").first.locator("tbody tr")` 与对应 `document.querySelector("table")?.querySelectorAll("tbody tr").length`，不再用会匹配多父容器多表的 `table:first-of-type`）；同步升级单测 fake locator 以真实校验选择器与 `is_disabled()`（S3）。
   - **I5（`max_items_per_run` 语义）**：`0` 表示不限；中转站按有效/候选站点数上限截断（绝不截断单站内模型报价）；卡网商品按全局去重后的有效商品记录数截断（发现的商品详情页列表不受低 cap 过早遗漏，若 `max_items_per_run > 0` 且商品记录已足够可在必要时止步或截断最终去重记录）。
   - **I6（重定向与 URL 严格校验）**：对原始请求 URL 和实际导航落点 `page.url` 同时执行白名单校验，拒绝 query、fragment、路径穿越、userinfo、非标准端口及跨域重定向。
   - **I7（超时与独立请求预算）**：保留 CardNav 列表 5 分钟预算；CardNav 详情与 PriceAI 详情均为每页独立请求（不把整批串行详情塞进单个 handler），每详情页设明确独立预算（如 2 分钟）。
   - **S1 / S2 / S4**：不给生产代码加旧 mock 回退分支（同步更新 `test_cli.py` 的 `_Fetcher`）；新版产品详情结构缺失时不盲目回退 `_parse_live_rows`；`GatewayListing.score` 改为 `float | None = None`，无评分列时保持 `None` 不伪造 `0.0`。

## 3. 分阶段实施方案

### 阶段 1（`t12220740.p001`）：CardNav 新版列表兼容与上游质询显式检测

改动范围：
- `scripts/crawlee_collection/gateway.py`
- `scripts/crawlee_collection/crawler.py`
- `scripts/crawlee_collection/tests/test_cardnav_gateway.py`
- `scripts/crawlee_collection/tests/test_expand_paginated_table.py`

实现要点：
1. `GatewayListing.score: float | None = None`；`discover_gateway_listings(html)` 按列结构识别新旧两版（先看表头或单元格数与 `cells[2]` 是否为纯数值评分，防止模型名里的数字被误当评分）；同 URL 多锚点时优先保留非 `"详情"` 文本作为站名；摘要清洗仅剥离已知 UI 标签/外部 URL 而不误删正文正常词汇；跳过模型表行。
2. `build_cardnav_captures` 强校验 `allowed_models` 非空；单个详情页解析出 0 个命中标准模型或 0 个有效报价时仅保留 raw payload（`rows=[]`），不发出空模型记录清空历史价格。
3. `expand_paginated_table` 增加禁用按钮判断（`await button.first.is_disabled()`）；CardNav 列表分页采用首表作用域计数并保持与 `wait_for_function` 一致。
4. `is_challenge_response(status, headers, html)` + `_collect_cardnav_pages` 的 `pre_navigation_hook` / 错误回调检测 403/质询（含主导航 403、分页 API 403、200 质询页、普通 403）；确认详情阻断即中止剩余详情请求并抛出明确 `RuntimeError`；`listings > 0` 且有效详情数为 0 时必定报错。
5. 补齐阶段 1 回归测试（双父容器双表、双详情锚点顺序互换、含数字模型名、旧版评分、禁用按钮、5 分钟预算、403 未进入 handler、分页受阻、200 质询页、普通 403、详情全败/部分失败、空标准模型目录与空报价保护）。

### 阶段 2（`t12220740.p002`）：PriceAI 同域一层详情采集（中转站 + 卡网订阅）与文档同步

改动范围：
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

实现要点：
1. `sources.py` 新增严格校验：`is_allowed_priceai_transit_detail_url(url)`（仅 `https://priceai.cc/api-transit/<safe-slug>` 且排除 `models`、无 query/fragment/userinfo/非默认端口）与 `is_allowed_priceai_product_detail_url(url)`（仅 `https://priceai.cc/products/<safe-slug>`，同样严格校验）。
2. `parser.py` 新增：
   - `extract_nextjs_rsc_stream(html)`：按出现顺序精确解转义并拼接 `[1, "..."]` 片段；
   - `discover_priceai_transit_detail_urls(html)` 与 `discover_priceai_product_detail_urls(html)`；
   - `parse_priceai_transit_detail(detail_url, html, *, allowed_models, observed_at)` 与 `build_priceai_transit_captures(...)`（同业务块 `station`+`prices` 精确 `raw_decode`，严格实现 B2/B4/I2/I4/I5）；
   - `parse_priceai_product_detail(detail_url, html, *, observed_at)` 与 `build_priceai_subscription_captures(...)`（精确解码 `offers`，严格实现 B1/B3/I4/I5/S2）。
3. `crawler.py` 新增共用小型串行详情抓取助手（`max_concurrency=1`、`retry_on_blocked=False`、校验原始 URL 与最终落点 `page.url`、每页独立预算与质询/403 感知），对外暴露 `fetch_priceai_transit_captures(...)` 与 `fetch_priceai_subscription_captures(...)`。
4. `cli.py` 将 `transit_api` 路由至 `fetch_priceai_transit_captures(get_source("priceai-transit-models"), source, observed_at, cap)`，将 `card_subscriptions` 路由至 `fetch_priceai_subscription_captures(source, observed_at, cap)`；同步更新 `test_cli.py` 的 `_Fetcher`（不加生产 mock 回退）。
5. 补齐阶段 2 全套单测及 `normalize_raw_observation` + recording repository 集成合同测试（验证 `PublicPublisher` SQL 参数、站点 ID、SKU、库存、多单位模型价格与快照重建，无需连接真实库）。
6. 同步更新 `scripts/crawlee_collection/README.md`、`docs/collection-data-lifecycle.md`、`docs/data-nav-and-collection.md`。

## 4. 验收与发布门禁

- 每阶段冻结纯产品 40 位 SHA 后，由 `架构师 · Neon`（专业严格把关）与全新会话 `大法师 · Astra (smith)`（无阻塞即 PASS）并行双路独立验收。
- 全部阶段 `done` 后归档任务表、`--no-ff` 合入 `main`、核验 SHA 可达性并运行全套 `scripts/crawlee_collection/tests`。
- 在 `main` 按 `howtorunvpsnew.md §9` 执行本机实采（`priceai-official-api`、`priceai-transit-api`、`priceai-card-subscriptions` 及验证 `cardnav-gateway-details` 显式报错）、显式 `merge-once --batch`、运行 `CARDNAV_DEPLOY_MYSQL_TEST=1` 发布回归测试及 `http://127.0.0.1:3101/` 本机浏览器复验。
- 线上公开数据同步及远端 `git push` 必须列明具体数据变化、备份策略与操作动作，**经用户确认后执行**；线上发布后派程序猿使用真实浏览器直连 `https://aigate.live` 逐项复验。
