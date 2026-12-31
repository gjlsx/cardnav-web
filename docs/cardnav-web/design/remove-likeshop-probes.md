# 设计定稿：移除发布脚本中的已停用 LikeShop 端口探测

- 日期：2027-01-01
- 范围：`cardnav-web`（`scripts/deploy/publish_ai_lovemoney.py`、`scripts/deploy/tests/test_publish_boundaries.py`，以及同步清理 `.agent-rules.md`、`howtorunvpsnew.md`、`docs/CURRENT_STATUS.md` 中的过时约束/过渡提示）
- 状态：唯一生效定稿（已吸纳 `程序猿 · Grok` 2027-01-01 只读审稿意见）

## 1. 背景与目标

用户已确认同机原 LikeShop 站点（`dtch.yg2022.top`，端口 `8086 / 8090 / 8095`）停用且不再维护/重装，并明确要求直接去掉发布脚本中的 8086 探测。

当前 [publish_ai_lovemoney.py](../../../scripts/deploy/publish_ai_lovemoney.py) 在发布落地后的验证阶段：
1. **实际失败阻塞点**（第 207–209 行）：`for port, path in ((8086, "shop"), (8090, "mobile"), (8095, "admin")): probe_origin(...)` 强制校验 `test "$code" = 200`，因三端口已停听导致每次完整发布必然抛 `RuntimeError`，跳过 `prune_backups` 并以非 0 退出（同时连带拖死调用同一脚本的 `scripts/collection/console_lib/operations.py`）。
2. **诊断输出噪音**（第 194 行）：`ss -lntp | grep -E ':80|:443|:3101|:8086|:8090|:8095' || true`（带 `|| true` 本身不失败，但应同步收窄为 `:80|:443|:3101`，保持诊断与反向断言一致）。
3. **根规则残留**（`.agent-rules.md:11`）：仍将 LikeShop 8086/8090/8095 可达性列为部署任务验收条件，须同步更新以免后续任务写回该探测。

## 2. 唯一生效修改方案

1. **`scripts/deploy/publish_ai_lovemoney.py`**（由 `程序猿 · Grok` 实施）：
   - 更新顶部 docstring，去除 LikeShop `8086/8090/8095` 探测/触碰表述，保留「不上传 `.env`、不改同机遗留无关配置」等边界约束。
   - 第 194 行收窄为：`session.run("ss -lntp | grep -E ':80|:443|:3101' || true")`。
   - 删除第 207–209 行的 LikeShop 三端口 `probe_origin` 循环。
   - **明确保持不变**：
     - `aigate.live` 80/443（200，无 `-k`/`--insecure`）、`ai.lovemoney.live` 80/443（308）探测；
     - 第 202–206 行 `/shops`、`/llm-gateway` 等路径诊断输出（保持原样，不改 `probe_origin`）；
     - 备份、压缩、`gzip -t`、tar `--recursive-unlink`、导入、`chown`、`systemctl restart`、`prune_backups` 顺序与 `finally` 清理逻辑（本次不增回滚、不挪动 `prune_backups`）；
     - `scripts/deploy/vps_session.py`（`LIKESHOP_CONFIG` 仅用于读取本机受控的远程 MySQL 密码文件，严禁改动或删改名）；
     - `scripts/collection/console_lib/operations.py`（仅调用 `publish_ai_lovemoney.py`，自身无探测，无需改动）。
2. **`scripts/deploy/tests/test_publish_boundaries.py`**（由 `程序猿 · Grok` 实施）：
   - 将 `test_origin_probes_verify_aigate_tls_and_keep_legacy_and_shop_checks` 改名为不含 `shop_checks` 的清晰名称（如 `test_origin_probes_verify_aigate_tls_and_legacy_redirects_without_likeshop`）。
   - 保留对 `aigate.live` 80/443（200，无 `-k`/`--insecure`）、`ai.lovemoney.live` 80/443（308）和 5 条路径诊断（含 `/shops`）的正向断言。
   - 新增明确**反向断言**覆盖全部 `session.run` 命令（含 `curl` 与 `ss -lntp`）：均不得包含 `8086`、`8090`、`8095` 或 `dtch.yg2022.top`（避免使用子串 `shop` 误伤 `/shops`），并正向断言 `ss -lntp` 命令仍过滤 `:80|:443|:3101`。
3. **活文档同步更新**（由架构师同步至同一产品提交）：
   - `.agent-rules.md:11`：更新部署验收规则为仅校验 `aigate.live` 80/443 与旧域 `ai.lovemoney.live` 308，注明已停用的 LikeShop `8086/8090/8095` 不再检查、不再作为阻塞项，且不改其遗留 vhost。
   - `howtorunvpsnew.md` 与 `docs/CURRENT_STATUS.md`：移除「`publish_ai_lovemoney.py` 仍残留旧 8086/8090/8095 探测」的过渡提示。
   - 历史 QA（如 `taskexec/cardnav-web/docs/qa/data-refresh-20270101.md`）保持原样不回改。

## 3. 审稿意见采纳记录（程序猿 · Grok）

- **[P1] 采纳**：将 `.agent-rules.md:11` 纳入本次范围，消除根规则与当前运维决策的冲突。
- **[P2] 采纳**：明确区分真正失败点（`:207-209`）与 `ss` 过滤收窄（`:194`），不改路径诊断、不增加回滚/不调整 `prune_backups` 顺序。
- **[P2] 采纳**：单测重命名，反向断言精准绑定 `8086`/`8090`/`8095`/`dtch.yg2022.top` 且覆盖全命令，不用 `shop` 子串。
- **[P3] 采纳**：仅更新活文档过渡句，不回改历史 QA，不动 `vps_session.py` 与 `operations.py`。

## 4. 验收标准

- `python -B -m unittest discover -s scripts/deploy/tests -v` 与 `$env:CARDNAV_DEPLOY_MYSQL_TEST='1'; python -B -m unittest discover -s scripts/deploy/tests -v` 全部 **16/16 PASS**。
- `rg -n -i "8086|8090|8095|dtch" scripts/deploy/` 仅剩零匹配（`vps_session.py` 仅保留凭据路径 `LIKESHOP_CONFIG` 不动）。
- 不触发实际线上发布、不修改远程服务器、不 `git push`。
