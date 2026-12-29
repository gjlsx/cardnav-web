# Release & Step 5 Live Verification QA — 2026-12-30 (`tasklist12300430`: ISSUE-017 + Gateway Beijing TZ)

- **Deployed SHA**: `04b673f7a58781b6ddc6c4dc2c77a65ed438d3ae`（祖先链：`d35425dae18197f4e52fbf03a346e6d38f00818b` C1 → `aab8120b49f12abe7d12d43cf1c0db4ecde572bb` `--no-ff` merge → `04b673f7a58781b6ddc6c4dc2c77a65ed438d3ae` delivery）
- **Target**: `https://aigate.live`（VPS `206.119.177.74`；旧域 `https://ai.lovemoney.live`；同机 LikeShop `8086/8090/8095`）
- **Backups**: `/www/wwwroot/ai.lovemoney.live-backups/ai.lovemoney.live-20261230-045152.tar.gz` & `ailovemoney-20261230-045152.sql.gz`（gzip 校验通过）
- **Step 5 Verifier**: 程序猿 · Astra（Codex Astra 账号 1 / lovemoney，独立只读 `ego-browser` 核验，会话 `01a2c394-3ab5-70d4-a321-d681f87ae1db` / Paseo `2fb525e0-64f0-483d-be62-e06a766768f7`）

## 一、VPS 源站直测（`--resolve aigate.live:443:127.0.0.1`，严格 TLS 无 `-k`）

- 服务状态：`apache2` `active`、`ai-lovemoney` `active`（`127.0.0.1:3101`）；无生产采集器/定时器；LikeShop `8086/8090/8095` 均 `200`。
- 数据库计数：`public_snapshot_entries = 11`、`gateway_sites = 705`、`gateway_model_prices = 13,349`。
- 源站直测 JSON：
  - `https://aigate.live/api/shop-products.json`：`pc=1501`、`ipc=1501`、`p_len=1501`、`s_len=1529`、`x=0`、`l=1798556634000`（北京时间 `2026-12-29 23:03:54`）。
  - `https://aigate.live/api/llm-gateway/sites.json`：`totalCount=668`；`menghuan-si` 与 `wokey-ai` 均为 `2026-12-29 19:19:51 -> 2026-12-30 03:19:51`。

## 二、Step 5 公网 `ego-browser` 真浏览器与独立无凭据核验（9 项）

| # | 目标路径 | 预期 | 公网实测（默认 URL，无清缓存参数） | 结论 |
|---|---|---|---|---|
| 1 | `/shops` | 100/1501、升降排序不退化、降序首条 `2026-12-29 23:03:54` | 200，canonical 正确；首屏 `100/1501`；边缘刷新并取得新 API 后，点击「最近刷新」升序/降序均保持 `100/1501`（升序首条 `2026-08-28 06:55:00` 全量最早样例，降序首条 `2026-12-29 23:03:54`） | PASS（见缓存说明） |
| 2 | `/api/shop-products.json` | `p.length/pc/ipc/x/l = 1501/1501/1501/0/1798556634000` | 独立无凭据 GET 由 `UPDATING/2439` 更新为 **`HIT/16` / `HIT/121`**，五项数值完全符合；浏览器普通重载 API 后 `HIT/185` 五值全符 | PASS（见缓存说明） |
| 3 | `/`（首页） | 汇总展示「最近刷新: 2026-12-29 23:03:54」 | 独立 GET `UPDATING/1888 -> HIT/21`，浏览器重载 `HIT/25` 后准确显示「最近刷新: 2026-12-29 23:03:54」，JS 异常 0 | PASS |
| 4 | `/llm-gateway` + `/api/llm-gateway/sites.json` + `menghuan-si` / `wokey-ai` 详情 | 668 站，列表、分页 API、无参 API 与双详情同为北京时间 `2026-12-30 03:19:51` | 翻页 20→120/668 正常；边缘更新后列表 HTML (`HIT/6`)、分页 API (`HIT/18`)、无参 API (`HIT/1`/`HIT/44`/`HIT/129`) 与两详情 (`HIT/26`/`HIT/24`/`HIT/134`) 六处全部一致为 `2026-12-30 03:19:51` | PASS（见缓存说明） |
| 5 | `/sponsor`、`/en/sponsor` | 200、单品牌标题、自指 canonical、月/年切换 | 200，标题各 1 次 AIGATE，canonical 正确，月→年→月 `¥299→¥2999→¥299` 正常 | PASS |
| 6 | `/robots.txt`、`/sitemap.xml`、`/sitemap-shops.xml` | 200、0 回环地址、`/sitemap-shops.xml` 含有效 `<lastmod>` | 均 200、0 本机地址；`/sitemap-shops.xml` 44 个 `<url>` 含 2 个有效 `<lastmod>2026-12-29</lastmod>`（由派生 `latestRefreshedAt` 生效） | PASS |
| 7 | `https://ai.lovemoney.live/llm-gateway?model=gpt` | 308 保留参数跳转新域 | 308 `DYNAMIC`，`Location: https://aigate.live/llm-gateway?model=gpt` → 200；`model=gpt` 分页 API 由 `UPDATING/2688` 更新至 `HIT/13` 北京时间 | PASS |
| 8 | LikeShop `8086/8090/8095` | 三端口 200 | 独立 GET 与浏览器主文档均 200，未登录未提交 | PASS |
| 9 | 全页前端异常与清理 | `window error` / `unhandledrejection` = 0 | 全受测页 `0/0`；临时脚本与 `ego-browser` 标签已关闭，仓库零修改 | PASS |

## 三、缓存透明说明（无 P0，源站与 Cloudflare 边缘已全部生效）

- 部署前 4 小时内曾访问过 `/api/shop-products.json` 或分页 `/api/llm-gateway/sites.json?offset=20&locale=zh` 的**存量浏览器本地磁盘缓存**，因 Cloudflare 边缘响应头下发 `cache-control: public, max-age=14400`（4 小时），在本地浏览器 TTL 未到期前若仅刷新 HTML 页面而不刷新 API 资源，短时间内仍可能命中本地磁盘旧响应。
- **VPS 源站与 Cloudflare 边缘节点均已确认更新为最新 `HIT` 响应**（新访客与无旧磁盘缓存客户端立即可获 1,501 商品与 `2026-12-30 03:19:51` 北京时间；存量客户端最迟 4 小时自然过期恢复）。因此正式关闭 `ISSUE-017` 与本轮修复任务。
