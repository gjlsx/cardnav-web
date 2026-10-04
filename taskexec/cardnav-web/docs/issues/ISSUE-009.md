# ISSUE-009 — Production URL configuration

Priority: P1
Status: open
Scope: subsequent explicit production URL/TLS configuration repair; not part of the completed data refresh.

2026-10-05 p009 observed server PUBLIC_SITE_URL=http://127.0.0.1:3101 and actual canonical/OG URLs on public zh/en/ru pages pointing there. src/site.ts reads this environment variable; prerendered pages also need the correct build-time public URL. Existing server configuration was preserved in this data-only refresh.

Origin certificate issuer Let's Encrypt YE1, valid dates Aug27–Nov25 2026, SAN only ai.lovemoney.live. Direct aigate.live origin HTTPS fails curl60 hostname validation; -k origin route checks are supporting evidence only. Public Chrome navigation with certificate checks enabled succeeds. Python default-client public new-domain403 and old-domain certificate error are separately recorded, not silently bypassed.

Next task: narrow production domain config/build validation with reviewable backups, correct canonical/OG/sitemap URLs and new-domain SAN; keep other .env values/private settings, Apache/LikeShop isolation, source collection and telemetry unchanged. Validate public and direct-origin certificate checks separately, actual zh/en/ru browser URLs, robots/sitemap and old-domain path/query redirect. Do not claim SEO readiness before this passes.

Evidence: ../qa/p0_codex_t10050042.p009.md and its .network.json; docs/CURRENT_STATUS.md.
