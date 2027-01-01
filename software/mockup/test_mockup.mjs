// Runs the mockup in Chrome: every recorded request, refusals, voltage changes and narrow screens.
//   node test_mockup.mjs <folder that holds playwright-core> [folder for screenshots]
import { createRequire } from 'node:module';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const { chromium } = createRequire(path.resolve(process.argv[2], 'x.js'))('playwright-core');
const shots = process.argv[3], browser = await chromium.launch({ channel: 'chrome' });
const page = await browser.newPage({ viewport: { width: 1320, height: 1000 } });
let failed = 0;
const check = (ok, text) => { console.log((ok ? 'ok    ' : 'FAIL  ') + text); failed += !ok; };
const problems = [];
page.on('pageerror', e => problems.push(e.message));
page.on('console', m => m.type() === 'error' && problems.push(m.text()));
await page.goto(pathToFileURL(path.join(import.meta.dirname, 'index.html')).href);
const text = id => page.textContent('#' + id);
const run = async () => { await page.click('#run'); await page.waitForFunction(() => !document.getElementById('run').disabled); };
const volts = v => page.$eval('#volts', (e, v) => { e.value = v; e.dispatchEvent(new Event('input')); }, v);
const shot = async name => shots && page.screenshot({ path: path.join(shots, name + '.png'), fullPage: true });

