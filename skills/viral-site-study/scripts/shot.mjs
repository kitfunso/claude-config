// Usage: node shot.mjs <page.html> -> hero-desktop.png, hero-mobile.png (first screen), shot-desktop.png, shot-mobile.png (full page), plus console errors and overflow.
import { createRequire } from 'node:module';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PW || 'C:/Users/skf_s/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright');
const page = path.resolve(process.argv[2]);
const dir = path.dirname(page);
// SwiftShader gives headless Chrome WebGL, so three.js scenes render in the shots.
const browser = await chromium.launch({
  executablePath: process.env.CHROME || 'C:/Users/skf_s/AppData/Local/ms-playwright/chromium-1254/chrome-win64/chrome.exe',
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
});
let bad = 0;
for (const [name, width, height] of [['desktop', 1440, 900], ['mobile', 390, 844]]) {
  const p = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: name === 'mobile' ? 2 : 1 });
  const errors = [];
  p.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  p.on('pageerror', (e) => errors.push(String(e)));
  await p.goto(pathToFileURL(page).href, { waitUntil: 'networkidle' });
  await p.waitForTimeout(2500);
  const overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  const tall = await p.evaluate(() => document.documentElement.scrollHeight);
  await p.screenshot({ path: path.join(dir, `hero-${name}.png`) });
  await p.close();
  // Full page at scale 1: Chromium repeats the top of a capture taller than about 16,000 device pixels.
  const f = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  await f.goto(pathToFileURL(page).href, { waitUntil: 'networkidle' });
  await f.evaluate(async () => { for (let y = 0; y < document.documentElement.scrollHeight; y += 600) { window.scrollTo(0, y); await new Promise((r) => setTimeout(r, 60)); } window.scrollTo(0, 0); });
  await f.waitForTimeout(1200);
  await f.screenshot({ path: path.join(dir, `shot-${name}.png`), fullPage: true });
  await f.close();
  if (overflow > 0 || errors.length) bad++;
  console.log(`${name}: hero-${name}.png, shot-${name}.png, page ${tall}px tall, horizontal overflow ${overflow}px, console errors ${errors.length}${errors.length ? ': ' + errors.slice(0, 3).join(' | ') : ''}`);
}
await browser.close();
process.exit(bad ? 1 : 0);
