/**
 * 文件说明: 执行实际商品加载函数，验证失败回退、重试和并发请求复用。
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import vm from 'node:vm';

const source = fs.readFileSync(path.resolve('src/scripts/index.js'), 'utf8');
const replaceStart = source.indexOf('function replaceShopProductsData(');
const loaderStart = source.indexOf('async function loadShopProductsDataFromApi(');
const loaderEnd = source.indexOf("filtersForm?.addEventListener('submit'", loaderStart);
assert.ok(replaceStart >= 0 && loaderStart > replaceStart && loaderEnd > loaderStart);
const loadingFunctions = source.slice(replaceStart, loaderEnd);

const partialData = { v: 2, p: [[0, 0, 'SSR product']], s: [], c: [], u: [], x: 1 };
const fullData = { v: 2, p: [[0, 0, 'Full product']], s: [], c: [], u: [], x: 0 };

type ResponseStub = { ok: boolean; json(): Promise<unknown> };
type FetchStub = () => Promise<ResponseStub>;

function createLoader(fetchStub: FetchStub) {
  const context = vm.createContext({ fetch: fetchStub, partialData });
  vm.runInContext(`
    let shopProductsData = partialData;
    let isShopProductsDataLoading = false;
    let shopProductsDataLoadPromise = null;
    const shopsMessages = {};
    const flatRows = [];
    let currentFlatRows = flatRows;
    let favoriteButtons = [];
    let renderAttempts = 0;
    const merchantViewModule = null;
    const flatProductRowsContainer = { replaceChildren() {} };
    const productEmptyState = { classList: { add() {} } };
    const merchantEmptyState = { classList: { add() {} } };
    function shopProductsDataIsPartial() { return shopProductsData.x === 1; }
    function updateFlatProgressiveLoadSummary() {}
    function updateMerchantProgressiveLoadSummary() {}
    function buildFlatRows() {
      flatRows.length = 0;
      flatRows.push(...shopProductsData.p);
    }
    // The page's outer filtering pass requests full data while it is partial.
    async function applyFilters() {
      renderAttempts += 1;
      if (shopProductsDataIsPartial()) await loadShopProductsDataFromApi();
    }
    ${loadingFunctions}
    globalThis.loader = {
      load: loadShopProductsDataFromApi,
      state: () => ({
        data: shopProductsData,
        loading: isShopProductsDataLoading,
        pending: shopProductsDataLoadPromise !== null,
        renderAttempts,
      }),
    };
  `, context);
  return context.loader as {
    load(): Promise<boolean>;
    state(): { data: typeof partialData; loading: boolean; pending: boolean; renderAttempts: number };
  };
}

async function settlesWithin<T>(promise: Promise<T>) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      promise,
      new Promise<never>((_resolve, reject) => {
        timer = setTimeout(() => reject(new Error('shop data request did not settle')), 250);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

const failureCases: Array<{ name: string; firstFetch: FetchStub }> = [
  { name: 'HTTP 503', firstFetch: async () => ({ ok: false, json: async () => null }) },
  { name: 'network rejection', firstFetch: async () => { throw new Error('network unavailable'); } },
  { name: 'invalid JSON', firstFetch: async () => ({ ok: true, json: async () => { throw new SyntaxError('invalid JSON'); } }) },
  { name: 'null payload', firstFetch: async () => ({ ok: true, json: async () => null }) },
  { name: 'invalid products payload', firstFetch: async () => ({ ok: true, json: async () => ({ ...fullData, p: 'invalid' }) }) },
  { name: 'invalid sites payload', firstFetch: async () => ({ ok: true, json: async () => ({ ...fullData, s: 'invalid' }) }) },
];

for (const { name, firstFetch } of failureCases) {
  test(`shop products loader settles after ${name}, preserves initial data and can retry`, async () => {
    let fetchCount = 0;
    const loader = createLoader(async () => {
      fetchCount += 1;
      return fetchCount === 1 ? firstFetch() : { ok: true, json: async () => fullData };
    });

    assert.equal(await settlesWithin(loader.load()), false);
    assert.equal(loader.state().data, partialData);
    assert.equal(loader.state().loading, false);
    assert.equal(loader.state().pending, false);
    assert.equal(loader.state().renderAttempts, 0);

    assert.equal(await settlesWithin(loader.load()), true);
    assert.equal(loader.state().data.p, fullData.p);
    assert.equal(loader.state().data.x, 0);
    assert.equal(loader.state().loading, false);
    assert.equal(loader.state().pending, false);
    assert.equal(loader.state().renderAttempts, 0);
    assert.equal(fetchCount, 2);
  });
}

test('concurrent shop data loads share one fetch and finish with clean state', async () => {
  let fetchCount = 0;
  let completeFetch!: (response: ResponseStub) => void;
  const response = new Promise<ResponseStub>(resolve => { completeFetch = resolve; });
  const loader = createLoader(() => {
    fetchCount += 1;
    return response;
  });

  const first = loader.load();
  const second = loader.load();
  assert.equal(fetchCount, 1);
  assert.equal(loader.state().loading, true);
  assert.equal(loader.state().pending, true);
  completeFetch({ ok: true, json: async () => fullData });

  assert.deepEqual(await settlesWithin(Promise.all([first, second])), [true, true]);
  assert.equal(loader.state().data.p, fullData.p);
  assert.equal(loader.state().loading, false);
  assert.equal(loader.state().pending, false);
  assert.equal(loader.state().renderAttempts, 0);
});
