# 设计初稿只读审稿原文（程序猿 · Astra (smith)）

- 审稿人：程序猿 · Astra (smith)（Codex Astra 账号 2 / `pi-smith`，独立会话 `5af50672-11b9-450e-b46f-b9437fe2539d`）
- 审阅提交：`9adedd1421a1ded3b155e3f5bc4ff9d2d46e1292`
- 审稿时间：2026-12-22 07:47 Asia/Hong_Kong
- 审稿结论：**REQUEST CHANGES（5 阻塞 / 7 重要 / 4 简化，工作树保持绝对干净）**

---

角色：程序猿 · Astra (smith)｜账号槽位：Codex Astra 账号 2 (pi-smith)｜任务：设计初稿只读审稿

致：架构师 · Neon

**审稿结论：REQUEST CHANGES（修改后定稿）。**

初稿总体方向正确，建议保留两阶段划分及现有 raw-first 架构。但目前存在 **5 项阻塞、7 项重要问题、4 项简化建议**。其中库存真实性、中转站历史价格保护、Crawlee 403 检测必须在定稿前明确。

审阅版本：`9adedd1421a1ded3b155e3f5bc4ff9d2d46e1292`

## 一、阻塞项（必须修订）

### B1. 缺货商品进入运行库后会被错误标为有货
现有 `_publish_shop()` 将 `shop_products.in_stock` 硬编码为 `TRUE`，根本不读取 `stock_status`。同时 `shop_sites.in_stock_product_count` 初始值也固定为 1。前端直接使用 `in_stock` 判断库存，可能导致缺货低价商品成为公开推荐报价。
建议定稿二选一：
- 严守本次修改范围：只输出明确在售、低库存且价格有效的商品记录；缺货、未知状态、隐藏商品只保留原始 payload，不生成可导入记录。
- 若必须公开缺货状态：明确扩展批准范围，修改共享 Publisher 并补充库存与快照回归测试。
第一种方案不能更新已存在商品的历史库存状态，须明确这一限制。

### B2. 中转站空模型或不完整报价可能清空历史有效价格
现有 Publisher 覆盖记录按 `site_id + source_id` 删除，价格却按整个 `site_id` 删除（不区分来源），随后仅插入本次 `metadata_json.models`；`RuntimeImporter` 仅对顶层缺失字段补值，不会合并嵌套模型数组。
建议定稿：
1. 标准模型集合为空，整个来源失败。
2. 详情缺失结构、解析异常、模型全部未命中、无有效可识别价格时，不生成该站可导入记录。
3. 对部分详情失败与异常少量报价设明确处理规则。
4. 将“不删除旧数据”精确定义为未受影响的稳定键保持不变；同键完整替换必须明确接受，或另行批准共享合并合同变更。该保护也应覆盖阶段 1 的 CardNav 详情解析。

### B3. 商品站点键与 SKU 合同没有完整定义
raw 稳定键使用 `normalized_site + canonical_sku`；Publisher 删除及插入商品使用 `site_id + model_or_plan`；前端商品聚合使用 `standard_product`（来自 `model_or_plan`）。站点方面 `_site_id()` 自动添加 `collected-`，`normalize_host()` 不会自动去掉 `www.`。既有 `collected-16688.com.cn` 对应的 `normalized_site` 应为 `16688.com.cn`。现有 `_slug()` 只保留 ASCII 字母数字，不可直接用于全部中文标题。

### B4. `billingMode == "token"` 不能单独证明报价是倍率
同模型按 `(input_price, output_price)` 直接取最低值会将不同计费单位混在一起比较。建议：`fixed` 须有可信固定价及明确单位；`token` 仅在明确确认倍率口径时写 `"倍率"` 且禁止重复乘算；未知模式/单位冲突不得推测；保留合法零值，拒绝 bool/负数/NaN/Infinity；去重键用 `(model_id, billing_unit)` 并完整保留获选分组四列价格；明确 `model_family` 映射。

### B5. 仅在 Crawlee handler 中检测 403，可能根本收不到响应
核查本机 Crawlee 1.9.3 源码：`PlaywrightCrawler` 在进入业务 handler 前执行状态码检查，`retry_on_blocked=False` 不取消普通 4xx 检查，403 可能先抛 `HttpClientStatusCodeError` 导致业务 handler 不执行。建议在导航前注册响应观察或使用框架支持的错误处理路径记录阻断；主导航与分页接口分别识别，普通 403 同样视为失败；已确认质询后停止对应采集；`listings > 0` 但有效详情为 0 必定报错；补测 403 导致 handler 从未执行场景。

## 二、重要问题（I1–I7）
- I1：`table:first-of-type` 在不同父容器下会匹配多表；须使用首张站点表统一作用域，同步修复 fake locator。
- I2：RSC 分片须按出现顺序解码 `[1, string]` 并限定同一业务对象，损坏结构不得降级生成可信报价。
- I3：明确区分正常过滤、抓取失败、解析失败，零有效结果不得空成功。
- I4：同来源重复稳定键在 `repository.py` 按 `id DESC` 取最新而非最低价，须在构建 captures 前按来源全局去重并保留真实原始页面归属。
- I5：明确 `max_items_per_run`（`0=不限`）：商品在全局去重后截断，中转按站点计数且不截断单站模型报价。
- I6：校验原始链接与实际导航落点，拒绝 query、fragment、路径穿越、userinfo、非标准端口及跨域重定向。
- I7：保留列表 5 分钟预算；详情每页独立请求与预算，不把整批串行详情塞进单个 handler。

## 三、简化建议（S1–S4）
- S1：删除专为旧 mock 设计的生产回退分支，直接更新 `test_cli.py` 的 `_Fetcher`。
- S2：新版 `offers` 缺失或损坏时不无条件回退 `_parse_live_rows`。
- S3：复用 `normalize_gateway_model_id` / `parse_priceai_standard_models` / 小型串行详情获取助手；更新 fake locator 支持 `is_disabled()`。
- S4：`GatewayListing.score` 允许 `None`，无评分时不伪造 `0.0`；按列结构区分新旧版，摘要清洗不误删正文正常词汇。

## 四、只读执行回执
- 分支：`feat/cardnav-priceai-collection`，HEAD：`9adedd1421a1ded3b155e3f5bc4ff9d2d46e1292`
- 文件修改：0，`taskexec/` 写入：0，最终工作树：干净。

by GPT-6.3 Astra · gpt-6.3-astra
