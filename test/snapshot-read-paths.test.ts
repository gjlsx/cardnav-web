/** Exercise the actual public loaders and routes, replacing only the MySQL boundary. */
import assert from 'node:assert/strict';
import { after, beforeEach, mock, test } from 'node:test';
import mysql from 'mysql2/promise';
import { GET as shopApi } from '../src/pages/api/shop-products.json.js';
import { GET as sitesApi } from '../src/pages/api/llm-gateway/sites.json.js';
import { GET as modelsApi } from '../src/pages/api/llm-gateway/models.json.js';
import { loadGatewaySiteBySlug, loadGatewaySites, loadShopProductsData } from '../src/store.js';
import { packShopProductsData, shopProductRefreshTime } from '../src/shop-products-data.js';

const utc = '2026-12-29 19:19:51';
const beijing = '2026-12-30 03:19:51';
const ms = Date.UTC(2026, 11, 29, 19, 19, 51);
const snapshots = new Map<string, unknown>();
const reads: string[] = [];
const pool = {
  async query(sql: string, [key]: string[]) {
    if (sql.includes('FROM public_snapshot_entries')) {
      reads.push(key);
      const payload = snapshots.get(key);
      if (payload instanceof Error) throw payload;
      return [payload ? [{ payload }] : []];
    }
    if (sql.includes('FROM shop_products')) return [[{
      site_id: 'runtime', name: 'Runtime', standard_product: 'claude-pro', in_stock: 1, refreshed_at: new Date(ms),
    }]];
    if (sql.includes('MAX(last_product_refresh_success_at)')) return [[{ total_site_count: 1, latest_refreshed_at: new Date(ms) }]];
    if (sql.includes('FROM shop_sites')) return [[{ id: 'runtime', last_product_refresh_success_at: new Date(ms) }]];
    throw new Error(`Unexpected SQL: ${sql}`);
  },
};
mock.method(mysql, 'createPool', () => pool);
after(() => mock.restoreAll());
beforeEach(() => {
  snapshots.clear();
  reads.length = 0;
});

async function get(route: typeof shopApi, search = '') {
  const request = new Request(`http://localhost/${search}`);
  const response = await route({ request } as Parameters<typeof shopApi>[0]);
  assert.equal(response.status, 200);
  return response.json();
}

const product = {
  siteId: 'a', siteName: 'A', categoryName: 'Plan', name: 'Claude', standardProduct: 'claude-pro',
  price: '¥10', priceNumber: 10, priceUnit: '¥', inStock: true, sampledAt: utc, refreshedAt: utc,
};
const shop = {
  sites: [
    { id: 'a', name: 'A', url: '', lastProductRefreshSuccessAt: '2026-12-30T02:00:00+08:00' },
    { id: 'b', name: 'B', url: '', lastProductRefreshSuccessAt: utc },
    { id: 'c', name: 'C', url: '', lastProductRefreshSuccessAt: '2026-12-32 12:00:00' },
  ],
  products: [product, { ...product, siteId: 'b', siteName: 'B' }, { ...product, name: 'Grok', standardProduct: 'super-grok', inStock: false }],
  latestRefreshedAt: null, latestRefreshTime: '', totalProductCount: 3, totalSiteCount: 3,
};

for (const tz of ['UTC', 'Asia/Shanghai']) {
  test(`shop API and SSR share aggregates and UTC timestamps under ${tz}`, async t => {
    const previous = process.env.TZ;
    t.after(() => { if (previous === undefined) delete process.env.TZ; else process.env.TZ = previous; });
    process.env.TZ = tz;
    snapshots.set('shop-products-packed', { pc: 8, p: Array(8).fill([]) });
    snapshots.set('shop-products', JSON.stringify(shop));
    const data = await get(shopApi);
    assert.deepEqual(reads, ['shop-products']);
    assert.deepEqual(data, packShopProductsData(await loadShopProductsData()));
    assert.deepEqual([data.pc, data.ipc, data.p.length, data.x, data.l], [2, 1, 2, 0, ms]);
    assert.deepEqual([data.s[1][3], data.p[0][8], data.p[0][17]], [ms, ms, ms]);
    assert.equal(shopProductRefreshTime(data.p[0]), beijing);
    const filtered = await get(shopApi, '?target=%20claude-pro%20');
    assert.deepEqual([filtered.pc, filtered.ipc, filtered.p[0][10], filtered.l], [1, 1, 'claude-pro', ms]);
    const limited = await loadShopProductsData({ productLimit: 1, target: 'super-grok' });
    assert.equal(limited.latestRefreshedAt, utc);
    assert.equal(limited.latestRefreshTime, beijing);
  });
}

test('shop summary prefers a valid explicit timestamp, otherwise ignores invalid or absent sources', async () => {
  snapshots.set('shop-products', { ...shop, latestRefreshedAt: '1970-01-01T00:00:00Z' });
  assert.equal((await get(shopApi)).l, 0);
  snapshots.set('shop-products', { ...shop, latestRefreshedAt: 'bad' });
  assert.equal((await get(shopApi)).l, ms);
  snapshots.set('shop-products', { ...shop, sites: [], latestRefreshedAt: 'bad' });
  const empty = await loadShopProductsData();
  assert.equal(empty.latestRefreshedAt, null);
  assert.equal(empty.latestRefreshTime, '');
});

test('missing snapshot row or table falls back to runtime even with an orphaned packed snapshot', async () => {
  snapshots.set('shop-products-packed', { pc: 8 });
  for (const code of [null, 'ER_NO_SUCH_TABLE', '42P01']) {
    if (code) snapshots.set('shop-products', Object.assign(new Error(), { code }));
    const data = await get(shopApi);
    assert.equal(data.pc, 1);
    assert.deepEqual([data.p[0][2], data.l], ['Runtime', ms]);
  }
});

test('gateway site list, pagination and slug preserve ranking, raw timestamps and existing Beijing labels', async () => {
  const site = { slug: 'live', name: 'Live', siteScore: 60, sponsor: 1, modelFamilies: ['GPT'],
    createdAt: utc, createdTime: utc, sampledAt: utc, latestGatewayRefreshAt: utc, latestGatewayRefreshTime: utc };
  const seed = { ...site, slug: 'seed', name: 'Seed', siteScore: 50, sponsor: true, createdAt: '', createdTime: beijing,
    latestGatewayRefreshAt: new Date(ms).toISOString(), latestGatewayRefreshTime: beijing };
  snapshots.set('gateway-sites', { sites: [seed, site] });
  const list = await loadGatewaySites({ limit: 1 });
  assert.equal(list.totalSiteCount, 2);
  assert.deepEqual(list.sites, [{ ...site, sponsor: false, createdTime: beijing, latestGatewayRefreshTime: beijing }]);
  assert.deepEqual(await loadGatewaySiteBySlug('live'), list.sites[0]);
  const page = await get(sitesApi, '?offset=1&model=gpt');
  assert.deepEqual(page.items, [seed]);
  assert.deepEqual(page.sponsored, [seed]);
});

test('gateway model API converts valid At fields only and preserves unpriced models', async () => {
  const models = [
    { latestGatewayRefreshAt: utc, latestGatewayRefreshTime: utc },
    { latestGatewayRefreshAt: '2026-02-30 00:00:00', latestGatewayRefreshTime: beijing },
    { latestGatewayRefreshAt: null, latestGatewayRefreshTime: '' },
  ];
  snapshots.set('gateway-models', { models, totalModelCount: 3 });
  assert.deepEqual((await get(modelsApi)).items, [{ ...models[0], latestGatewayRefreshTime: beijing }, models[1], models[2]]);
});
