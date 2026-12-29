# ISSUE-009 — 生产公开 URL（canonical/SEO）与源站 TLS 证书配置修复说明

- **Priority**: P1
- **Status**: done（2026-12-30 已获批完成 VPS 证书/vhost/`.env` 修复、`PUBLIC_SITE_URL=https://aigate.live` 生产重建发布及源站+公网 Step 5 验收，详见 [release-20261230-issue009-016-sponsor.md](../qa/release-20261230-issue009-016-sponsor.md)）
- **Scope**: 生产 `.env`、构建期 `PUBLIC_SITE_URL`、`aigate.live` 源站 Apache vhost 与 TLS 证书；严禁改动 LikeShop（`dtch.yg2022.top` 8086/8090/8095）、同机其它站点（`ai.yg2022.top`、`tuoke.lovemoney.ink`）、数据库内容、采集器或统计开关。

---

## 1. 根因定位（2026-12-30 实测核验）

公开站经 Cloudflare 访问 HTTPS 为 200，但以下 **4 个配置与发布环节** 共同造成生产 SEO URL 与源站证书均偏离 `https://aigate.live`：

| # | 位置 | 实测现状 | 直接后果 |
|---|---|---|---|
| 1 | 生产运行时环境变量 `/www/wwwroot/ai.lovemoney.live/.env`（由 `/etc/systemd/system/ai-lovemoney.service` 的 `EnvironmentFile` 加载） | `PUBLIC_SITE_URL=http://127.0.0.1:3101` | `src/site.ts:6` 读取该值，导致全部 **SSR 动态页**（`/`、`/llm-gateway`、`/shops`、`/official-price`、动态 sitemap 等）输出 `<link rel="canonical" href="http://127.0.0.1:3101/...">` 与 `og:url` / JSON-LD 指向 `127.0.0.1:3101`。 |
| 2 | 本机构建环境变量 `D:\work\dock\cardnav-web\.env` + `pnpm run build` 发布步骤 | 本机 `.env` 同样为 `PUBLIC_SITE_URL=http://127.0.0.1:3101`，且 `src/site.ts:4` 执行 `import 'dotenv/config'` | 构建期将 `http://127.0.0.1:3101` 烘焙进所有 `export const prerender = true` 静态文件：实测生产 `/robots.txt`、`Sitemap`、`/sitemap.xml`（7 个子 sitemap `<loc>`）、`/llms.txt`、`/guide` 等均硬编码为 `http://127.0.0.1:3101`。**只改服务器 `.env` 无法修复这些预渲染文件。** |
| 3 | VPS Apache 站点配置 `/etc/apache2/sites-enabled/ai.lovemoney.live.conf` | `:80` 与 `:443` 仅声明 `ServerName ai.lovemoney.live`、`ServerAlias www.ai.lovemoney.live`，无 `aigate.live` / `www.aigate.live` vhost（仅靠成为 `*:80`/`:443` 的 `default server` 兜底接管 `aigate.live`） | `:443` 只能复用 `ai.lovemoney.live` 证书；且后续如有人新增按字母序靠前的 vhost，可能导致 `aigate.live` 路由漂移。 |
| 4 | 源站 TLS 证书 `/etc/letsencrypt/live/ai.lovemoney.live/fullchain.pem` 与续期配置 `/etc/letsencrypt/renewal/ai.lovemoney.live.conf` | Let's Encrypt ECDSA 证书（有效期至 `2027-03-26`，authenticator=`webroot` `/var/www/letsencrypt`），SAN 仅含 `DNS:ai.lovemoney.live` | 源站直连 `curl --resolve aigate.live:443:127.0.0.1 https://aigate.live/` 报 `subjectAltName does not match aigate.live`（curl 60），无法在源站侧通过严格证书校验，也限制 Cloudflare 启用严格回源校验。 |

补充观察：
- `aigate.live`、`www.aigate.live`、`ai.lovemoney.live` 当前 DNS 均指向 Cloudflare 代理（`104.21.x.x` / `172.67.x.x`）。
- 源站 HTTP 80 已为 `/.well-known/acme-challenge/` 配置 `Alias` 到 `/var/www/letsencrypt/.well-known/acme-challenge/` 且排除反代（`ProxyPass /.well-known/acme-challenge/ !`），对 `Host: aigate.live` 实测返回 Apache 404（未落入 Node）。
- `scripts/deploy/publish_ai_lovemoney.py:173-179` 仅用 `-k` 探测 `ai.lovemoney.live`，未对 `aigate.live` 做无 `-k` 证书校验或 canonical/sitemap 回归检查（属发布脚本增强项，非阻断本次配置修复的必改前提）。

---

## 2. 批准前的确认前置项

