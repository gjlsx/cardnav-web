# ISSUE-010 — Full-backup restore parity investigation

Priority: P1
Status: open

2026-10-05 first release was rolled back using verified gzip backup 20261005-011012. All 25 table counts, 11 snapshot keys/times and four server-only public submission content fingerprints returned to baseline. gateway-reference-ranking, gateway-sites and shop-products payload text hashes differed from initial preflight; JSON remained valid. A selected backup literal decoded to the restored hash for gateway-reference-ranking, so no claim of complete byte-identical recovery is justified. Root cause and semantic equivalence remain unproven.

Corrected final release 20261005-012742 uses the approved fresh local merged public data; all 11 snapshot byte hashes match local exactly and excludes all raw/audit tables. This resolves live data parity, not the full-backup question. Historical backup retention follows the existing latest-per-kind policy.

Next task: investigate only in an explicitly approved isolated restore target or session temporary tables; compare server source bytes, dump literals, decoded values and restore hashes without printing dump/payload bodies. Cover JSON escaping/encoding, dump/client versions and binary-mode behavior, private-table safety and transaction failures. Do not experiment by repeatedly restoring production or import raw into the public release path.

Evidence: ../qa/p0_codex_t10050042.p005.md, p009.before.json and p009.after.json.
