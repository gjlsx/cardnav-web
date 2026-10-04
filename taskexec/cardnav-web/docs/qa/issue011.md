# ISSUE-011 — Chinese/English-only public project

Date: 2026-10-05 (Asia/Hong_Kong)
Scope: local source, generated build and local browser verification; not a production release.

## Change

- Supported locales are `zh` and `en`. Removed Russian messages, 23 guide articles, four page-content files, sponsor translations, OG locale and five client-side Russian path fallbacks.
- Language menus, prerendered routes, hreflang, sitemaps and llms.txt reuse the existing supportedLocales source. The English partnership route imports English content directly.
- No Russian redirect is added. Unsupported Russian paths are 404. Original `rubPrice`, country/currency facts and historic verification records remain intact.
- Updated current README, collection-boundary and deployment acceptance instructions for the bilingual scope. Existing production data, environment and certificate settings were not changed.

## Verification

- RED: targeted Node command against public-web-seo, i18n-navigation, official-price-localization, gateway-disclosure and public-brand tests returned 36 tests / 30 pass / 6 expected failures while Russian was still supported. GREEN: the same command passed 36/36 after removal.
- `pnpm test`: 137/137, no failures or skips.
- `pnpm run typecheck`: 142 Astro files; zero errors/warnings/hints; TypeScript completed successfully.
- `pnpm run build`: exit 0. All 56 generated HTML pages belong to Chinese or English; `dist/client/ru` is absent. No Russian characters, hreflang or OG locale remain in generated HTML/JS/XML/text assets.
- Actual managed local entry `http://127.0.0.1:3101/`: desktop 1440px gateway language menu shows only Chinese/English; click English -> `/en/llm-gateway` with html lang en -> normal navigation to English partnership -> mobile 390px language menu -> Chinese partnership with html lang zh-CN. No pageerror; mobile document has no horizontal overflow. Screenshots were inspected: `issue011.desktop.png`, `issue011.mobile.png`.
- Twelve additional Chinese/English page requests returned 200 without Russian markup/text. All eleven robots/sitemap/llms endpoints returned 200 and exclude Russian entries. See `issue011.http.json` for paths and response sizes.
- Seven removed paths (`/ru`, shops query, gateway, guide, guide article, about and partnership) return 404 from the restarted managed dev server and an independently started server using the built production entry. Built English gateway, partnership and guide article returned 200. The temporary built server was stopped in finally.
- During verification the long-running dev service retained its old locale dependency graph: removed paths initially returned TypeError/ForbiddenRewrite 500 and a Vite error overlay intercepted the first browser click. Logs showed the stale rewrite to the former Russian route. A managed stop/start cleared that graph; all seven paths then became 404 without adding middleware exceptions. Managed dev remains running (PID 7120).
- Standard `git diff --check` passes. An intermediate check with core.autocrlf=false incorrectly treated existing CRLF as new whitespace; no file was normalized based on that diagnostic.
- Independent read-only review found no remaining Russian dependencies or currency-data deletion. Original non-language tasks, raw data, telemetry and production were unchanged.

## Remaining scope

The bilingual build is ready locally and has not been deployed. Production therefore retains the earlier release until the next authorized publication. Production canonical/origin TLS (ISSUE-009), full-backup restore parity (ISSUE-010), and broader existing-page SEO/GEO work remain separate. No ranking, AI citation or business milestone is claimed complete.
