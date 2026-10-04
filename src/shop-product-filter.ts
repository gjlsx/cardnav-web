/** 商品首屏与浏览器共享查询、库存、价格筛选和价格排序。 */
import { buildShopSearchQuery, matchesShopSearchQuery, type ShopSearchRow } from './shop-search-query.js';
import { prioritizeShopProductRows } from './shop-sponsored-pinning.js';
import type { PublicProductRow } from './store.js';

export type ShopProductFilters = {
  query?: string;
  showSoldOut?: boolean;
  matchCategory?: boolean;
  priceMin?: string;
  priceMax?: string;
};

type FilterRow = ShopSearchRow & { inStock: boolean | 0 | 1; priceValue: number };
type PriceRow = { priceValue: number; originalIndex: number };

export function parseBound(value: string) {
  if (!value.trim()) return null;
  const number = Number(value);
  return Number.isFinite(number) && number >= 0 ? number : null;
}

export function priceValueForSort(priceNumber: number | null, priceUnit: string | null) {
  if (typeof priceNumber !== 'number' || !Number.isFinite(priceNumber)) return -1;
  const unit = (priceUnit ?? '').trim().toLowerCase();
  if (['¥', '￥', '元', 'cny', 'rmb'].includes(unit)) return priceNumber;
  // Preserve the existing display filter's approximate USD conversion.
  if (unit === '$' || unit === 'usd') return priceNumber * 7;
  return -1;
}

export function createShopProductPredicate(filters: ShopProductFilters) {
  const query = buildShopSearchQuery(filters.query ?? '');
  const options = { matchCategory: Boolean(filters.matchCategory), matchMerchant: false };
  const min = parseBound(filters.priceMin ?? '');
  const max = parseBound(filters.priceMax ?? '');
  return (row: FilterRow) => Boolean(filters.showSoldOut || row.inStock)
    && ((min === null && max === null) || (row.priceValue >= 0
      && (min === null || row.priceValue >= min) && (max === null || row.priceValue <= max)))
    && matchesShopSearchQuery(row, query, options);
}

export function compareShopProductPrices(left: PriceRow, right: PriceRow, direction = 'asc') {
  const leftMissing = left.priceValue < 0;
  const rightMissing = right.priceValue < 0;
  if (leftMissing !== rightMissing) return leftMissing ? 1 : -1;
  return (leftMissing ? 0 : (left.priceValue - right.priceValue) * (direction === 'desc' ? -1 : 1))
    || left.originalIndex - right.originalIndex;
}

export function selectShopProducts(products: PublicProductRow[], filters: ShopProductFilters) {
  const matches = createShopProductPredicate(filters);
  const rows = products.map((product, originalIndex) => ({
    product, originalIndex,
    productName: product.name.toLowerCase(), categoryName: product.categoryName.toLowerCase(),
    inStock: product.inStock, priceValue: priceValueForSort(product.priceNumber, product.priceUnit),
    productFavoriteKey: `${product.categoryName}-${product.name}`.toLowerCase(),
    siteFavoriteKey: product.siteId || product.siteName, sponsor: product.siteSponsor,
  })).filter(matches).sort(compareShopProductPrices);
  return prioritizeShopProductRows(rows, { favoriteProductKeys: new Set(), favoriteSiteKeys: new Set() })
    .map(row => row.product);
}
