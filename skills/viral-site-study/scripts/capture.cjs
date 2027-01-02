// Captures each site's first screen (desktop and phone), a full scrolled page, and a probe of what it ships. Env: OUT, SITES ([[slug,url],...]), PW, CHROME.
const fs = require('fs');
const PW = process.env.PW || 'C:/Users/skf_s/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright';
const CHROME = process.env.CHROME || 'C:/Users/skf_s/AppData/Local/ms-playwright/chromium-1254/chrome-win64/chrome.exe';
const { chromium } = require(PW);
const OUT = process.env.OUT;
if (!OUT || !process.env.SITES) { console.error('Set OUT (capture folder) and SITES (json list of [slug, url]).'); process.exit(2); }
fs.mkdirSync(OUT, { recursive: true });
const sites = JSON.parse(fs.readFileSync(process.env.SITES, 'utf8'));
const probe = () => {
  const vis = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const txt = (el) => (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim();
  const h1 = document.querySelector('h1');
  const cs = (el, p) => (el ? getComputedStyle(el)[p] : '');
  const scripts = [...document.scripts].map((s) => s.src).filter(Boolean);
  const hay = scripts.join(' ').toLowerCase() + ' ' + [...document.querySelectorAll('link[rel=modulepreload],link[rel=preload]')].map((l) => l.href).join(' ').toLowerCase();
  const above = [...document.querySelectorAll('a,button')].filter((e) => vis(e) && e.getBoundingClientRect().top < 900 && txt(e).length > 1 && txt(e).length < 40).map(txt);
  return {
    title: document.title,
    desc: (document.querySelector('meta[name=description]') || {}).content || '',
    h1: h1 ? txt(h1) : '',
    h1Font: cs(h1, 'fontFamily'), h1Size: cs(h1, 'fontSize'), h1Weight: cs(h1, 'fontWeight'), h1Color: cs(h1, 'color'),
    bodyFont: cs(document.body, 'fontFamily'), bodyBg: cs(document.body, 'backgroundColor'), htmlBg: cs(document.documentElement, 'backgroundColor'),
    h2: [...document.querySelectorAll('h2')].filter(vis).map(txt).filter(Boolean).slice(0, 24),
    nav: [...document.querySelectorAll('header a, nav a')].filter(vis).map(txt).filter((t) => t && t.length < 30).slice(0, 16),
    aboveFoldCtas: [...new Set(above)].slice(0, 14),
    three: window.__THREE__ ? String(window.__THREE__) : (/three/.test(hay) ? 'script' : ''),
    gsap: !!window.gsap || /gsap/.test(hay), lottie: !!window.lottie || !!document.querySelector('lottie-player,dotlottie-player') || /lottie/.test(hay),
    spline: !!document.querySelector('spline-viewer') || /spline/.test(hay), rive: /rive/.test(hay),
    canvases: [...document.querySelectorAll('canvas')].filter(vis).map((c) => { const r = c.getBoundingClientRect(); return `${Math.round(r.width)}x${Math.round(r.height)}@${Math.round(r.top + scrollY)}`; }).slice(0, 8),
    videos: [...document.querySelectorAll('video')].filter(vis).length,
    imgs: document.images.length, height: document.documentElement.scrollHeight,
    sections: document.querySelectorAll('main section, body > section').length,
    generator: (document.querySelector('meta[name=generator]') || {}).content || '',
    fonts: [...new Set([...document.fonts].filter((f) => f.status === 'loaded').map((f) => f.family.replace(/"/g, '')))].slice(0, 10),
    lenis: !!window.lenis || !!document.querySelector('html.lenis'), next: !!window.__NEXT_DATA__ || !!document.querySelector('script[src*="/_next/"]'), framer: /framer/.test(hay) || !!document.querySelector('[data-framer-name]'),
    cursorNone: getComputedStyle(document.body).cursor === 'none' || !!document.querySelector('[class*=cursor i]'),
    words: (document.body.innerText || '').split(/\s+/).filter(Boolean).length,
  };
};
// One browser per site: a heavy WebGL page that kills its browser takes down only its own capture.
async function one([slug, url]) {
  const rec = { slug, url };
  let browser;
  try {
    browser = await chromium.launch({ executablePath: CHROME, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36' });
    const p = await ctx.newPage();
    await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
    await p.waitForTimeout(1200);
    await p.screenshot({ path: `${OUT}/${slug}-early-d.jpg`, type: 'jpeg', quality: 65 }).catch(() => {});
    await p.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {});
    await p.waitForTimeout(3500);
    await p.screenshot({ path: `${OUT}/${slug}-hero-d.jpg`, type: 'jpeg', quality: 72 });
    Object.assign(rec, await p.evaluate(probe));
    for (let y = 0; y < Math.min(rec.height || 0, 30000); y += 700) { await p.evaluate((v) => window.scrollTo(0, v), y); await p.waitForTimeout(160); }
    await p.evaluate(() => window.scrollTo(0, 0)); await p.waitForTimeout(800);
    rec.heightAfter = await p.evaluate(() => document.documentElement.scrollHeight);
    await p.screenshot({ path: `${OUT}/${slug}-full.jpg`, type: 'jpeg', quality: 60, fullPage: true }).catch((e) => (rec.fullErr = String(e).slice(0, 120)));
    await ctx.close();
    const m = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true });
    const mp = await m.newPage();
    await mp.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
    await mp.waitForLoadState('networkidle', { timeout: 12000 }).catch(() => {});
    await mp.waitForTimeout(2500);
    await mp.screenshot({ path: `${OUT}/${slug}-hero-m.jpg`, type: 'jpeg', quality: 72 });
    await m.close();
  } catch (e) { rec.error = String(e).slice(0, 200); }
  finally { if (browser) await browser.close().catch(() => {}); }
  fs.writeFileSync(`${OUT}/${slug}.json`, JSON.stringify(rec, null, 1));
  console.log(JSON.stringify({ slug, ok: !rec.error, three: rec.three, canvases: (rec.canvases || []).length, h1: (rec.h1 || '').slice(0, 70), error: rec.error }));
}
(async () => {
  const queue = sites.slice();
  await Promise.all(Array.from({ length: 3 }, async () => { while (queue.length) await one(queue.shift()); }));
})();
