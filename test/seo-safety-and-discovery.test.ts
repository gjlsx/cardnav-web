/**
 * 文件说明: 验证 HTML 内 JSON 安全、sitemap 日期边界和既有页面的中英发现入口。
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import {
  buildLlmsTxt,
  buildSitemapIndexXml,
  buildSitemapTxt,
  buildSitemapXml,
  getPublicSeoRoutesForAllLocales,
  getStaticPublicSeoRoutes,
  type PublicSeoRoute,
} from '../src/seo-routes.js';
import { getMessages } from '../src/i18n/messages.js';

const baseUrl = 'https://aigate.live';

test('HTML JSON keeps untrusted text inert and round-trips the original values', async () => {
  assert.ok(fs.existsSync(path.resolve('src/json-for-html.ts')), 'shared HTML JSON serializer must exist');
  const { serializeJsonForHtml } = await import('../src/json-for-html.js');
  const data = {
    name: '</script><script id="injected">alert(1)</script>',
    description: '</ScRiPt><img src=x onerror=alert(1)><!-- & >',
    url: 'https://example.com/?a=1&b=2',
    lines: '\u2028\u2029',
    nested: ['中文', 'English', 1, null, true],
  };
  const serialized = serializeJsonForHtml(data);
  assert.equal(/[<>&\u2028\u2029]/u.test(serialized), false);
  assert.deepEqual(JSON.parse(serialized), data);
});

function lastmodsFor(value: string) {
  const route: PublicSeoRoute = {
    pathname: '/llm-gateway/example', title: 'Example', description: 'Example', changefreq: 'daily', lastmod: value,
  };
  return [
    buildSitemapXml(baseUrl, [route]),
    buildSitemapIndexXml(baseUrl, [{ pathname: '/sitemap-gateway-sites.xml', lastmod: value }]),
  ].map(xml => xml.match(/<lastmod>([^<]+)<\/lastmod>/u)?.[1]);
}

test('sitemap dates preserve explicit offsets and valid calendar dates', () => {
  const cases = [
    ['2026-10-04', '2026-10-04'],
    ['2024-02-29', '2024-02-29'],
    ['2000-02-29', '2000-02-29'],
    ['2026-10-04T16:55:48Z', '2026-10-04T16:55:48Z'],
    ['2026-10-05T00:55:48.123+08:00', '2026-10-05T00:55:48.123+08:00'],
    ['2026-10-05T06:55:48+14:00', '2026-10-05T06:55:48+14:00'],
    ['2026-10-04 16:55:48.123456+00:00', '2026-10-04T16:55:48.123456+00:00'],
    [' 2026-10-04T16:55:48Z ', '2026-10-04T16:55:48Z'],
  ];
  for (const [input, expected] of cases) {
    assert.deepEqual(lastmodsFor(input), [expected, expected], input);
  }
});

test('timezone-free collection datetimes publish only the known calendar date', () => {
  for (const input of ['2026-10-04 16:55:48', '2026-10-04 16:55:48.123456', '2026-10-04T16:55:48']) {
    assert.deepEqual(lastmodsFor(input), ['2026-10-04', '2026-10-04'], input);
  }
});

test('sitemaps omit invalid dates instead of rolling them over or emitting arbitrary text', () => {
  const inputs = [
    '', 'not-a-date', 'Sun Oct 04 2026 16:55:48 GMT+0000', '<script>&',
    '1900-02-29', '2026-02-29', '2026-02-30', '2026-04-31',
    '2026-13-01', '2026-00-10', '2026-10-00',
    '2026-10-04 24:00:00', '2026-10-04 16:60:00', '2026-10-04 16:55:60',
    '2026-10-04T16:55:48+24:00', '2026-10-04T16:55:48+03:60',
    '2026-10-04T16:55:48+14:30', '2026-10-04T16:55:48+15:00',
  ];
  for (const input of inputs) {
    assert.deepEqual(lastmodsFor(input), [undefined, undefined], input);
  }
});

test('ranking, partnership and sponsor pages are discoverable in Chinese and English', () => {
  const routes = getPublicSeoRoutesForAllLocales();
  const documents = [buildSitemapXml(baseUrl, routes), buildSitemapTxt(baseUrl, routes), buildLlmsTxt(baseUrl, routes)];
  for (const locale of ['zh', 'en'] as const) {
    const prefix = locale === 'en' ? '/en' : '';
    const messages = getMessages(locale);
    for (const [suffix, title] of [
      ['/ranking-reference', messages.nav.modelLeaderboard],
      ['/partnership', messages.nav.partnership],
      ['/sponsor', messages.actions.sponsor],
    ]) {
      const pathname = `${prefix}${suffix}`;
      const matches = routes.filter(route => route.pathname === pathname);
      assert.equal(matches.length, 1, pathname);
      assert.equal(matches[0].title, title, pathname);
      assert.ok(matches[0].description.trim(), pathname);
      for (const document of documents) assert.ok(document.includes(`${baseUrl}${pathname}`), pathname);
    }
  }
});

test('each sponsor page appears exactly once in the static sitemap and llms.txt', () => {
  const routes = [...getStaticPublicSeoRoutes('zh'), ...getStaticPublicSeoRoutes('en')];
  const sitemap = buildSitemapXml(baseUrl, routes);
  const llms = buildLlmsTxt(baseUrl, getPublicSeoRoutesForAllLocales());
  for (const pathname of ['/sponsor', '/en/sponsor']) {
    assert.equal(routes.filter(route => route.pathname === pathname).length, 1, pathname);
    assert.equal(sitemap.split(`<loc>${baseUrl}${pathname}</loc>`).length - 1, 1, pathname);
    assert.equal(llms.split(`](${baseUrl}${pathname})`).length - 1, 1, pathname);
  }
});

test('gateway list metadata describes a web page rather than a second website', () => {
  const source = fs.readFileSync(path.resolve('src/pages/llm-gateway.astro'), 'utf8');
  assert.equal(/type:\s*'webpage'/u.test(source), true);
  assert.equal(/type:\s*'website'/u.test(source), false);
});
