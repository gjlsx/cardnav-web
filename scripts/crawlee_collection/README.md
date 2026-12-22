# 独立 Crawlee 浏览器采集器

这是新采集正式路径：仅使用 Crawlee for Python 的 PlaywrightCrawler。已登记六个来源项：PriceAI 三个原有公开入口、PriceAI 中转标准模型页、CardNav 中转站列表/同域一层详情，以及 Hvoy GitHub 公开 JSON。来源登记在 `sources.py`，页面解析在 `parser.py` / `gateway.py`，MySQL 复用门面在 `database.py`，默认不自动启动的 merge/import worker 在 `worker.py`，CLI 在 `cli.py`。[当前边界](../../docs/data-nav-and-collection.md)、[数据生命周期](../../docs/collection-data-lifecycle.md) 优先于历史引擎对照记录。

日常更新以[标准更新流程](../../howtorunvpsnew.md#9-标准更新流程)为基线，覆盖包大小预检、分来源落 raw、服务器数据同步、验收和异常恢复。本文件只维护本机采集命令；raw → merge/import 合同不变。以下先做只读检查，不要把采集/入库命令当作文档验证命令：

```powershell
python -m scripts.crawlee_collection check-config
python -m scripts.crawlee_collection list-sources
python -m scripts.crawlee_collection list-raw
```

获批后按配置逐来源单次采集。PriceAI 中转与卡网也会串行读取详情，建议分开执行。每次核对退出码、`failures`、数据库批次状态和实际字段，再使用真实 batch ID 合并：

```powershell
python -B -m scripts.crawlee_collection collect --source priceai-card-subscriptions
# 核验上一步返回的新 batch，并将下一行占位符替换为该 ID；不要原样复制占位符。
python -B -m scripts.crawlee_collection merge-once --batch <verified-new-batch-id>
```

其他来源 ID 取 `catch.config` / `list-sources`，不在参数中传任意 URL。同批采集可用已有 `collect --all`；该命令先抓完所选来源，再统一持久化，进度不代表已落 raw。分来源运行仍使用同一 CLI/配置/事务，不能并行运行采集或合并。

每日操作不要用 `merge-once --source` 或省略 `--batch`：当前实现选择最早的待合并批次，可能命中历史队列。循环选项 `collect --loop`、`worker --loop` 是另外批准的持续运行能力，不是每日一次的默认步骤。

耗时采集前检查本机 MySQL global/session 包大小。详情页可能超过默认包大小；需要时按标准流程临时提高本机 global 值，让采集使用新连接，最终恢复原值，不能直接改远程库。CardNav 价格表目前存在“模型、分组、单位、四列价格”的八列布局；`gateway.py` 已兼容七列旧表，合并前仍须抽查真实单位/价格，不能只看 raw 的 `valid` 标记。

raw 完整而解析失败时保留 payload，按标准流程修复并重建纠正批次，再经原 importer 合并。当前没有通用 `reparse-batch` 命令；历史 TEMP 脚本不是新检出的依赖。原页面缺失或超出新鲜度时才重采相应来源。[ISSUE-014 QA](../../taskexec/cardnav-web/docs/qa/issue014.md)保留实际恢复证据。

`collect` 只经 Crawlee `PlaywrightCrawler` 访问已登记的精确入口及由列表发现的白名单一层详情，浏览器并发固定为 1，结果只写 raw。`worker` 默认不自动运行；配置 enabled=false 不阻止显式 CLI `collect`、`--loop`、`merge-once` 或 `worker --loop`。不要把默认关闭误认为手工操作安全锁，也不要并行启动多个入库进程：当前 worker 类内单例不是跨进程互斥。

Hvoy 只读取 `https://raw.githubusercontent.com/hvoyai/awesome-ai-api/main/data.json`，不继续抓详情或外部商户；`rank`、在线率、延迟与用户评分为上游中转参考，不是本站综合评分或模型价格。模板 `collect.source_ids` 有五个任务项；PriceAI 中转与 CardNav 任务内部都会先抓 PriceAI 标准模型页，所以 registry 六项与任务五项不矛盾。实际任务以本机配置为准。

### 同域一层详情

- `python -B -m scripts.crawlee_collection collect --source priceai-transit-api`：先读 `https://priceai.cc/api-transit/models`，再从 `/api-transit` 列表进入同域 `/api-transit/<slug>`（排除 `models`），从详情 RSC 的同一对象读取站点和模型价格。
- `python -B -m scripts.crawlee_collection collect --source priceai-card-subscriptions`：从 `https://priceai.cc/channels` 进入同域 `/products/<slug>`，只导入详情 RSC 中明确在售或低库存、未隐藏且价格有效的报价。**不会将历史在售商品改标为缺货**。
- PriceAI 仅跟随列表中的白名单链接，不继续访问外部商家。每个详情独立请求，预算 2 分钟；403、质询或导航地址不符即停止该来源。全局去重后再应用 `collect.max_items_per_run`（0 不限）：中转按有效站点计，不截断站内报价；卡网按有效商品计。小上限不代表只请求少量详情。
- CardNav 中转也先读取 `https://priceai.cc/api-transit/models`，从 `https://cardnav.xyz/llm-gateway` 只进入同域 `/llm-gateway/<slug>`。两个中转来源只接受目录内的模型；空目录、无有效详情均报错。原页面用于 raw 审计，只有命中标准模型且有报价的站点才生成可导入记录。

### 配置与运行边界

采集/解析/merge 程序和调用顺序写死。采集几项、重采 sleep、merge 轮询等可变项只来自本目录 `catch.config`（复制 `catch.config.example`）。所有 CLI 子命令读同一份文件；GUI 或 Linux 一键也只能调这些 CLI，不得另写参数。配置只能启用 `sources.py` 已登记来源，不能增加任意 URL。不要把旧 `scripts/collection/sources.json` 导出进 `catch.config`。

配置键：`collect.source_ids`、`collect.max_items_per_run`、`collect.interval_seconds`；Hvoy 独立 `collect.source_settings.hvoyai-awesome-ai-api.interval_minutes` 模板为 480 分钟；`merge.poll_interval_seconds` 模板为 10 秒，`merge.connection_idle_ttl_s` 为连接空闲策略。`collect.enabled`、Hvoy `enabled` 和 `merge.enabled` 模板均为 false，不自动安装调度。

新版 GUI 本机文件 `gui.py` 尚未跟踪，新检出不要假定存在。已有此文件时可用 `python -m scripts.crawlee_collection.gui`：采集/入库两个模块、独立日志，经 subprocess 调用同一 CLI。旧 `python scripts/collection/gui.py` 仍是 legacy 总控台，不启动本程序。

当前人工运营节奏为每天一次：在本机 GUI 或同一 CLI 中只运行所选已批准模块，核对 raw 结果后才显式执行对应 batch 的 merge/import。它不是 `--loop`、计划任务或生产调度授权；不得并行启动 worker 或入库命令。

它不访问下游商户链接，也不处理登录、验证码、CAPTCHA、挑战页或访问控制绕过。`scripts/collection/` 的旧采集入口保留但不调用；本目录仍复用其 `collection_lib` 的合同、raw/merge 事务等基础服务，不能把整个目录删除。
