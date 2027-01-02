// Records a 12 s clip per site (load, intro motion, slow scroll) to OUT/vid-<slug>/. Env: OUT, SITES, PW, CHROME. One browser per site.
const fs = require('fs');
const PW = process.env.PW || 'C:/Users/skf_s/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright';
const CHROME = process.env.CHROME || 'C:/Users/skf_s/AppData/Local/ms-playwright/chromium-1254/chrome-win64/chrome.exe';
const { chromium } = require(PW);
const OUT = process.env.OUT;
if (!OUT || !process.env.SITES) { console.error('Set OUT (capture folder) and SITES (json list of [slug, url]).'); process.exit(2); }
const sites = JSON.parse(fs.readFileSync(process.env.SITES, 'utf8'));
async function one([slug, url]) {
  let browser;
  try {
    browser = await chromium.launch({ executablePath: CHROME, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
    const v = await browser.newContext({ viewport: { width: 1280, height: 800 }, recordVideo: { dir: `${OUT}/vid-${slug}`, size: { width: 960, height: 600 } } });
    const p = await v.newPage();
    await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
    await p.waitForTimeout(6000);
    for (let i = 0; i < 24; i++) { await p.mouse.wheel(0, 100); await p.waitForTimeout(200); }
    await p.waitForTimeout(1000);
    await v.close();
    console.log(JSON.stringify({ slug, ok: true }));
  } catch (e) { console.log(JSON.stringify({ slug, ok: false, error: String(e).slice(0, 120) })); }
  finally { if (browser) await browser.close().catch(() => {}); }
}
(async () => {
  const queue = sites.slice();
  await Promise.all(Array.from({ length: 3 }, async () => { while (queue.length) await one(queue.shift()); }));
})();
