# AIGATE 采集数据生命周期（当前规则）

采集规则核对：2026-12-22（原始规则确认于 2026-08-29）
适用范围：本机 Python 采集器、`ailovemoney` MySQL、桌面总控台。本文取代旧文档中的 `raw -> staging -> 自动发布` 描述。

2026-10-27 操作补充：以后按[标准更新流程](../howtorunvpsnew.md#9-标准更新流程)进行人工更新。预检包大小、逐来源保存、只合并明确新 batch、检查服务器独有提交冲突、验证备份和结果；这些操作优化不改变下述 raw-first 合同，不开启循环或计划任务。

## 唯一数据流

```text
一个或多个来源选入同一 collection batch
  -> 记录来源原始响应（raw payload）
  -> 简单清洗，写项目统一格式的 collection_raw_records
  -> 人工点击或独立启用的定时 merge/import
  -> 合并、去重、整合后事务写入运行时实体表和 public snapshots
  -> 运行时表入库即是发布
```

采集和 merge/import 是两个独立步骤。采集、循环采集、fixture 测试、dry-run 均只写 raw；它们不得写运行时实体表或 `public_snapshot_entries`。在本机数据链路内不另建“发布副本”或 staging 发布层：`merge_import_batch` 对本机运行时表及完整快照的一次 MySQL 事务就是本机公开数据更新。获批同步 VPS 时，另外导出合并后的公开表、通过认证通道传输 SQL 并在服务器导入；这是部署步骤，不传 raw，也不改变采集/合并合同。

## 程序写死、参数走 `catch.config`

采集程序、解析程序、merge/import 入库程序和它们的调用顺序写死：`PlaywrightCrawler` 只写 raw，独立 merge worker 只读 `raw_completed` batch 再入运行库/快照。不得再加第二条流水线、平行 schema 或 GUI 自有协议。

可变项只放在同一份 `scripts/crawlee_collection/catch.config`（仓库内模板为 `catch.config.example`）：采集哪些已登记来源、每项上限、重采 sleep/间隔、merge worker 是否启用及其轮询间隔。精确 allowlist URL 仍在代码里，配置不能增加任意 URL。所有 CLI、未来 GUI 按钮和 Linux 一键/systemd 都只调用同一套 CLI，并由该 CLI 读取这份配置；不要为 GUI 或服务器再复制一份参数。

### 中转与卡网详情

- PriceAI 中转与 CardNav 先从 `https://priceai.cc/api-transit/models` 建立标准模型集合。目录仅存 raw，不发布排行。模型名去首尾空白、合并连续空白、Unicode casefold 后用 `-` 替换空格。只读各自列表中出现的同域一层详情：PriceAI `/api-transit` → `/api-transit/<slug>`（排除 `models`），CardNav `https://cardnav.xyz/llm-gateway` → `/llm-gateway/<slug>`。不跟随模型、广告、商家链接。
- PriceAI token 报价须有倍率依据，不二次乘算；固定价须明示币种与单位。按模型和计费单位分别比较输入价、输出价，保留胜出分组整套四列。相同站点保留一页完整报价，不拼接不同页面。空目录或全无有效报价时来源失败；部分成功时无有效报价的详情只存 payload，不以空价格覆盖历史。
- 以域名为 `gateway_site` 稳定键，模型及报价置于 `metadata_json`。合并在原事务更新 `gateway_sites`、`gateway_model_coverage`、`gateway_model_prices` 和快照。有效胜出记录会整站刷新价格，未命中键不清空。来源评分只留 raw，`site.score` 初始为 50。
- PriceAI 卡网从 `https://priceai.cc/channels` 只进入同域 `/products/<slug>`。只剥离站点前导 `www.`，保留业务子域；清洗标题用于展示，去周期后缀的 Unicode slug 用于 SKU。每站按 SKU 与展示标题两种键全局去重取最低有效价，记录关联获选原页。**仅导入明确在售或低库存、未隐藏且有合法价格的商品**；缺货、未知、隐藏不生成记录，也不会把历史在售商品改标为缺货。全无有效商品则来源失败。
- 两个 PriceAI 详情任务均在全局去重后应用条数上限（0 不限）：中转按有效站点、卡网按有效商品。列表和已获取详情随成功来源保存 raw；403 或质询停止该来源，不绕过防护。

Hvoy AI 仅读取公开 JSON `https://raw.githubusercontent.com/hvoyai/awesome-ai-api/main/data.json`，保存原始 `rank`、站点名称、Hvoy 详情 URL、模型数/家族、可用率、延迟、用户评分/人数、支付/退款/发票等公开参考字段。其 `rank` 为来源参考位次，不是本站评分、模型能力或价格排名，不继续抓取详情。

当前 MVP 的目标是本机 MySQL `ailovemoney`。采集器不在 `ai.lovemoney.live` 生产服务器运行。MVP 验收后，才可以单独批准把同一个 merge/import 事务切换到运行时服务器 MySQL；不得为远程目标创建第二种原始数据格式。

## 项目固定原始数据格式

`collection_raw_records` 是唯一的来源无关原始记录格式，采用审计/身份 SQL 列加固定 `payload` JSON 字段；不是下表每个业务字段都独立建列。兼容中转站、卡网商品、官方计划和模型排行；缺失业务值不得伪造，按解析合同保持空值。来源原响应细节只存入 `collection_raw_payloads`，经 `raw_payload_id`、run/source 关联。

| 字段组 | 固定字段 | 用途 |
|---|---|---|
| SQL 批次和来源 | `batch_id`, `run_id`, `source_id`, `source_class`, `source_priority`, `source_url`, `captured_at`, `source_record_hash` | 审计、来源排序、变更定位；`observed_at` 在 JSON，不能代替本机 `captured_at` |
| 记录身份 | `record_kind`, `record_key`, `canonical_site`, `canonical_sku`, `plan_slug`, `country_code`, `task_slug`, `normalised_model` | 四种页面数据的稳定键 |
| JSON 展示映射 | `site_name`, `platform_family`, `product_type`, `display_name`, `model_name`, `currency`, `price_text`, `price_number`, `stock_status` | 运行时表所需的共同业务字段；以 `pipeline.RAW_FIELDS` 为准 |
| JSON 可选指标 | `channel_count`, `available_channel_count`, `out_of_stock_channel_count`, `billing_unit`, `metadata_json` | 来源有值则写入；`metadata_json` 仅容纳白名单公开字段 |
| 处理状态 | SQL `validation_state`, `validation_reason`, `merged_at`, `imported_at`；JSON `manual_state` | 实际人工闸门由 `collection_manual_overrides` 管理，不改变原始来源事实 |

`collection_staging_observations` 保留为唯一旧 staging 表，供历史兼容和查看；新采集流程不向它双写，也绝不新增 `collection_staging_records`。

表/事务实现以 `src/database.ts`、`scripts/collection/collection_lib/migrations.py`、`pipeline.py` 和 `repository.py` 为准；本机 `数据库说明.md` 当前未跟踪，不作为新检出的必备文档。当前入口与运行分界见 [数据导航与采集](data-nav-and-collection.md)。

## 合并与入库规则

合并按同一 batch 的 `record_key` 分组：卡网为规范化站点域名 + canonical SKU；中转站为规范化站点域名；官方计划为 plan slug + 国家；模型排行为 task slug + 规范模型名。

1. 来源层级：本站公开 API > 本站公开 HTML > 聚合站；聚合站内部 PriceAI > CardNav > OpenPrice。
2. 每次合并先对每个 `stable key × source` 取最新有效 raw；只有其本机 `captured_at` 未超过 `RAW_FRESHNESS_HOURS=24` 的候选可参与合并。第三方页面的 `observed_at` 只用于展示采样时间，不用于新鲜度判断。
3. 高优先级来源在 24 小时内有有效字段时，低优先级不得覆盖；低优先级只可填补高优先级的空值。只有高优先级来源对该稳定键超过 24 小时没有有效 raw 时，新鲜的低优先级候选才可接管。
4. 同优先级的有效数字价格取最低价；无法解析的价格不参与最低价排序，但 raw 仍保留。
5. 当某个受影响稳定键的所有候选都超过 24 小时时，merge/import 标记 batch 已处理，但不删除、隐藏或改写既有运行时行和公开快照；页面继续显示既有最后采样时间。
6. `site.score` 只控制前端站点展示排序，当前初始值为 50，绝不参与来源合并。
7. 手工锁定或隐藏不阻止 raw 记录保存；它阻止对应 stable key 的 merge/import。取消标志后，可以重新执行 merge/import，不必重新抓取。

正式 CLI 调度配置为 `catch.config` 的 `merge.enabled=false`，轮询参数为 `merge.poll_interval_seconds`。人工 `merge-once --batch <batch-id>` 与显式 `worker --loop` 调用同一事务链路；enabled 不作为手工 CLI 命令的拒绝开关。旧 `merge_import_enabled` 名称属于 legacy 配置，不能替代当前配置键。

## 独立 merge/import worker（已接入，默认不自动启动）

采集来源只负责把批准来源的响应和解析记录写入 raw。后续读取 raw、按稳定键合并/清洗并事务写入运行时库/快照，统一由一个本机独立 worker 负责；它不承担网页采集。

- worker 默认关闭，只有人工或明确配置后才能运行；不在生产服务器运行。
- 运行约束为同一时刻一个 worker、串行处理。CLI 从 `merge.poll_interval_seconds` 读取轮询间隔，模板为 10 秒；每轮按序处理就绪批次，前一个 `merge_import_batch(batch_id)` 返回后才处理下一个。现有类内单例是进程内保护，不能据此声称多个独立 CLI 进程之间已有全局互斥；操作时不得并行启动多个入库命令。
- worker 沿用本节全部合并规则：手工闸门、来源优先级、同级最低价和本机 `captured_at` 24 小时新鲜度。成功后的 batch 保持幂等；候选均过期仍标记已处理，但不删除或隐藏当前运行时数据。
- 该约束只定义 merge/import 的运行位置与串行度；不改变来源审批、allowlist、raw 审计格式、生产发布或远程 MySQL 的边界。

## 安全与数据边界

- 未批准或 allowlist 不明确的来源只能使用 fixture，不能发 HTTP。
- 不存 Cookie、账号、验证码、订单、交付/售后内容、密码、Token 或私钥。
- 白名单公开响应可在本机 raw payload 审计表保留 30 天；解析后的统一 raw 记录及运行审计按保留策略保存。
- GUI 的生产发布、备份、恢复保留独立确认流程；正式 CLI/脚本的操作授权与核验见 [发布指南](../howtorunvpsnew.md)。本机入库即更新本机公开读数据，不等于已经发布到 VPS。