在批准执行前需确认两件事：
1. **构建基线选择**：当前主仓工作树存在未提交的 sponsor/SEO 改动（`src/layouts/PublicPage.astro`、`src/seo-routes.ts`、`src/components/SponsorPage.astro`、`src/pages/sponsor.astro`、`src/pages/[locale]/sponsor.astro`）。重建生产 `dist` 时，应采用 **隔离干净 `HEAD` worktree** 构建（只修 URL，不夹带未审批网页改动），除非用户明确要求连同 sponsor/SEO 改动一并发布。
2. **证书覆盖域名与校验方式**：
   - 目标域名：`aigate.live`（是否同时覆盖 `www.aigate.live`？当前 `www.aigate.live` 有 A/AAAA 记录指向 Cloudflare，建议核对是否需一并签发或 301 到裸域）。
   - 校验方式：优先尝试现有 `certbot certonly --webroot -w /var/www/letsencrypt -d aigate.live`（需 Cloudflare 对 `/.well-known/acme-challenge/*` 允许 HTTP 回源不强跳 HTTPS，且先用 `--dry-run` 验证）；若 Cloudflare 策略阻断 HTTP-01，改用 DNS-01（Cloudflare API Token），以保证源站本机无 `-k` TLS 校验也能通过。

---

## 3. 可执行修复步骤（需用户另批后执行）

### 阶段 A：备份与记录基线（VPS，只读/备份）

1. 记录当前基线：
   - `sha256sum /www/wwwroot/ai.lovemoney.live/.env`
   - `apache2ctl -S`
   - `certbot certificates`
   - 备份现有文件到时间戳目录（不覆盖原文件，不碰其它站点）：
     ```bash
     STAMP=$(date +%Y%m%d-%H%M%S)
     mkdir -p /www/wwwroot/ai.lovemoney.live-backups/issue009-$STAMP
     cp -a /www/wwwroot/ai.lovemoney.live/.env /www/wwwroot/ai.lovemoney.live-backups/issue009-$STAMP/.env.bak
     cp -a /etc/apache2/sites-available/ai.lovemoney.live.conf /www/wwwroot/ai.lovemoney.live-backups/issue009-$STAMP/
     tar -C /www/wwwroot -czf /www/wwwroot/ai.lovemoney.live-backups/ai.lovemoney.live-$STAMP.tar.gz ai.lovemoney.live
     ```

### 阶段 B：修复源站 `aigate.live` 证书与 Apache vhost（VPS）

1. 先用 `--dry-run` 验证 `aigate.live` HTTP-01 webroot 可达性（不改动现有 `ai.lovemoney.live` 证书）：
   ```bash
   certbot certonly --dry-run --webroot -w /var/www/letsencrypt -d aigate.live
   ```
   - 若通过，正式签发独立证书 `/etc/letsencrypt/live/aigate.live/`（保留 `ai.lovemoney.live` 证书独立续期，降低联动风险）：
     ```bash
     certbot certonly --webroot -w /var/www/letsencrypt -d aigate.live --key-type ecdsa
     ```
   - 若 `--dry-run` 因 Cloudflare HTTP→HTTPS 强跳失败，停止并改用 DNS-01（经用户提供/批准范围的 Cloudflare DNS token），不关闭站点整体防护。
2. 新增独立配置文件 `/etc/apache2/sites-available/aigate.live.conf`（不改 LikeShop、`ai.yg2022.top`、`tuoke.lovemoney.ink`，也不删除 `ai.lovemoney.live.conf`）：
   - `<VirtualHost *:80>`：`ServerName aigate.live`（按需加 `ServerAlias www.aigate.live`），保留 `/.well-known/acme-challenge/` 指向 `/var/www/letsencrypt/.well-known/acme-challenge/` 且 `ProxyPass /.well-known/acme-challenge/ !`，其余 `ProxyPreserveHost On` + `RequestHeader set X-Forwarded-Proto "http"` 反代至 `http://127.0.0.1:3101/`。
   - `<VirtualHost *:443>`：`ServerName aigate.live`，绑定 `/etc/letsencrypt/live/aigate.live/fullchain.pem` 与 `privkey.pem`，`ProxyPreserveHost On` + `RequestHeader set X-Forwarded-Proto "https"` 反代至 `http://127.0.0.1:3101/`。
3. 启用并安全重载 Apache：
   ```bash
   a2ensite aigate.live.conf
   apache2ctl configtest
   systemctl reload apache2
   ```
   - 核对 `apache2ctl -S`：`*:80` 与 `*:443` 均显式列出 `aigate.live` 与 `ai.lovemoney.live`；LikeShop 8086/8090/8095 与其它 vhost 保持原状。

### 阶段 C：修复生产 `.env` 并用正确 `PUBLIC_SITE_URL` 重建发布 `dist`

1. **只修改服务器 `.env` 中的 `PUBLIC_SITE_URL` 一行**（保留 `MYSQL_*`、`PORT`、`HOST`、`HEADER_AD_TAG_ENABLED` 等其余全部键值不变）：
   - `PUBLIC_SITE_URL=http://127.0.0.1:3101` → `PUBLIC_SITE_URL=https://aigate.live`
2. **本机干净基线构建 `dist`**（不覆盖本机开发 `.env` 文件，通过构建命令进程环境变量显式覆盖，并在隔离干净 worktree 执行以避免夹带未提交的 sponsor/SEO 改动）：
   ```powershell
   $env:PUBLIC_SITE_URL = 'https://aigate.live'
   pnpm test
   pnpm run typecheck
   pnpm run build
   ```
