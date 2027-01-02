// Frames of a scroll-driven page at evenly spaced scroll points. Usage: node filmshot.mjs <page.html> [frames=10] -> crops/fd-NN.png, crops/fm-NN.png
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PW || 'C:/Users/skf_s/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright');
const page = path.resolve(process.argv[2]);
const n = Number(process.argv[3] || 10);
const dir = path.join(path.dirname(page), 'crops');
fs.mkdirSync(dir, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.CHROME || 'C:/Users/skf_s/AppData/Local/ms-playwright/chromium-1254/chrome-win64/chrome.exe',
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
});
for (const [name, width, height] of [['d', 1440, 900], ['m', 390, 844]]) {
  const p = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  const errors = [];
  p.on('pageerror', (e) => errors.push(String(e)));
  await p.goto(pathToFileURL(page).href, { waitUntil: 'networkidle' });
  await p.waitForTimeout(1500);
  const max = await p.evaluate(() => document.documentElement.scrollHeight - innerHeight);
  // Step with the wheel, so scroll-linked timelines see real scroll events between frames.
  let at = 0;
  for (let i = 0; i < n; i++) {
    const y = Math.round((max * i) / Math.max(1, n - 1));
    while (at < y) { const d = Math.min(400, y - at); await p.mouse.wheel(0, d); at += d; await p.waitForTimeout(40); }
    await p.waitForTimeout(900);
    await p.screenshot({ path: path.join(dir, `f${name}-${String(i).padStart(2, '0')}.png`) });
  }
  console.log(`${name}: ${n} frames over ${max}px of scroll, page errors ${errors.length}${errors.length ? ': ' + errors.slice(0, 2).join(' | ') : ''}`);
  await p.close();
}
await browser.close();
