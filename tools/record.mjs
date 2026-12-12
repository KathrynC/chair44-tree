// record.mjs: the Chair44 Christmas tree web page (index.html, from the claude.ai artifact) recorded as video, frame by frame on a
// virtual clock (performance.now and requestAnimationFrame driven from here; Math.random seeded), so the video is reproducible and
// its timing is exact. Controls are hidden; the title stays. Kathryn 2026-12-12: "Or maybe we just generate a video of it".
// env: W, H (default 1080 x 1350), SECONDS (default 32 = two anneal cycles of 16 s), FPS (30), SEED (44), OUT (tree.mp4), TITLE (1/0)
import { createRequire } from 'module'; import os from 'os'; import path from 'path'; import { spawn } from 'child_process'; import { fileURLToPath } from 'url';
const require = createRequire(path.join(here, 'package.json'));
const { chromium } = require('playwright-core');
const CHROME = process.env.CHROME || undefined;   // path to a Chrome/Chromium binary; if unset, playwright-core's own browser is used
const here = path.dirname(fileURLToPath(import.meta.url));
const W = +(process.env.W || 1080), H = +(process.env.H || 1350), FPS = +(process.env.FPS || 30), N = Math.round(+(process.env.SECONDS || 32) * FPS);
const SEED = +(process.env.SEED || 44), OUT = path.join(here, process.env.OUT || 'tree.mp4'), TITLE = process.env.TITLE !== '0';
const b = await chromium.launch({ ...(CHROME ? { executablePath: CHROME } : {}), args: ['--use-angle=metal', '--enable-gpu'] });
const p = await b.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
const errs = []; p.on('pageerror', e => errs.push(e.message));
await p.addInitScript(([seed]) => {
  let s = seed >>> 0; Math.random = () => { s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  let vt = 0; const q = []; performance.now = () => vt;
  window.requestAnimationFrame = cb => { q.push(cb); return q.length; };
  window.__step = ms => { vt += ms; const cbs = q.splice(0); for (const cb of cbs) cb(vt); };
}, [SEED]);
await p.goto('file://' + path.join(here, '..', process.env.PAGE || 'index.html'));
await p.addStyleTag({ content: `footer{display:none!important}` + (TITLE ? '' : 'header{display:none!important}') });
await p.waitForTimeout(1500);                       // fonts and three.js from the CDN
for (let i = 0; i < 3; i++) await p.evaluate(() => window.__step(1000 / 30));   // settle
const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p', OUT], { stdio: ['pipe', 'inherit', 'inherit'] });
for (let f = 0; f < N; f++) {
  await p.evaluate(ms => window.__step(ms), 1000 / FPS);
  const img = await p.screenshot({ type: 'jpeg', quality: 95 });
  if (!ff.stdin.write(img)) await new Promise(r => ff.stdin.once('drain', r));
  if (f % 150 === 0) console.log('frame', f, 'of', N);
}
ff.stdin.end(); await new Promise(r => ff.on('close', r)); await b.close();
console.log(errs.length ? 'PAGE ERRORS: ' + errs.slice(0, 3).join(' | ') : 'no page errors', N, 'frames ->', OUT);
