// Render overlay layers frame-by-frame to transparent PNGs.
const { chromium } = require('playwright');
const fs = require('fs'); const path = require('path');
const [,, dur, fps, outDir, only] = process.argv;
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  await p.goto('file://' + path.join(__dirname, process.env.HTML || 'overlay.html'));
  await p.evaluate(() => document.fonts.ready);
  await p.waitForTimeout(800);
  const n = Math.round(parseFloat(dur) * parseInt(fps));
  for (const layer of ['back', 'front']) {
    fs.mkdirSync(path.join(outDir, layer), { recursive: true });
    for (let i = 0; i < n; i++) {
      if (only && !only.split(',').includes(String(i))) continue;
      const t = i / parseInt(fps);
      const len = await p.evaluate(([t, l]) => window.renderAt(t, l), [t, layer]);
      if (len === 0) continue;
      await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
      await p.screenshot({ path: path.join(outDir, layer, String(i).padStart(4, '0') + '.png'), omitBackground: true });
    }
  }
  await b.close();
})();
