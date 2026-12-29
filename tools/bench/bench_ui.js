// How long the window freezes with a big folder open. Start the app first, read only:
//   HOME=/tmp/bench/home python -m cratefreak --serve --port=8765 /tmp/bench/lib
//   node tools/bench/bench_ui.js            (needs Playwright with Chromium)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  p.on('pageerror', (e) => console.log('PAGE ERROR', e.message));
  let coverReqs = 0; p.on('request', (r) => { if (r.url().includes('/api/cover')) coverReqs++ });
  await p.addInitScript(() => { window.__lt = []; new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__lt.push(e.duration) }).observe({ type: 'longtask', buffered: true }) });
  const blocked = async (label, fn) => { await p.evaluate(() => { window.__lt = [] }); const t = Date.now(); await fn(); await p.waitForLoadState('networkidle'); await p.waitForTimeout(300);
    const lt = await p.evaluate(() => window.__lt); console.log(label.padEnd(34), 'wall', Date.now() - t - 300, 'ms | longest frozen', Math.round(Math.max(0, ...lt)), 'ms | total frozen', Math.round(lt.reduce((a, b) => a + b, 0)), 'ms') };
  const t0 = Date.now();
  await p.goto(process.env.CF_URL || 'http://127.0.0.1:8765/');
  await p.waitForFunction(() => document.querySelectorAll('#rows tr[data-path]').length > 10 && +document.querySelector('#status strong')?.textContent > 1000, null, { timeout: 120000 });
  console.log('open → list shown:', Date.now() - t0, 'ms; DOM nodes', await p.evaluate(() => document.getElementsByTagName('*').length));
  console.log('long tasks during load (ms):', (await p.evaluate(() => window.__lt)).map(Math.round));
  await p.waitForTimeout(2000);
  console.log('cover thumbnail requests after load:', coverReqs);
  await blocked('type one letter in search', () => p.fill('#q', 'a'));
  await blocked('clear search', () => p.fill('#q', ''));
  await blocked('filter "Da ottimizzare"', () => p.click('#filter-todo'));
  await blocked('filter "Tutti"', () => p.click('#filter-all'));
  await blocked('click a row (panel)', () => p.click('#rows tr:nth-child(5) td:nth-child(4)'));
  await blocked('select all 4000', () => p.evaluate(() => document.querySelector('#sel-all').click()));
  await blocked('scroll to the end', () => p.evaluate(async () => { const w = document.querySelector('.table-wrap'); for (let i = 0; i < 40; i++) { w.scrollTop += 900; await new Promise((r) => requestAnimationFrame(r)) } }));
  console.log('rows drawn after scrolling:', await p.evaluate(() => document.querySelectorAll('#rows tr[data-path]').length));
  console.log('JS heap MB', await p.evaluate(() => Math.round(performance.memory.usedJSHeapSize / 2 ** 20)), '| cover requests total', coverReqs);
    await b.close();
})();
