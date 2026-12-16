// 用內建 Chromium 檢查回憶錄網頁：錯誤訊息、是否超出畫面寬度、圖片是否載入、明星鳥順序，並各截一張圖。
// 用法：node check_page.js /絕對路徑/index.html /截圖資料夾
const { chromium } = require('playwright');
(async () => {
  const [file, outDir] = process.argv.slice(2);
  const b = await chromium.launch();
  for (const [w, scheme, tag] of [[1280, 'light', 'desktop'], [400, 'dark', 'phone']]) {
    const p = await b.newPage({ viewport: { width: w, height: 900 }, colorScheme: scheme });
    const errs = [];
    p.on('pageerror', e => errs.push(e.message));
    p.on('console', m => { if (m.type() === 'error') errs.push(m.text()) });
    await p.goto('file://' + file, { waitUntil: 'load' });
    await p.evaluate(() => document.querySelectorAll('img[loading=lazy]').forEach(i => i.loading = 'eager'));
    await p.waitForTimeout(1200);
    const info = await p.evaluate(() => ({
      overflow: document.documentElement.scrollWidth > innerWidth,
      background: getComputedStyle(document.body).backgroundColor,
      brokenImages: [...document.images].filter(i => !i.naturalWidth).map(i => i.getAttribute('src')),
      stars: [...document.querySelectorAll('#stars .card h3')].map(h => h.firstChild.textContent.trim()),
    }));
    console.log(tag, JSON.stringify({ errs, ...info }));
    if (outDir) await p.screenshot({ path: `${outDir}/${tag}.png`, fullPage: true });
    await p.close();
  }
  await b.close();
})();
