# ISSUE-014 [P1] Parse CardNav's grouped price columns

Date: 2026-10-27 (Asia/Hong_Kong)
Status: done (local regression and production data verification passed)

The authorized data refresh found CardNav detail tables with eight columns: sequence, model, group, unit, input, output, cache read and cache write. The existing seven-column parser read group notes as units and shifted every numeric price. An explicit import of batch `batch-20261026185957-267709` failed with MySQL 1406 on `gateway_model_prices.unit` and rolled back. No partial gateway refresh reached runtime or production.

The parser now recognizes the grouped table header and shifts the unit and four price indexes together. Existing seven-column parsing, model allowlisting, model deduplication, raw auditing and import transactions remain in place. A regression with a long group note and distinct values in all four price columns failed before the repair and passed afterward. Crawlee tests: 46/46; shared collection tests: 59/59.

Separately, the initial raw persistence failed with MySQL 1153: the largest captured CardNav payload was 4,194,727 bytes, exceeding the local 4,194,304-byte packet limit. The operation temporarily raises the local runtime limit to 64 MiB. This is an operational setting, not a schema migration or a production change.

Saved local payloads are reparsed through `build_cardnav_captures` and the existing `ReusableRepository.persist_captures` raw transaction. The superseded parsed batch is retained for audit and marked failed with the replacement batch ID; only the corrected batch is explicitly imported. The regular public-runtime exporter and documented server MySQL import handle the data sync. No collector or code build is uploaded.

The repository's documented `scripts/new_issue.sh` helper is absent; ISSUE-014 was allocated after checking the existing scope-local issue index and locks.

Accepted corrected CardNav batch: `batch-20261026190418-511953`, imported successfully. The temporary local packet limit was restored to 4 MiB. Production public data sync passed after the user explicitly approved merging the same-URL Sidrune submission; the remaining nine server-only submissions, 13 excluded tables and the unchanged production build passed fingerprint verification. All 11 public snapshots match local. Backup stamp: `20261027-031155`. The source repair is local; no new production build was needed or uploaded.

Verification and release evidence: [QA](../qa/issue014.md).