3. **发布前静态产物自检（硬门禁）**：确认新构建的 `dist/` 内不存在 `http://127.0.0.1:3101` 或 `localhost:3101` 残留：
   ```powershell
   rg -n "127\.0\.0\.1:3101|localhost:3101" dist/
   # 预期：无匹配（退出码 1）；并抽检 dist/client/robots.txt、dist/client/sitemap.xml、dist/client/llms.txt、dist/client/guide/index.html 均为 https://aigate.live
   ```
4. **仅同步新 `dist` 并重启 `ai-lovemoney`**（若本次不顺带更新数据，不导出/导入 SQL；使用 `tar --recursive-unlink` 替换 `dist` 避免残留旧文件，保持 `.env` 不被覆盖）：
   ```bash
   tar --recursive-unlink -xzf /tmp/<run-id>/dist.tar.gz -C /www/wwwroot/ai.lovemoney.live
   chown -R www-data:www-data /www/wwwroot/ai.lovemoney.live/dist
   systemctl restart ai-lovemoney
   systemctl is-active apache2 ai-lovemoney
   ```
   清理临时 tar 包与目录；按 `howtorunvpsnew.md#4.1` 策略裁剪旧站点归档。

---

## 4. 验收清单（全部通过才可关闭 ISSUE-009）

1. **源站直连 TLS 严格校验（禁用 `-k`）**：
   - `curl -sI --resolve aigate.live:443:127.0.0.1 https://aigate.live/` 返回 `200`，且 `openssl s_client -connect 127.0.0.1:443 -servername aigate.live` 证书 SAN 包含 `DNS:aigate.live`。
   - `curl -sI --resolve ai.lovemoney.live:443:127.0.0.1 https://ai.lovemoney.live/` 返回 `308` → `https://aigate.live/`，证书 SAN 包含 `DNS:ai.lovemoney.live`。
2. **SSR 与预渲染 SEO 入口全部指向 `https://aigate.live`（0 处 `127.0.0.1:3101`）**：
   - 源站与公网分别抽检：`/`、`/en`、`/llm-gateway`、`/shops`、`/official-price`、`/guide`、`/en/guide` 的 `<link rel="canonical">`、`og:url`、JSON-LD `url`。
   - `/robots.txt` 末尾为 `Sitemap: https://aigate.live/sitemap.xml`。
   - `/sitemap.xml`、`/sitemap-static.xml`、`/sitemap-guide.xml`、`/sitemap-gateway-sites.xml`、`/llms.txt` 全部为 `https://aigate.live/...`。
3. **旧域跳转与已删除语言回归**：
   - `https://ai.lovemoney.live/llm-gateway?model=gpt` → `308` → `https://aigate.live/llm-gateway?model=gpt`（路径与参数完整保留）。
   - `https://aigate.live/ru/llm-gateway` 返回 `404`。
4. **公网浏览器与同机隔离**：
   - 真浏览器（`ego-browser`）打开 `https://aigate.live/`、`/en`、`/llm-gateway`、`/shops`、`/guide`（desktop + 390px）正常。
   - LikeShop `http://dtch.yg2022.top:8086/shop/`、`:8090/mobile/`、`:8095/admin/` 全为 `200`；`ai.yg2022.top`、`tuoke.lovemoney.ink` 正常；无生产采集进程/timer。
5. **（可选）Cloudflare 边缘确认**：确认 Cloudflare SSL/TLS 模式支持 `Full (Strict)`（若需要切模式由用户在 Cloudflare 后台操作或另批）。

---

## 5. 回滚方案

1. 恢复 `.env` 与 `dist`：
   ```bash
   cp -a /www/wwwroot/ai.lovemoney.live-backups/issue009-<STAMP>/.env.bak /www/wwwroot/ai.lovemoney.live/.env
   tar --recursive-unlink -xzf /www/wwwroot/ai.lovemoney.live-backups/ai.lovemoney.live-<STAMP>.tar.gz -C /www/wwwroot
   systemctl restart ai-lovemoney
   ```
2. 回退 Apache vhost（不影响 LikeShop 与 `ai.lovemoney.live`）：
   ```bash
   a2dissite aigate.live.conf
   apache2ctl configtest && systemctl reload apache2
   ```

---

## 6. 证据引用

- 历史记录：`taskexec/cardnav-web/docs/qa/p0_codex_t10050042.p009.md`、`docs/CURRENT_STATUS.md`
- 2026-12-30 只读复核：VPS `apache2ctl -S`、`certbot certificates`、`openssl x509`、`/etc/letsencrypt/renewal/ai.lovemoney.live.conf`、`/etc/systemd/system/ai-lovemoney.service`、生产 `.env`（脱敏）、origin `/robots.txt` / `/sitemap.xml` / `/llms.txt` / `/guide` / `/` 及本地 `.env`、`src/site.ts`、`src/seo.ts`。
