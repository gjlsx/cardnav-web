# ISSUE-017 — `/api/shop-products.json` returns stale `shop-products-packed` snapshot (Aug 28, 8 rows)

- **Priority**: P1
- **Status**: done
- **Discovered**: 2026-12-30 Step 5 live browser verification (`release-20261230-issue009-016-sponsor.md`, pre-existing since 2026-08-28)
- **Resolved**: 2026-12-30 under `tasklist12300430` (frozen product SHA `d35425dae18197f4e52fbf03a346e6d38f00818b`, `--no-ff` merge `aab8120b49f12abe7d12d43cf1c0db4ecde572bb`, deployed SHA `04b673f7a58781b6ddc6c4dc2c77a65ed438d3ae`)

## Root Cause

- `src/pages/api/shop-products.json.ts:14` prioritized `loadPackedShopProductsSnapshot()` (`public_snapshot_entries` key `shop-products-packed`, last updated `2026-08-28 17:11:24` with 8 legacy sample rows), whereas `scripts/collection/collection_lib/publisher.py` refreshes `shop-products` (`1,774` rows / `1,501` aggregated in-stock) and runtime tables without updating `shop-products-packed`.
- Clicking "最近刷新" on `/shops` fetched `GET /api/shop-products.json` and dropped the displayed list from `100/1,501` to `8/8` (`2026-08-28 06:55:00`).

## Resolution & Verification

- Removed the stale `shop-products-packed` read path (`loadPackedShopProductsSnapshot()`) so `src/pages/api/shop-products.json.ts` always runs `packShopProductsData(await loadShopProductsData({ target }))`, guaranteeing 100% parity with `/shops` SSR.
- Derived missing `latestRefreshedAt` / `latestRefreshTime` on `shop-products` snapshot reads before `productLimit`/`target` slicing (matching `loadMySqlShopProductsData()`), and added browser-safe strict UTC parser `src/time-format.ts` shared with `src/shop-products-data.ts` and Gateway snapshot loaders.
- Verified with dual-track review 2/2 PASS (`pnpm test` 168/168, `typecheck` 153 files 0 errors, dual-TZ tests, local standalone + `ego-browser`), deployed to `206.119.177.74` (backup `20261230-045152`), and confirmed on both VPS origin and public Cloudflare `HIT` (`p.length=pc=ipc=1501`, `l=1798556634000` / `2026-12-29 23:03:54`; `/shops` sort ascending/descending keeps `100/1501`; Step 5 QA: [release-20261230-issue017.md](../qa/release-20261230-issue017.md)).
