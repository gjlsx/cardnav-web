# ISSUE-017 — `/api/shop-products.json` returns stale `shop-products-packed` snapshot (Aug 28, 8 rows)

- **Priority**: P1
- **Status**: open
- **Discovered**: 2026-12-30 Step 5 live browser verification (`release-20261230-issue009-016-sponsor.md`, pre-existing since 2026-08-28)

## Observation

- Initial SSR on `https://aigate.live/shops` (`src/pages/shops.astro:52`, calling `loadShopProductsData`) correctly renders `100/1,501` in-stock products with refreshed `2026-12-29 23:03:54` timestamps.
- Clicking "最近刷新" (or any client-side interaction that fetches `GET /api/shop-products.json`) drops the displayed list from `100/1,501` to `8/8` dated `2026-08-28 06:55:00`, while the header counter remains `1,501`.
- Root cause: `src/pages/api/shop-products.json.ts:14` prioritizes `loadPackedShopProductsSnapshot()` (`public_snapshot_entries` key `shop-products-packed`, last updated `2026-08-28 17:11:24` with only 8 legacy rows), whereas the collection merge/publish pipeline refreshes `shop-products` (`2026-12-29 23:43:20`) and runtime tables without updating `shop-products-packed`.

## Recommended Next Fix (Separate Approved Task)

- Either refresh `shop-products-packed` in the existing snapshot publisher alongside `shop-products`, or update `src/pages/api/shop-products.json.ts` / `loadPackedShopProductsSnapshot()` to pack from the fresh `shop-products` snapshot / runtime tables so SSR and client-side sort/filter stay 100% consistent.
- Verify with Node tests + real browser sort/filter click on `/shops`.
