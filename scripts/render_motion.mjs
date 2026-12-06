import { chromium } from 'playwright';
import fs from 'fs/promises';
import path from 'path';

const SCENE = process.env.SCENE || 'scenes/scene.html';
const WIDTH = parseInt(process.env.WIDTH || '1080', 10);
const HEIGHT = parseInt(process.env.HEIGHT || '1920', 10);
const FPS = parseInt(process.env.FPS || '30', 10);
const SECONDS = parseInt(process.env.SECONDS || '12', 10);
const FRAMES = FPS * SECONDS;

const framesDir = 'frames';
await fs.mkdir(framesDir, { recursive: true });

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ deviceScaleFactor: 1 });
await page.setViewportSize({ width: WIDTH, height: HEIGHT });

const sceneUrl = path.resolve(SCENE).split(path.sep).join('/');
await page.goto('file://' + sceneUrl, { waitUntil: 'load' });
await page.waitForTimeout(1200);

// Does the scene expose a deterministic frame renderer? (GSAP timelines etc.)
const hasHook = await page.evaluate(() => typeof window.renderFrame === 'function');
console.log('renderFrame hook: ' + hasHook);

for (let i = 0; i < FRAMES; i++) {
  const t = i / FPS;
  if (hasHook) {
    await page.evaluate((tt) => window.renderFrame(tt), t);
  } else {
    await page.evaluate((tt) => {
      document.documentElement.style.setProperty('--t', tt + 's');
    }, t);
  }
  await page.waitForTimeout(Math.max(2, Math.round(1000 / FPS) - 6));
  const padded = String(i + 1).padStart(5, '0');
  await page.screenshot({
    path: path.join(framesDir, 'f' + padded + '.png'),
    fullPage: false,
    animations: 'disabled',
  });
  if ((i + 1) % FPS === 0) console.log('frame ' + (i + 1) + '/' + FRAMES);
}

await browser.close();
console.log('done: ' + FRAMES + ' frames at ' + WIDTH + 'x' + HEIGHT + ' @' + FPS);
