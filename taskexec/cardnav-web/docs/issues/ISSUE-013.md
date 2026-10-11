# ISSUE-013 [P1] Remove obsolete build pages during standard publication

Date: 2026-10-11 (Asia/Hong_Kong)
Status: done (production validation passed)

During the user-authorized one-shot collection and website update, preflight found old Russian prerendered pages in production `dist/client/ru/`. The standard publisher overlaid the new archive onto the previous `dist`, retaining paths absent from the new Chinese/English build. `/ru/guide/` still returned 200 before publication.

The defect was reproduced with a temporary archive and destination on the VPS (expected stale-file absence failed, exit 1), then with a local GNU tar regression using the extraction command captured from the standard publisher. The regression failed because the obsolete page remained.

The publisher now uses GNU tar `--recursive-unlink` when extracting the archive containing only `dist`. Existing site/database backup creation and gzip validation precede this operation. Server `.env` and files outside `dist` remain outside the archive replacement. The regression checks obsolete-page removal, the new entry file, and unchanged `.env` contents.

Verification: deployment suite 12/12 passed, including the real temporary-table MySQL import/rollback/idempotency/snapshot-hash test and the real archive extraction regression. Production acceptance will additionally check removed Russian dynamic and prerendered routes, public pages and preserved public submissions. No source collection behavior, schema, production credentials, telemetry or TLS configuration was changed.

The repository-referenced `scripts/new_issue.sh` is absent. The skill helper returned an already-used ID, so ISSUE-013 was allocated from the verified highest existing index ID (ISSUE-012); no existing issue was overwritten.

Production acceptance on 2026-10-11: standard publisher exit 0, old Russian dynamic and prerendered routes return 404, server `.env` kept, all 11 snapshot hashes match local and all five server-only submission fingerprints are preserved. Public Chrome and LikeShop checks passed. Full release evidence: [QA](../qa/issue013.md).
