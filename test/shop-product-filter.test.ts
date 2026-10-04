/** 验证服务端与浏览器复用的商品筛选、价格和首批选择。 */
import assert from 'node:assert/strict';
import test from 'node:test';
import type { PublicProductRow } from '../src/store.js';
import fs from 'node:fs';
import { aggregateCatalogProducts } from '../src/catalog.js';
import { packShopProductsData, shopProductPriceUnit, shopProductRefreshTime } from '../src/shop-products-data.js';

import * as implementation from '../src/shop-product-filter.js';
const product = (name: string, overrides: Partial<PublicProductRow> = {}): PublicProductRow => ({
  name, categoryName: 'OpenAI', price: '¥20', priceNumber: 20, priceUnit: '¥', inStock: true,
  refreshedAt: null, refreshTime: '', siteId: 'shop', siteName: 'Shop', siteUrl: '',
  siteProductRefreshSuccessAt: null, siteProductRefreshSuccessTime: '', siteScore: 0,
  siteSponsor: false, clickCount: 0, score: 0, ...overrides,
});

test('first batch selection searches the complete aggregate before limiting', () => {
  const products = Array.from({ length: 110 }, (_, i) => product(`Claude Pro ${i}`));
  products.push(product('GPT Plus beyond first hundred'));
  assert.deepEqual(implementation.selectShopProducts(products, { query: 'gpt plus' }).map(p => p.name),
    ['GPT Plus beyond first hundred']);
  assert.equal(implementation.selectShopProducts(products, {}).slice(0, 100).length, 100);
});

test('selection preserves advanced OR/NOT, stock, category and invalid-query semantics', () => {
  const products = [product('GPT Plus'), product('GPT Pro'), product('GPT Plus free'),
    product('GPT Plus sold out', { inStock: false }), product('subscription', { categoryName: 'GPT Plus' })];
  assert.deepEqual(implementation.selectShopProducts(products, { query: 'gpt (plus|pro) -free' }).map(p => p.name),
    ['GPT Plus', 'GPT Pro']);
  assert.equal(implementation.selectShopProducts(products, { query: 'gpt plus', showSoldOut: true }).length, 3);
  assert.equal(implementation.selectShopProducts(products, { query: 'gpt plus', matchCategory: true }).length, 3);
  assert.equal(implementation.selectShopProducts(products, { query: '(' }).length, 0);
  assert.equal(implementation.selectShopProducts(products, { query: 'no-matching-product' }).length, 0);
});

test('price bounds include endpoints, normalize packed currency aliases and exclude unknown prices only with bounds', () => {
  const products = [product('CNY', { priceNumber: 21, priceUnit: 'CNY' }),
    product('USD', { priceNumber: 3, priceUnit: 'USD' }), product('unknown', { priceNumber: null }),
    product('unsupported currency', { priceUnit: 'EUR' })];
  assert.deepEqual(implementation.selectShopProducts(products, { priceMin: '21', priceMax: '21' }).map(p => p.name), ['CNY', 'USD']);
  assert.equal(implementation.selectShopProducts(products, { priceMin: '-1', priceMax: 'invalid' }).length, 4);
  assert.equal(implementation.selectShopProducts(products, { priceMin: '22', priceMax: '21' }).length, 0);
  assert.equal(implementation.priceValueForSort(3, '$'), 21);
  assert.equal(implementation.priceValueForSort(20, ''), -1);
});

test('default ascending order keeps missing prices last and equal prices stable', () => {
  const products = [product('unknown', { priceNumber: null }), product('high', { priceNumber: 30 }),
    product('equal first'), product('low', { priceNumber: 10 }), product('equal second')];
  assert.deepEqual(implementation.selectShopProducts(products, {}).map(p => p.name),
    ['low', 'equal first', 'equal second', 'high', 'unknown']);
});

test('server selection and browser predicate agree on query, price and availability', () => {
  const products = [product('GPT Plus', { priceNumber: 5, priceUnit: '$' }), product('GPT Plus free'),
    product('GPT Pro'), product('GPT Plus unavailable', { inStock: false })];
  const options = { query: 'gpt plus -free', priceMin: '30', priceMax: '40' };
  const predicate = implementation.createShopProductPredicate(options);
  const browserNames = products.filter(p => predicate({ productName: p.name.toLowerCase(),
    categoryName: p.categoryName.toLowerCase(), inStock: p.inStock ? 1 : 0,
    priceValue: implementation.priceValueForSort(p.priceNumber, p.priceUnit) })).map(p => p.name);
  assert.deepEqual(browserNames, implementation.selectShopProducts(products, options).map(p => p.name));
});

test('SSR reads the same packed currency and aggregate refresh time as the browser', () => {
  const products = aggregateCatalogProducts([
    product('GPT Plus', { standardProduct: 'gpt-plus', siteId: 'old-cheap', priceUnit: 'CNY',
      refreshedAt: '2026-10-01T00:00:00Z', refreshTime: '2026-10-01 08:00:00' }),
    product('GPT Plus', { standardProduct: 'gpt-plus', siteId: 'new-expensive', priceNumber: 30,
      refreshedAt: '2026-10-05T00:00:00Z', refreshTime: '2026-10-05 08:00:00' }),
  ]);
  const data = packShopProductsData({ sites: [], products, totalSiteCount: 2, totalProductCount: 1,
    latestRefreshTime: '', isPartial: false });
  assert.equal(shopProductPriceUnit(data, data.p[0]), '¥');
  assert.equal(shopProductRefreshTime(data.p[0]), '2026-10-05 08:00:00');
  const page = fs.readFileSync('src/pages/shops.astro', 'utf8');
  assert.match(page, /shopProductPriceUnit\(renderedShopData, renderedShopData\.p\[index\]\)/);
  assert.match(page, /shopProductRefreshTime\(renderedShopData\.p\[index\]\)/);
});
