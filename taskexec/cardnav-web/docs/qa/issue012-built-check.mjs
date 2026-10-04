/** Read-only smoke checks against a temporary instance of the actual built server. */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import { setTimeout as wait } from 'node:timers/promises';

const listener = net.createServer();
await new Promise(resolve => listener.listen(0, '127.0.0.1', resolve));
const port = listener.address().port;
await new Promise(resolve => listener.close(resolve));
const child = spawn(process.execPath, ['dist/server/entry.mjs'], {
  env: { ...process.env, HOST: '127.0.0.1', PORT: String(port) }, windowsHide: true, stdio: 'ignore',
});
const base = `http://127.0.0.1:${port}`;
const results = [];
try {
  let ready = false;
  for (let attempt = 0; attempt < 40; attempt++) {
    try { ready = (await fetch(`${base}/robots.txt`, { signal: AbortSignal.timeout(300) })).ok; } catch {}
    if (ready) break;
    await wait(200);
  }
  assert.ok(ready, 'built server starts');
  for (const pathname of ['/shops', '/en/shops', '/shops/gpt-plus', '/en/shops/claude-pro',
    '/shops?q=no-matching-product-xyz', '/shops?q=%28', '/shops/gpt-plus?q=Claude%20Pro']) {
    const response = await fetch(base + pathname);
    assert.equal(response.status, 200, pathname);
    const html = await response.text();
    const tbody = html.match(/<tbody[^>]*id="flatProductRows"[^>]*>([\s\S]*?)<\/tbody>/u)?.[1] ?? '';
    const escapes = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'" };
    const names = [...tbody.matchAll(/class="product-text">([^<]*)<\/span>/gu)]
      .map(m => m[1].replace(/&(amp|lt|gt|quot|#39);/gu, entity => escapes[entity]));
    const ld = JSON.parse(html.match(/<script[^>]*type="application\/ld\+json"[^>]*>([\s\S]*?)<\/script>/u)[1]);
    const list = ld['@graph'].find(node => node['@type'] === 'ItemList')?.itemListElement ?? [];
    const empty = pathname.includes('no-matching') || pathname.includes('%28');
    assert.equal(names.length > 0, !empty, pathname);
    assert.equal(list.length, Math.min(20, names.length), pathname);
    // Decode Astro text escaping; full DOM parity is also checked in a real browser.
    assert.ok(list.every((item, index) => item.name.endsWith(` - ${names[index]}`)), pathname);
    const robots = html.match(/<meta name="robots" content="([^"]+)"/u)?.[1];
    assert.equal(robots, pathname.includes('?') ? 'noindex,follow' : 'index,follow', pathname);
    results.push({ pathname, status: response.status, rows: names.length, jsonldItems: list.length, robots });
  }
  for (const pathname of ['/sitemap-static.xml', '/sitemap.txt', '/llms.txt']) {
    const response = await fetch(base + pathname);
    assert.equal(response.status, 200);
    const text = await response.text();
    for (const entrance of ['/ranking-reference', '/en/ranking-reference', '/partnership', '/en/partnership']) {
      assert.ok(text.includes(entrance), `${pathname} includes ${entrance}`);
    }
    assert.ok(!text.includes('/ru/'), pathname);
    results.push({ pathname, status: response.status, entrances: 4 });
  }
  const result = { verifiedAt: new Date().toISOString(), builtServer: true, results };
  fs.writeFileSync(new URL('issue012.built-http.json', import.meta.url), `${JSON.stringify(result, null, 2)}\n`);
  console.log(JSON.stringify(result));
} finally {
  child.kill();
  if (child.exitCode === null) await new Promise(resolve => child.once('exit', resolve));
}
