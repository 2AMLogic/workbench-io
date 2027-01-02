// Draw the adapters plugged into the next board, from the KiCad files. Pictures only, nothing is checked here.
//   npm pack three@0.185.0 && tar xzf three-0.185.0.tgz
//   node hardware/next-board/pictures/plugged_in.mjs package
// Needs KiCad 10's kicad-cli with its 3D models, Chrome and ImageMagick. Writes two files in docs/images.
import { execFile, spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, normalize, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const run = promisify(execFile), wait = ms => new Promise(r => setTimeout(r, ms));
const here = dirname(fileURLToPath(import.meta.url)), board = dirname(here), images = resolve(board, '../../docs/images');
const three = resolve(process.argv[2] ?? 'package'), tmp = mkdtempSync(join(tmpdir(), 'plugged-'));
const chromePath = process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const NAMES = ['breakout', 'rs232', 'rs485', 'can', 'onewire', 'pmod', 'qwiic', 'arm'];

// where each header's first contact is, read from the board
const pcb = readFileSync(join(board, 'next-board.kicad_pcb'), 'utf8');
function header(value) {
  const block = pcb.split('\n\t(footprint ').find(b => b.includes(`"Value" "${value}"`));
  return /\n\t\t\(at ([\d.]+) ([\d.]+)/.exec(block).slice(1).map(Number);
}
const [fx, fy] = header('FAST PINS 1.2-5 V'), [wx, wy] = header('WIDE PINS -12 to +24 V'), up = 12.6;    // mm from the board to the adapter's top
const MASK = '#12306e';                                      // blue only in the picture, so the adapters stand out
const plug = name => name === 'rs232' ? { url: 'glb/rs232/rs232.glb', x: wx - 22.86 - 9.5, y: wy - 8, z: up, mask: MASK } : { url: `glb/${name}/${name}.glb`, x: fx - 7.5, y: fy - 8, z: up, mask: MASK };
const base = { url: 'glb/board/board.glb', x: 0, y: 0, z: 0 };

async function glb(file, name) {
  mkdirSync(join(tmp, name));                                // kicad-cli keeps a temporary file of a fixed name beside its output
  const out = join(tmp, name, `${name}.glb`);
  const args = ['pcb', 'export', 'glb', '--subst-models', '--include-silkscreen', '--include-soldermask', '--include-pads', '--user-origin', '0x0mm', '-f', '-o', out, file];
  const { stdout, stderr } = await run('kicad-cli', args, { maxBuffer: 1 << 26, cwd: join(tmp, name) });
  for (const line of new Set((stdout + stderr).match(/Could not add 3D model[^\n]*/g) ?? [])) console.log(name, line);
}
const made = process.env.GLB;                                // a folder of earlier exports, to change a view without waiting
if (!made) await Promise.all([glb(join(board, 'next-board.kicad_pcb'), 'board'), ...NAMES.map(n => glb(join(board, 'adapters', n, `${n}.kicad_pcb`), n))]);

const roots = { '/three/': three, '/glb/': made ?? tmp, '/': here };
const server = createServer((q, r) => {
  const path = decodeURIComponent(q.url.split('?')[0]), root = Object.keys(roots).find(k => path.startsWith(k));
  const file = normalize(join(roots[root], path.slice(root.length)));
  try {
    const body = readFileSync(file);
    r.writeHead(200, { 'content-type': file.endsWith('.js') ? 'text/javascript' : file.endsWith('.html') ? 'text/html' : 'application/octet-stream' }).end(body);
  } catch { r.writeHead(404).end(); }
}).listen(0, '127.0.0.1');
await new Promise(r => server.on('listening', r));

const chrome = spawn(chromePath, ['--headless=new', '--enable-unsafe-swiftshader', ...(process.platform === 'darwin' ? ['--use-angle=metal'] : []), '--remote-debugging-port=0', `--user-data-dir=${join(tmp, 'profile')}`, '--no-first-run', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const port = await new Promise(r => { let t = ''; chrome.stderr.on('data', d => { t += d; const m = /127\.0\.0\.1:(\d+)/.exec(t); if (m) r(m[1]); }); });
await wait(500);
const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl), waiting = {};
let id = 0;
await new Promise(r => { ws.onopen = r; });
ws.onmessage = m => { const d = JSON.parse(m.data); if (d.method === 'Runtime.exceptionThrown') console.log(d.params.exceptionDetails.exception?.description); waiting[d.id]?.(d.result); };
const send = (method, params = {}) => new Promise(r => { waiting[++id] = r; ws.send(JSON.stringify({ id, method, params })); });
await send('Runtime.enable');

async function shot(name, width, height, scene) {
  console.log(name);
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 2, mobile: false });
  await send('Page.navigate', { url: 'about:blank' });
  await send('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/scene.html#${encodeURIComponent(JSON.stringify(scene))}` });
  for (let n = 0; ; n++) {
    await wait(200);
    if ((await send('Runtime.evaluate', { expression: 'document.title' })).result.value === 'done') break;
    if (n > 300) throw new Error(`${name} did not draw`);
  }
  writeFileSync(join(tmp, `${name}.png`), Buffer.from((await send('Page.captureScreenshot', { format: 'png' })).data, 'base64'));
}
try {
  await shot('both', 1500, 900, { parts: [base, plug('breakout'), plug('rs232')], target: [104, 0, 72], az: 18, el: 48, dist: 425 });
  for (const name of NAMES) {
    const wide = name === 'rs232', scene = { parts: [base, plug(name)], target: [wide ? 154 : 104, 8, fy - 3.4], az: 22, el: 40, dist: 235 };
    if (name === 'onewire') scene.boxes = [{ x: fx - 7.5 + 26.58, y: fy - 8 + 17.77, z: up, w: 13.2, d: 18, h: 12.5, color: '#2a2a2c' }];   // KiCad has no model of its socket
    await shot(name, 900, 560, scene);
  }
  await run('magick', [join(tmp, 'both.png'), '-fuzz', '2%', '-trim', '+repage', '-bordercolor', '#f4f5f7', '-border', '50', '-resize', '2000x', '-quality', '86', join(images, 'next-board-plugged-in.jpg')]);
  await run('magick', ['montage', ...NAMES.map(n => join(tmp, `${n}.png`)), '-tile', '2x', '-geometry', '1000x+6+6', '-quality', '84', join(images, 'next-board-adapters-plugged-in.jpg')]);
} finally { ws.close(); chrome.kill(); server.closeAllConnections(); server.close(); }
process.exit();
