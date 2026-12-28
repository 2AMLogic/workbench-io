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
const expected = { i2c: ['0xE1  0xE8  0xEF  0xF6', 'Written', 'No device answered'], swd: ['Connected', '0xCAFE1235', 'Written', 'The chip refused'] };
for (const [bus, answers] of Object.entries(expected)) {
  await page.click('#t-' + bus);
  for (const [i, answer] of answers.entries()) {
    await page.selectOption('#example', String(i));
    await run();
    check(await text('result') === answer && await text('outtext') === 'Off', `${bus} request ${i + 1}: ${answer}, outputs off afterwards`);
    if (i === 0) await shot(bus);
    if (answer === 'Connected') check(await page.isHidden('#f-address') && await page.isHidden('#f-value'), 'connect asks for no address or value');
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
for (const width of [400, 720]) for (const colorScheme of ['light', 'dark']) {
  await page.emulateMedia({ colorScheme }); await page.setViewportSize({ width, height: 900 }); await page.click('#t-i2c'); await volts('3.3'); await run();
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${width} px, ${colorScheme}: no sideways scrolling`);
  await shot(`w${width}-${colorScheme}`);
}
check(!problems.length, 'no script errors ' + problems.join('; '));
await browser.close();
process.exit(failed ? 1 : 0);
