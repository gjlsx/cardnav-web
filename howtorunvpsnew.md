# AIGATE VPS 发布与验证

标准流程整理：2026-10-27。以后“更新采集数据、更新服务器数据”从[第 9 节](#9-标准更新流程)开始，先确定仅更新数据还是同时发布代码。流程依据 10 月 5 日、11 日、27 日实际验收整理；最近一次为[数据更新 QA](taskexec/cardnav-web/docs/qa/issue014.md)，生产构建仍为 10 月 11 日版本。生产 canonical/新域源站 TLS 和完整备份恢复字节差异仍为独立后续问题。

当前目标：独立站 `aigate.live`，旧 `ai.lovemoney.live` 保留兼容跳转。

> **LikeShop 停用说明（2027-01-01 用户确认）**：同机原 LikeShop 站点（`dtch.yg2022.top`，端口 `8086` / `8090` / `8095`）已停用且不再安装或维护。以后在服务器检查、数据更新、发布或巡检中看到 `8086 / 8090 / 8095` 未监听或不可访问**无需再管，也不再作为验收项或阻塞项**（仍保持不主动改动遗留无关配置即可）。注：当前仓库内 `scripts/deploy/publish_ai_lovemoney.py` 仍残留旧的 8086/8090/8095 探测逻辑，下次需要走完整代码发布脚本前须先单独更新脚本移除该探测。
本文是本项目日常发布入口，不是 LikeShop 文档副本。

## 0. 固定要求

1. 只发布 AIGATE；现有服务器目录和服务仍沿用 `ai.lovemoney.live` / `ai-lovemoney` 命名，不因品牌变更重命名。同机原 LikeShop（`8086` / `8090` / `8095`）已于 2027-01-01 停用，不再维护或检查，也无需改动其遗留配置。
2. Apache `*:80` 和 `*:443` 承接 AIGATE 与旧域兼容，不应再把“仅旧域返回 200”当验收标准。
3. 应用是 Astro standalone Node，监听 `127.0.0.1:3101`，由 Apache 反代。
4. 应用数据库只使用服务器本地 MySQL/MariaDB `ailovemoney`。远程管理只使用专用低权限账号和受限白名单；不要把本机密码、dump 或 `.env` 写入本仓库。
5. 生产站只读展示。不要在 VPS 上运行 Python 采集器，不要安装采集计划任务。
6. 源站检查新旧域各自 Host/SNI，并检查公开新域浏览器；旧域预期 308 到 `https://aigate.live`，保持路径/查询参数。新域需实际内容响应。DNS/Cloudflare 与源站结果分开记录。
7. Windows 上不要用会残留的 `Start-Process ssh.exe` 反复探测；非交互诊断优先 Paramiko，凭据只从本机受控安全文件读取。
8. SSH 人工登录后如画面无输出，先按 Enter 再操作。

本机新采集使用 [Crawlee CLI](scripts/crawlee_collection/README.md)，采集与 merge/import 独立；`python scripts/collection/gui.py` 为 legacy 总控台，其合作运维 Tab 的发布按钮有二次确认。新版采集 GUI 当前未跟踪，不是新检出前置条件。不要把采集器装到生产机；本文仅说明操作方法，不自动授权执行。

## 0.1 文档分工

```text
howtorunvpsnew.md
  本项目日常入口：连接引用、构建、发布、验证、回滚、本地调试恢复。

docs/data-nav-and-collection.md
  产品与采集边界：已实现、可手工验证、必须用户批准的事项。

docs/mysql-migration.md
  MySQL 导出/导入和服务器目录事实。

D:\phpStudy\WWW\likeshop\howtorunvpsnew.md
  历史同机 LikeShop 文档（LikeShop 已于 2027-01-01 停用，以后不再检查 8086/8090/8095，也不执行其发布脚本；仅本机凭据/远程 MySQL 密码仍沿用原受控配置文件）。
```

## 1. 连接信息

```text
站点: aigate.live（旧 ai.lovemoney.live 保留跳转）
发布目录: /www/wwwroot/ai.lovemoney.live
回滚目录: /www/wwwroot/ai.lovemoney.live-backups
systemd: ai-lovemoney.service
Node 监听: 127.0.0.1:3101
Node 二进制: /usr/bin/node
Apache 已有旧域 vhost: /etc/apache2/sites-available/ai.lovemoney.live.conf
Let’s Encrypt webroot: /var/www/letsencrypt
MySQL 库: ailovemoney（仅服务器本地）
```

连接材料从本机受控安全文件读取，与同机 LikeShop 指南使用的材料同一套；不粘贴其内容到 Git、tasklog 或聊天记录。变更前用 `apache2ctl -S` 核对实际新旧域 vhost，不根据旧文件名推定新域配置，也不批量覆盖站点配置。

首次使用私钥如遇 Windows OpenSSH 权限报错，只在本机对私钥文件收紧 ACL，不要把私钥复制进仓库。

自动诊断优先 Paramiko：`df`、`systemctl is-active apache2 ai-lovemoney`、`ss -lntp`、HTTP Host 头探测。需要 TUI 或长时间观察时再用人工 SSH。

## 1.1 远程 MySQL 管理边界

应用进程仍通过服务器本地回环 MySQL 运行；远程访问只用于受控开发和数据运维，不能把 `root` 暴露到公网。

- 白名单当前仅为 `216.144.231.55`（用户重复提供的同一 IP 按一个地址处理）。
- 使用专用账户，权限仅限 `ailovemoney.*` 的日常读写；不授予 `*.*`，不把 schema 管理权限交给远程采集器。
- 网络层用仅匹配 TCP/3306 的持久防火墙规则拒绝其它外部来源，同时必须保留服务器 `lo` 回环访问；不要为了此项启用、清空或重置整台服务器的 UFW。
- 本机忽略的 `.env` 可保存 `MYSQL_REMOTE_HOST`、`MYSQL_REMOTE_PORT`、`MYSQL_REMOTE_USER`、`MYSQL_REMOTE_PASSWORD`、`MYSQL_REMOTE_DATABASE`；这些值、导出的 SQL 和任何服务器密码都不得进 Git、任务日志或聊天。
- 变更白名单、撤销账户或排障前，先检查 `SHOW GRANTS`、`ss -lnt` 与 `systemctl status ai-lovemoney-mysql-firewall`。网页应用不可改用该远程账户。

## 2. 本地构建与样例数据

仓库：`D:\work\dock\cardnav-web`

```powershell
cd D:\work\dock\cardnav-web
pnpm install
pnpm test
pnpm run typecheck
pnpm run build
```

- `.env` 只在本机会话存在；`MYSQL_PASSWORD` 等不要提交。
- `seed:reference-samples` 会写实体和公开快照，仅可在明确批准的隔离样例数据库执行；不是日常启动、构建或发布前置步骤。已有真实数据时不要运行。
- 构建产物在 `dist/`。本地 `pnpm run dev` 仍用 `PORT=3101`，不要把生产 `dist` 当成 dev 页面来源。

日常发布仅将本机 `ailovemoney` 的公开运行表、快照及必要来源元数据导出为临时 SQL，上传后在服务器的 `ailovemoney` 库直接导入，导入后删除临时文件。`collection_*`、raw、控制台审计、未知别名及计量/搜索统计表不进入发布 SQL；raw 原响应和审计记录留在本机。不要把 SQL dump 加入 git，也不要把本机连接串写进远程脚本。手动导出（脚本已内嵌，一般不必单独跑）：

```powershell
.\scripts\export-mysql.ps1 -Scope public-runtime -OutputPath D:\temp\ailovemoney.sql
```

只读查看公开导出表范围：`.\scripts\export-mysql.ps1 -Preview`。默认 scope 为 `public-runtime`，固定 12 张表，与源码白名单一致。完整本机备份必须显式使用 `-Scope local-backup`；控制台本机备份已使用该模式，包含本机 raw，文件不得用于生产发布。公开导出采用 `--no-create-info --replace --complete-insert --skip-add-locks --skip-disable-keys`：不 DROP/CREATE/TRUNCATE 表。`gateway_sites` / `shop_sites` 按稳定键合并，保留服务器独有公开提交；其他 10 张表按本机合并后的完整公开快照在同一事务内 DELETE + REPLACE，避免自增 ID 漂移造成重复或残留。发布前核对 InnoDB、公开表列/键兼容、独有提交的键/唯一 URL 冲突，以及派生表没有需单独保留的服务器数据，发布后复核其保留与快照一致性。dump 排除会隐式提交的 ALTER/表锁，不包含 `CREATE DATABASE` / `USE`、routine/event/trigger；手工导入时必须选择目标库 `mysql ... ailovemoney < dump`。

## 3. 当前服务器布局

```text
Apache: apache2，*:80 与 *:443 承接 AIGATE 新域及旧域跳转
Node: systemd ai-lovemoney.service -> 127.0.0.1:3101
数据库: 服务器本地 MariaDB/MySQL，库名 ailovemoney
LikeShop 状态: dtch.yg2022.top（8086/8090/8095）已于 2027-01-01 停用，后续无需检查或维护
```

不要把 systemd `ExecStart` 指到 `/usr/local/bin/node` 若该路径是 `/root/.hermes` 的符号链接：`www-data` 不能遍历 `/root`。使用 `/usr/bin/node`。

Apache 反代只转到回环 3101，不要把 Node 绑到公网。

## 4. 正式发布与恢复本地调试

本节的发布脚本适用于**明确批准同时发布代码和数据**。只更新数据走 §4.0，不要为了同步数据库上传当前工作区构建。采集、精确批次合并和发布前检查先按[第 9 节](#9-标准更新流程)完成。

标准完整发布脚本（仓库内，可复用；凭据仍只从本机受控文件读取）：

```powershell
cd D:\work\dock\cardnav-web
pnpm test
pnpm run typecheck
pnpm run build
python scripts/deploy/publish_ai_lovemoney.py
```

脚本行为（日常发布 = `dist` + 本机公开运行表 SQL 导入服务器）：

| 项 | 值 |
|---|---|
| 目标 | `206.119.177.74`，用户 `root` |
| 凭据 | `D:\temp\aws\177.74 server.txt`；远程 MySQL 密码从 LikeShop 本机 deploy config 读取；本机 dump 用仓库 `.env` 的 `MYSQL_*` |
| 上传 | `dist/` tar + `public-runtime` 范围 SQL；不上传 `.env`、raw、审计或本机计量 |
| 备份 | 站点 `ai.lovemoney.live-<timestamp>.tar.gz`；导入前再 `mysqldump` 远程库并 gzip 为 `ailovemoney-<timestamp>.sql.gz`；两类备份各只保留最新一份（见 §4.1） |
| 数据库 | `scripts/export-mysql.ps1 -Scope public-runtime` 导出白名单表，服务器 `mysql ... ailovemoney < dump` 直接导入；白名单外服务器表不覆盖 |
| 重启 | 只 `systemctl restart ai-lovemoney` |
| 验证 | origin 80/443 Host 头、无采集进程/timer、`public_snapshot_entries` / `gateway_sites` 计数（注：LikeShop 8086/8090/8095 已于 2027-01-01 停用，后续不再作为验收项；现有 `publish_ai_lovemoney.py` 仍含该旧探测，走完整发布脚本前需先移除） |
| 禁止 | 改 LikeShop vhost、覆盖远程 `.env`、在生产跑采集器、把 dump 提交进 git |

控制台「发布」二次确认短语 `CONFIRM PUBLISH AI.LOVEMONEY.LIVE` 也调用同一脚本。

脚本内 HTTP 探测主要覆盖旧域且不会替代新域浏览器验收；必须追加第 5–6 节检查，不能把脚本退出成功当作完整发布通过。确认短语和旧目录名称保留现状，不在文档任务中修改运行协议。

2026-08-30 05:09 按本表发布：本机 `export-mysql.ps1 --result-file` 导出后服务器直接导入。导入后 `gateway_sites=422`、`gateway_model_prices=2283`、`public_snapshot_entries=9`。远程库备份 `ailovemoney-20260830-050931.sql`。origin 80/443 与 LikeShop 三端口均为 200。此前 PowerShell `Out-File` 会把 dump 转坏，导出已改为 mysqldump `--result-file`。

上述为历史记录。较新的 2026-09-03 记录为 426 个 gateway_sites、2344 条 gateway_model_prices、11 个 snapshots；旧域 308，新域浏览器可用，LikeShop 三端口 200。详见 [发布 QA](taskexec/cardnav-web/docs/qa/p0_codex_t09030447.p003.md)。这些数值不是下一次发布的固定目标；每次记录实际结果，不足时查原因而不是灌样例补数。

推荐手工顺序与脚本一致：本机验证通过后再覆盖远程 `dist` 并导入本机 SQL，然后重启 `ai-lovemoney`，最后恢复本机 `pnpm run dev`。

1. 本机完成第 2 节命令，浏览器检查 `http://127.0.0.1:3101` 的 `/`、`/shops`、`/llm-gateway`、`/official-price`、`/model-leaderboard`、`/guide`。
2. 运行 `python scripts/deploy/publish_ai_lovemoney.py`（备份站点与远程库、同步 `dist`、导入本机 SQL、重启与端口验证）。不要上传本机 `.env`。
3. 不要重载或改写 LikeShop vhost。
4. 发布结束后回到本机：

```powershell
cd D:\work\dock\cardnav-web
$env:PORT='3101'
pnpm run dev
```

本地浏览器入口仍是 `http://127.0.0.1:3101/`。不要把 `ai.lovemoney.live` 指到本机。

远程 `.env` 保留服务器自己的配置，禁止用本机文件整份覆盖。源码 canonical 默认是 `https://aigate.live`；若服务器设置 `PUBLIC_SITE_URL`，应在获批发布时核对其是否与新主域一致，而不是照抄旧域示例。本轮未读取或修改远程环境变量。

### 4.0 仅更新服务器公开数据

这是 10 月 27 日已经验证的数据同步方式，仍使用相同的公开导出和服务器 MySQL 导入，保留现有 `dist`、`.env` 和服务。**当前仓库没有独立的数据同步 CLI，也没有 `publish_ai_lovemoney.py --data-only` 参数**；下面是已有函数与命令组成的人工运维步骤，不能省略预检或把旧 TEMP 脚本当作固定入口。

1. 完成第 9 节采集、合并、本地验证及最终服务器冲突检查。保存服务器构建树哈希、公开表计数、服务器独有实体指纹、非发布表计数/内容指纹与本机快照哈希。
2. 从仓库根目录调用标准导出函数，自动从本机 `.env` 读取 `MYSQL_*`，生成唯一临时 SQL。直接运行 PowerShell 导出脚本**不会自行加载 `.env`**，不要误用当前 shell 的默认数据库设置。

   ```powershell
   $refreshSql = Join-Path $env:TEMP ('aigate-public-' + [guid]::NewGuid().ToString('N') + '.sql')
   python -B -c "import sys; from pathlib import Path; from scripts.deploy.publish_ai_lovemoney import export_sql; export_sql(Path(sys.argv[1]))" $refreshSql
   if ($LASTEXITCODE -ne 0) { throw 'Public export failed; stop publication' }
   ```

3. 在已经认证的服务器会话中，备份**服务器当前库**并验证 gzip；使用唯一时间戳。路径取 §1 的 `BACKUP_DIR`，密码通过现有 `vps_session.Session.run(..., env={"MYSQL_PWD": mysql_password}, hide=mysql_password)` 传给每次需要认证的命令，不写入命令正文或日志。

   ```bash
   # 在已安全配置数据库认证的远程会话中；替换 <stamp>，不要原样执行占位符。
   bash -o pipefail -c 'mysqldump --host=127.0.0.1 --port=3306 --user=root --single-transaction --routines --events --default-character-set=utf8mb4 --databases ailovemoney | gzip -9 > /www/wwwroot/ai.lovemoney.live-backups/ailovemoney-<stamp>.sql.gz'
   gzip -t /www/wwwroot/ai.lovemoney.live-backups/ailovemoney-<stamp>.sql.gz
   ```

4. 用现有 `vps_session.connect()` 的认证连接和 SFTP 将 `$refreshSql` 上传到本次唯一 `/tmp/ailovemoney-data-refresh-<run-id>/public.sql`。确认 SQL 仅包含公开白名单、事务包裹且无 schema DDL，然后在服务器选定目标库导入：

   ```bash
   # <run-id> 必须解析为本次已创建、已核对的暂存目录。
   mysql --host=127.0.0.1 --port=3306 --user=root --default-character-set=utf8mb4 ailovemoney < /tmp/ailovemoney-data-refresh-<run-id>/public.sql
   ```

5. 按 §9 验收数据、原有提交、非发布表、默认网址与本站服务（LikeShop 已于 2027-01-01 停用，无需再检查 8086/8090/8095）；生产构建树哈希必须未变。公开动态读数从数据库读取，无需例行重启 Node；不要把重启当成清除 CDN 缓存的方法。
6. 成功后使用现有 `prune_backups(client)` 保留各类最新备份；数据更新不另造站点 archive，保留现有最近的站点备份。失败时先保留回滚材料，不能先清理备份。无论成功或失败，都在 `finally` 中删除**本次**上传 SQL、空暂存目录及本机 `$refreshSql`，关闭连接。不要按通配符删除其他任务文件。

上述步骤不保证导入失败后的自动回滚；SQL 事务回滚、导入是否已经提交、是否需要恢复备份都要实际检查。完整备份恢复字节一致性仍见 ISSUE-010。只有整个验收链通过才记“服务器更新完成”。

### 4.1 备份与暂存保留策略（发布脚本必须满足）

服务器磁盘有限，发布脚本必须自带保留策略，不能靠人工清理：

- **数据库备份要压缩**：远程库备份写成 `ailovemoney-<timestamp>.sql.gz`（`mysqldump ... | gzip -9`），不再保留未压缩 `.sql`。
- **只保留最新一份**：`/www/wwwroot/ai.lovemoney.live-backups/` 下站点 `*.tar.gz` 与数据库 `*.sql.gz` **各保留最新 1 份**，其余按修改时间删除。
- **临时压缩包必删**：上传到服务器临时目录的 `dist` tar 包与 SQL 在发布结束后必须删除，**成功或失败都要删**（例如 shell `trap ... EXIT`）；失败路径同样不能留下 100MB+ 的 tar.gz。
- **站点 tar 包不额外留存**：备份只用于回滚；除最新一份外不留任何部署压缩包。
- **本机不堆积**：`scripts/export-mysql.ps1` 产生的临时 SQL 用完即删，不放进 Git、不长期保留。

历史状态（2026-09-15）：已人工把 `ai.lovemoney.live-backups/` 从 891M 清到 74M（只留最新 `*.tar.gz` 与最新 `*.sql.gz`），`/tmp` 从 95M 清到 12M。当时 `scripts/deploy/publish_ai_lovemoney.py` 的自动保留逻辑尚未实现。

2026-10-05 本机脚本修正：远程库备份使用启用 `pipefail` 的压缩管道并执行 `gzip -t`；脚本正常完成验证后，仅清理固定目录内符合本站备份命名的普通文件，站点和压缩 SQL 各保留最新一份，并移除已被压缩备份替代的旧 `.sql`。失败时保留备份供恢复；每次使用独立远程暂存目录，在 `finally` 中清理，清理失败会报告错误。恢复脚本读取 `.sql.gz`，要求显式时间戳并检查 gzip 完整性。本次验证不代表已执行服务器发布；证据见 [ISSUE-008](taskexec/cardnav-web/docs/issues/ISSUE-008.md)。

## 5. 验证命令

在已认证会话中执行，输出里的秘密自行忽略，不要回写本文。

```bash
systemctl is-active apache2 ai-lovemoney
apache2ctl -S
ss -lntp | grep -E ':80|:443|:3101'
curl -sI -H 'Host: ai.lovemoney.live' http://127.0.0.1/
curl -skI -H 'Host: ai.lovemoney.live' https://127.0.0.1/
curl -sI -H 'Host: aigate.live' http://127.0.0.1/
curl -sI --resolve aigate.live:443:127.0.0.1 https://aigate.live/
```

本机额外检查：

```powershell
curl.exe -sI https://ai.lovemoney.live/
curl.exe -sI https://aigate.live/
```

旧域 80/443 应返回到新域的 308；新域 HTTPS 应返回本站内容。LikeShop（`dtch.yg2022.top` 的 `8086/8090/8095`）已于 2027-01-01 停用，不再作为验证项，未监听属于正常现状，无需再管。使用 `-k` 的旧域探测只证明路由，不能证明证书有效；公开 HTTPS 仍需无忽略证书的检查和浏览器结果。

确认服务器没有采集进程或采集 schedule：

```bash
systemctl list-timers --all
ps aux | grep -E 'collection|collect.py' | grep -v grep
```

发现采集器或计划任务则本次验收不通过：先确认是否属于本项目，按获批范围处理；不得误停同机其他服务。

## 6. 浏览器入口

发布后至少打开：

```text
https://aigate.live/
https://aigate.live/shops
https://aigate.live/llm-gateway
https://aigate.live/official-price
https://aigate.live/model-leaderboard
https://aigate.live/guide
```

从首页进入模型排行或官方网站，再点一条内部关联到卡网/中转网站。desktop 与 390px、zh/en 至少各看一次主导航；俄语已按用户要求移除，发布后旧 `/ru` 路径应为 404。

另从 `https://ai.lovemoney.live/llm-gateway?model=gpt` 进入，核对最终新域、路径和查询参数；直接打开新域不能替代兼容跳转验收。

原 LikeShop 隔离检查（`dtch.yg2022.top:8086/8090/8095`）已因 LikeShop 于 2027-01-01 停用而取消，后续无需访问或检查。

## 7. 端口

| 端口 | 用途 | 发布时 |
|---|---|---|
| 80 / 443 | AIGATE 新域及旧域兼容 Apache | 新域本站、旧域 308 |
| 3101 | Node 回环 | 只绑 127.0.0.1 |
| 8086 / 8090 / 8095 | 原 LikeShop（2027-01-01 已停用） | 无需检查、无需再管 |

## 8. 回滚与注意事项

- 回滚站点：把 `/www/wwwroot/ai.lovemoney.live-backups/ai.lovemoney.live-<timestamp>.tar.gz` 解回发布目录，重启 `ai-lovemoney`。
- 回滚数据库：`python scripts/deploy/restore_remote_mysql.py <YYYYMMDD-HHMMSS>`，对应文件 `ailovemoney-<timestamp>.sql.gz`；脚本先校验压缩文件，再通过启用 `pipefail` 的解压管道导入。回滚会替换数据，须确认目标与授权；不要 `a2dissite` LikeShop 配置。停本站前以 `apache2ctl -S` 确认实际承接新旧域的配置，不盲目只禁用一个旧名文件。
- 不要 `pkill node` 或无筛选 `pkill ssh`；只操作 `ai-lovemoney.service`。
- 不要在生产安装 Windows 计划任务、cron collector 或 Python GUI。
- 记录实际发布命令时脱敏：去掉密码、密钥路径中的秘密、dump 全文、cookie。
- 数据流细节见 `docs/mysql-migration.md`。产品边界见 `docs/data-nav-and-collection.md`。

## 9. 标准更新流程

以后以本节作为日常更新基线。它规定操作顺序与验收，不自动触发采集、同步、改配置或开启循环；具体来源仍以本次授权和 `catch.config` 为准。先处理上一次未完成的同范围操作，不重置历史任务，也不接管其他角色的任务。

### 9.1 确认范围并提前预检

| 本次请求 | 执行方式 | 构建与重启 |
|---|---|---|
| 更新采集数据、同步服务器数据 | 本机 raw → 明确批次合并 → §4.0 的公开数据导出/备份/导入 | 保留现有构建；通常无需重启 |
| 同时更新网页、功能或发布代码 | 相同数据链路，再执行 §4 的完整发布 | 验证批准的代码、构建 dist、备份并重启本站 |
| 只整理/检查文档 | 核对源码和记录 | 不采集、不改库、不部署 |

- 查看 `git status --short`，记录已有未提交改动、当前任务/锁及本地数据库目标。无关网页改动不随数据更新发布；不要为了得到干净工作区丢弃它们。
- 读取 `docs/CURRENT_STATUS.md`、采集 README、`catch.config` 和既有 QA。只运行 `check-config`、`list-sources`、`list-raw` 等只读检查；`enabled=false` 并不阻止显式手工采集/合并。
- 通过本机 `.env` 对应连接记录 `@@global.max_allowed_packet`、`@@session.max_allowed_packet`。10 月 27 日页面 4,194,727 字节已超过 4 MiB 上限；**在耗时采集开始前**处理包大小，而不是全站抓完才发现无法写 raw。
- 当前可采用本机临时运行值 64 MiB：仅在目标确认为本机且原值不足时，在该认证连接执行 `SET GLOBAL max_allowed_packet = 67108864`。记录原值；让后续采集使用新连接，并验证其 session 值。不要降低已有更高值，不改服务器或永久配置。操作成功或失败后恢复原 global 值并由新连接复核；恢复动作写在运维 `finally` 收尾中。
- 提前检查 SSH、磁盘、本站健康状态（LikeShop 8086/8090/8095 已停用不再检查）、公开表结构/InnoDB/主键/唯一键。记录服务器独有提交、相关子记录、非发布表和构建哈希，发现已有冲突尽早处理。**采集后仍要再检查新出现的 URL/slug 冲突**，早期基线不能代替最终预检。
- 改了采集器时先运行采集测试；改了共享库再运行相应共享测试。正式数据导出前，针对最终数据执行有真实 TEMPORARY-table 回归的发布测试：`CARDNAV_DEPLOY_MYSQL_TEST=1` 加 `python -B -m unittest discover -s scripts/deploy/tests`。`scripts/collection/tests` 包含会连接本机真实库的 HTTP fixture、清理和快照重建，不能当作只读检查；如需运行，放在最终快照冻结前，并核对/清理本次测试残留。

### 9.2 单次分来源采集，逐批记录

默认按来源分批、串行执行同一个 CLI，让短任务先落 raw，CardNav 长任务独立运行；不改变来源白名单、配置、采集器或单并发约束。在本次批准且 `catch.config` 包含这些来源时，通常先做三个 PriceAI 来源和 Hvoy，再做 CardNav。每个命令执行完先检查退出码和最后的 JSON 结果，再决定下一步，不把下面的命令当作无条件连续执行脚本：

```powershell
python -B -m scripts.crawlee_collection collect --source priceai-card-subscriptions
python -B -m scripts.crawlee_collection collect --source priceai-official-api
python -B -m scripts.crawlee_collection collect --source priceai-transit-api
python -B -m scripts.crawlee_collection collect --source hvoyai-awesome-ai-api
python -B -m scripts.crawlee_collection collect --source cardnav-gateway-details
```

需要同一批次采集多个来源时，现有 `collect --all` 仍可使用；它会先完成整个所选集合的抓取再保存 captures，不能据进度日志推定 raw 已落库。分来源批次可以缩小进程异常或整批 raw 写库失败后需要重抓的范围，不等于断点续爬。CLI 会汇总单个来源的抓取异常，并可保存其他成功的 captures；仍要检查 `failures` 和每个来源结果，不能因存在 batch ID 就认定全部来源成功。

每批记录 source、真实 batch ID、raw/payload 数、validation、失败列表及采样时间；核实数据库中是 `raw_completed`，采集阶段 `runtime_writes=0`。JSON 显示 0 条、HTTP 200、没有最终 source failure 都不能替代字段检查。CardNav 要抽查实际单位和四列价格，兼容七列旧表及八列分组表；模型仍只能取本批 PriceAI 标准集合。来源为空或失败时保留旧运行数据，明确本轮没有刷新的部分。

### 9.3 验证 raw 后，只合并本次明确批次

每个已核验的新 batch 独立执行一次：

```powershell
python -B -m scripts.crawlee_collection merge-once --batch <verified-new-batch-id>
```

`<verified-new-batch-id>` 是本次实际返回值，执行时必须替换；不要沿用历史 QA 的 ID。一个进程完成后再执行下一个。**日常更新不要省略 `--batch`，也不要用 `merge-once --source` 替代**：当前实现会选最早的待合并批次，可能误处理历史数据。不要运行 worker/loop 清空队列。

检查每批状态最终为 `imported`、事务成功、人工闸门跳过数和异常原因；`runtime_writes` 是处理记录数，不是新建实体数。核对历史待合并批次 ID/状态未改变，不能只比较总数。不同来源的新批次可依次合并；现有 importer 会对受影响 stable key 取各来源最新有效 raw，不需要为分批采集另造合并流程。

本地最终核对：公开表实际计数、快照 key/哈希、数据时间和字段含义；测试/fixture 没有混入。浏览器先查 `pnpm exec astro dev status`，从真实入口验证列表、详情、分页、相关参考页及中英/手机布局。冻结这份验证过的公开结果后再导出；不要在导出和验收中间启动其他采集/入库。

### 9.4 最终服务器检查与备份导入

- 最后一次读取服务器状态，检查本机公开实体与服务器独有提交的 ID、规范 URL、URL 唯一索引前缀和 slug。还要确认将被全量替换的价格、商品、覆盖等子表没有需要独立保留的服务器数据。
- `REPLACE` 会按任何唯一键删除冲突旧行再插入；“实体表不做 DELETE”不代表人工提交总能保留。同 URL 不同 ID、不同 slug 或独有子记录冲突时，先停在写服务器之前，展示受影响实体、路径及具体合并方案；只有新的覆盖/路径变更需要决定时才询问，不重复确认本次已获授权范围。
- 10 月 27 日 Sidrune 合并是该次明确授权，不能扩展为以后任意人工提交都可覆盖。后续若新冲突需要合并，应记录新的授权和预期保留/替换集合。
- 仅更新数据走 §4.0；代码和数据都获批才走 §4。完整发布前运行适用的 `pnpm test`、`pnpm run typecheck`、`pnpm run build` 并验证实际页面，核对本次 dist 与批准代码一致；不复用来源不明的旧构建。
- 所有覆盖/导入前，远程当前库备份必须通过 `gzip -t`；代码更新还要备份站点。构建更新使用现有脚本的 `tar --recursive-unlink` 清掉已删除的旧构建路径，不替换远程 `.env`，不部署采集器。

### 9.5 验收、清理和交接

| 核对项 | 通过标准 |
|---|---|
| 公开表 | 按本次本机快照、保留提交及明确授权的合并计算预期计数，不固定套用历史数字 |
| 全部快照 | 按实际 key 集合逐个比较 `SHA2(payload,256)`，不只比较数量或解析后的 JSON；10 月 27 日为 11 个，不写死未来数量 |
| 服务器独有数据 | 除明确授权替换项外，实体完整内容指纹及应保留子记录一致 |
| 非发布表/raw | 列出全部非白名单表，比较计数及内容指纹；新 batch 的远程 raw 为 0，历史远程 raw 不删；同期正常业务写入须单独解释，不用恢复旧值掩盖差异 |
| 构建与环境 | 数据更新的 dist 哈希不变；远程 `.env` 保留；本机密码、raw、计量/审计不进入发布 SQL |
| 浏览器 | 公开新域使用正常证书校验，列表数/刷新时间、详情、分页和实际入口结果正确；旧域路径/查询跳转及中英/390px 可用 |
| 缓存 | 检查默认 URL；带新查询参数看到新数据仅证明该请求链路，不能据此称所有缓存已刷新。若仍旧，记录缓存头/时间并使用已批准的缓存管理能力处理，不改防护或编造已 purge |
| 运行隔离 | 本站服务 active、正确 Host 的 HTTP 80/443 响应；无本站采集进程或 timer（原 LikeShop 8086/8090/8095 已于 2027-01-01 停用，不再作为验收项）；`-k` 只作源站路由证据 |
| 收尾 | 最新数据库 gzip/站点 archive 各一份；只删本次暂存和本机 dump；临时包大小已恢复；连接关闭；无关改动和其他锁保留 |

数据更新无需例行重跑全部前端构建。只对相关变更做必要测试；失败、修改或新风险出现才扩大/重跑。已有源站证书、canonical、完整备份恢复问题单列，不把数据同步称为这些问题已修复。完整发布脚本的退出 0 和自身探测也不能代替本节数据指纹及浏览器验收。

记录精确批次、来源数、计数/哈希、备份标识、冲突决定、测试和浏览器结果到 `taskexec/cardnav-web/docs/qa/`；敏感正文留本机。重要状态只摘要更新 `docs/CURRENT_STATUS.md`，跨日期先按既有规则备份。提交本次范围的文档/必要修复，保留无关工作区内容；现有任务清单按 taskexec 合同维护，没有要求建任务时不新造任务。只有采集、明确合并、服务器导入、验证及清理都完成，才报告“更新完成”。

### 9.6 异常时从最近已验证阶段继续

| 情况 | 处理 |
|---|---|
| MySQL 1153/断连 | 先检查包大小与批次/事务实际状态；未入 raw 的网页结果不能当作已保存。修正本机运行参数后只重做未保存来源，不把 SQL 验证错误当瞬态无限重试 |
| raw 已完整，解析或合并失败 | 保留原 payload，先补失败回归并修复解析；原始抓取仍在 24 小时新鲜度内时，可用既有 `build_cardnav_captures` / `persist_captures` 重建纠正批次，再走同一明确 merge。保留原观察时间，关联原/替代批次，隔离旧错误批次，不能直接改运行表绕过流程 |
| 需要重解析 | 当前没有通用 `reparse-batch` CLI。按已保存来源结构做受控恢复并记录所用 API/脚本和实际验证；旧 TEMP 路径不保证存在，也不是正式依赖。原 payload 不完整或已过期才重新采集相应来源 |
| SSH 读取中断 | 关闭坏会话并做有上限的重新连接；无副作用读取可重做。若发生在导入/COMMIT 期间，先比较远程最终状态，不能盲目重跑整个发布或宣称已回滚 |
| 导入失败或结果不符 | 停止后续步骤，保留备份，辨别未提交事务与已经提交的数据；需要恢复时使用 §8 的明确备份标识。恢复后重新核对计数/内容/快照字节，不能仅凭有效 JSON 宣称完整还原 |

### 9.7 这几次更新形成的依据

- [10 月 5 日最终验收](taskexec/cardnav-web/docs/qa/p0_codex_t10050042.p009.md)：首发失败后回滚、生成 ID/全量快照导入、服务器独有提交保护和恢复字节差异。
- [10 月 11 日发布验收](taskexec/cardnav-web/docs/qa/issue013.md)：构建覆盖残留旧页面，改为替换旧 dist；真实导入测试、备份压缩与清理。
- [10 月 27 日数据更新验收](taskexec/cardnav-web/docs/qa/issue014.md)：采集前处理 4 MiB 包限制、分来源落 raw、分组列变化后复用保存页面、人工提交 URL 冲突确认、只更新数据并验证 dist 不变。

这些是带日期的证据，不是未来批次 ID、来源行数或当前服务状态的固定值。本次流程整理只修改文档，没有重新采集、改库或发布。