await shot('start');
check(/^[0-9a-f]{40}(-dirty)?$/.test(await text('commit')), 'the page names the emulator commit that was recorded');
const expected = { i2c: ['0xE1  0xE8  0xEF  0xF6', 'Written', 'No device answered'], swd: ['0xCAFE1235', 'Written', 'The chip refused'] };
for (const [bus, answers] of Object.entries(expected)) {
  await page.click('#t-' + bus);
  for (const [i, answer] of answers.entries()) {
    await page.selectOption('#example', String(i));
    await run();
    check(await text('result') === answer && await text('outtext') === 'Off', `${bus} request ${i + 1}: ${answer}, outputs off afterwards`);
    if (i === 0) await shot(bus);
    if (bus === 'swd' && i === 0) {
      await page.fill('#f-address', '0x20000010'); await run();
      check((await text('msg')).includes('only replay') && await text('result') === 'Not run' &&
        await text('rnote') === '', 'a refused SWD read clears the preceding word, elapsed time and parity');
      const blank = await page.$eval('#c', c => !c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some(v => v));
      check(blank && await text('read') === '', 'a refused read clears the preceding waveform and measurements');
    }
  }
}
for (const [value, why] of [['0x20000002', 'multiple of 4'], ['zz', 'not a number'], ['0x20000010', 'only replay']]) {
  await page.fill('#f-address', value); await page.click('#run');
  check((await text('msg')).includes(why) && await text('outtext') === 'Off', `address ${value} is refused`);
}
for (const v of ['0', '1.5', '5.5']) {
  await page.click('#t-i2c'); await volts(v); await run();
  check(await text('result') === 'Not run' && await text('outtext') === 'Off', `outputs stay off at ${v} V`);
}
await page.click('#t-program'); await volts('3.3'); await page.click('#run');
await page.waitForFunction(() => document.getElementById('outtext').textContent === 'On');
await shot('program');
await volts('0');
check(await text('outtext') === 'Off' && (await text('log')).includes('reason=fault'), 'losing the target turns the outputs off');
await volts('3.3'); await page.selectOption('#f-bus', 'swd'); await page.click('#run');
await page.waitForFunction(() => document.getElementById('outtext').textContent === 'On');
await volts('5');
check(await text('outtext') === 'Off' && (await text('log')).includes('reason=voltage_changed'), 'SWD stops when the voltage needs a slower clock');
await page.click('#run');
await page.waitForFunction(() => document.getElementById('outtext').textContent === 'On');
await page.click('#off');
check(await text('outtext') === 'Off', 'Turn off works');
// The bus and clock belong to the run, not to the form
await volts('3.3'); await page.click('#run');
await page.waitForFunction(() => document.getElementById('outtext').textContent === 'On');
await page.selectOption('#f-bus', 'spi');
check(await text('clk') === '16.7 MHz', 'choosing another bus does not change the running clock');
await volts('5');
check(await text('outtext') === 'Off' && (await text('msg')).includes('3.8 V'), 'SWD still stops after another bus is chosen');
for (const [v, mhz, khz] of [['1.8', '15.0', 15000], ['5', '13.6', 13636], ['3.3', '16.7', 16666]]) {
  await page.reload(); await page.click('#t-program');
  await volts(v); await page.selectOption('#f-bus', 'swd'); await page.click('#run');
  await page.selectOption('#f-bus', 'uart');
  await page.waitForFunction(() => document.getElementById('outtext').textContent === 'On');
  check(await text('clk') === mhz + ' MHz' && (await text('log')).includes(`bus=swd clock_khz=${khz} `),
    `SWD at ${v} V uses ${mhz} MHz after selecting UART while loading`);
  check(await text('wtitle') === 'Wiring for next run (UART)', 'the selected UART wiring is labeled for the next run');
  await volts('3.4');
  check(await text('outtext') === 'On' && await text('clk') === mhz + ' MHz',
    `SWD keeps its ${mhz} MHz clock when the voltage changes to 3.4 V`);
}
await volts('1.8');
check(await text('outtext') === 'Off' && (await text('msg')).includes('1.9 V'), 'SWD stops below the fast voltage range');
await page.reload(); await page.click('#t-program'); await page.selectOption('#f-bus', 'swd');
await page.click('#run'); await volts('3.4');
await page.waitForFunction(() => document.getElementById('outtext').textContent === 'On');
check((await text('log')).includes('vt_mv=3400') && !(await text('log')).includes('voltage_changed'), 'a small change while loading is measured, not an error');
await page.click('#off');
await page.click('#run'); await volts('0'); await page.waitForFunction(() => !document.getElementById('run').disabled);
check(await text('result') === 'Not run' && !(await text('log')).includes('reason=fault'), 'a target lost while loading is not run');
await volts('3.3');
const wired = { spi: '3 CS 5 MOSI 7 MISO 9 SCLK 8', jtag: '3 TMS 5 TDI 7 TDO 9 TCK 8', uart: '19 TX 21 RX 20', i2c: '7 SCL 9 SDA 8', swd: '7 SWCLK 9 SWDIO 8' };
for (const [bus, want] of Object.entries(wired)) {
  await page.selectOption('#f-bus', bus);
  const got = await page.$$eval('#wiring tr', rows => rows.slice(1).map(r => r.cells[0].textContent + (r.cells[1].textContent === 'GND' ? '' : ' ' + r.cells[2].textContent.split(',')[0])).join(' '));
  check(got === want, `${bus} wiring: ${got}`);
}
{
  const touch = await browser.newPage({ viewport: { width: 400, height: 900 }, hasTouch: true });
  await touch.goto(page.url()); await touch.locator('#c').scrollIntoViewIfNeeded();
  const box = await touch.locator('#c').boundingBox(), tap = x => touch.touchscreen.tap(box.x + x, box.y + 60), read = () => touch.textContent('#read');
  await tap(120); const first = await read(); await tap(220); const both = await read(); await tap(260);
  check(/mark: 0/.test(first) && / [1-9]\d* cycles/.test(both) && /mark: 0/.test(await read()), `two taps measure, a third starts again: ${both}`);
  await touch.close();
}
for (const width of [400, 720]) for (const colorScheme of ['light', 'dark']) {
  await page.emulateMedia({ colorScheme }); await page.setViewportSize({ width, height: 900 }); await page.click('#t-i2c'); await volts('3.3'); await run();
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${width} px, ${colorScheme}: no sideways scrolling`);
  await shot(`w${width}-${colorScheme}`);
}
check(!problems.length, 'no script errors ' + problems.join('; '));
await browser.close();
process.exit(failed ? 1 : 0);
