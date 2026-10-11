# ISSUE-011 [P1] Remove Russian from the public project

Date: 2026-10-05 (Asia/Hong_Kong)
Status: done (local implementation and verification; production publication pending)

The user explicitly requested removal of Russian from the project; only Chinese and English remain supported. The preceding SEO/GEO feasibility discussion is scoped to those two languages.

## Scope and acceptance

- Remove the Russian locale, translations, guide/page content, sponsor translations and client-side locale paths. Reuse the existing supportedLocales source for menus, static routes, hreflang, Open Graph, sitemaps and llms.txt.
- Unsupported `/ru` and `/ru/*` requests return 404; do not introduce a redirect or a replacement language page. Chinese and English navigation, detail pages and static content continue to work.
- Keep original currency/country data, database fields and historical QA records. Update current operational language instructions without rewriting previous verification history.
- Verify targeted regression failures before implementation, the full Node suite, typecheck/build, generated routes and actual desktop/mobile browser entry points.
- This is a local source/build change. Production deployment, URL/TLS repair, collection, data import and telemetry activation are not part of this change. Record production as pending publication.
- `scripts/new_issue.sh` does not exist; ISSUE-011 uses the next available number in the existing issue index without adding a generator. No new tasklist is created for this independent direct fix.

## Verification

Targeted RED 30/36 -> GREEN 36/36; full Node suite 137/137; typecheck/build passed. The real desktop/mobile language menus contain only Chinese/English; all eleven discovery endpoints exclude Russian. Seven removed paths return 404 in both the restarted managed dev server and the built production server. Original currency data and historical records remain unchanged.

Detailed evidence: [QA](../qa/issue011.md), [HTTP checks](../qa/issue011.http.json), desktop/mobile screenshots. No production release occurred in this fix.

Publication follow-up, 2026-10-11: the separately authorized public-data refresh deployed this build. Public Chrome confirmed `/ru/llm-gateway`, `/ru/guide/` and `/ru/about/` return 404; Chinese/English pages and mobile layout passed. ISSUE-013 prevents obsolete prerendered pages from surviving the standard archive installation. [Release QA](../qa/issue013.md).
