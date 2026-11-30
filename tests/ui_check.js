/* Browser check of the dashboard: every page, three screen sizes, dark and light.
   Looks for script errors, sideways scrolling, and (optional) accessibility problems with axe-core.
   Also exercises the new console parts: cabinet switcher, menu collapse, phone "More" sheet, the Calls page.

   Start a demo monitor first (no camera needed):
     python3 aedmon.py --demo --config /tmp/demo.json --data /tmp/demo-data
   where /tmp/demo.json holds {"web":{"host":"127.0.0.1","port":8099,"password":"demo-pass","on_demand":false},"climate":{"enabled":true,"interval":5}}
   (the climate part is optional: without it the check expects the "not set up" message)

   Then:
     node tests/ui_check.js [http://127.0.0.1:8099] [demo-pass] [folder for screenshots]
   Optional accessibility scan: install axe-core (npm install axe-core) and set AXE_PATH=/path/to/axe.min.js
   Needs Playwright with Chromium (require('playwright')). Exit code 1 if anything fails. */
const { chromium } = require('playwright');
const fs = require('fs');
const BASE = process.argv[2] || 'http://127.0.0.1:8099';
const PASS = process.argv[3] || 'demo-pass';
const OUT = process.argv[4] || '';
const AXE = process.env.AXE_PATH && fs.existsSync(process.env.AXE_PATH) ? fs.readFileSync(process.env.AXE_PATH, 'utf8') : '';
const TABS = ['overview', 'cabinets', 'trends', 'system', 'events', 'snaps', 'calls', 'settings'];
const SIZES = [['desktop', { width: 1440, height: 900 }], ['tablet', { width: 900, height: 1000 }], ['phone', { width: 390, height: 844 }]];
let failed = 0;
const fail = (m) => { failed++; console.log('FAIL', m); };
const ok = (m) => console.log('ok  ', m);

(async () => {
  const browser = await chromium.launch();
  for (const theme of ['dark', 'light']) {
    for (const [sname, vp] of SIZES) {
      const ctx = await browser.newContext({ viewport: vp, httpCredentials: { username: 'u', password: PASS }, colorScheme: theme, deviceScaleFactor: 1 });
      const page = await ctx.newPage();
      const errs = [];
      page.on('pageerror', (e) => errs.push('pageerror: ' + e.message));
      page.on('console', (m) => { if (m.type() === 'error' && !/favicon|stream\.mjpg/.test(m.text())) errs.push('console: ' + m.text()); });
      await page.addInitScript((t) => { try { localStorage.setItem('aedpref', JSON.stringify({ theme: t, refresh: 2, hour12: false, guide: false, rail: false })); } catch (e) {} }, theme);
      await page.goto(BASE + '/#overview');
      await page.waitForFunction(() => document.getElementById('htitle') && document.getElementById('htitle').textContent !== 'Connecting...', null, { timeout: 15000 });
      for (const t of TABS) {
        await page.evaluate((x) => { location.hash = x; }, t);
        await page.waitForTimeout(900);
        const tag = `${theme}/${sname}/${t}`;
        const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        if (over > 1) fail(`${tag}: sideways scroll ${over}px`); else ok(`${tag}: fits`);
        const visible = await page.evaluate((x) => !document.getElementById('t-' + x).classList.contains('hidden'), t);
        if (!visible) fail(`${tag}: page not shown`);
        if (OUT) await page.screenshot({ path: `${OUT}/${theme}-${sname}-${t}.png`, fullPage: false });
        if (AXE) {
          await page.evaluate(AXE);
          const r = await page.evaluate(async () => (await axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21aa'] })).violations.map((v) => v.id + ' x' + v.nodes.length + ' ' + v.nodes.slice(0, 2).map((n) => n.target.join(' ')).join(' | ')));
          if (r.length) fail(`${tag}: axe ${r.join(' ; ')}`); else ok(`${tag}: axe clean`);
        }
      }
      if (errs.length) fail(`${theme}/${sname}: ${[...new Set(errs)].join(' ; ')}`); else ok(`${theme}/${sname}: no script errors`);
      if (theme === 'dark') {
        // console parts
        await page.evaluate(() => { location.hash = 'overview'; });
        await page.waitForTimeout(500);
        await page.click('#cabsw');
        const menu = await page.evaluate(() => !document.getElementById('cabmenu').classList.contains('hidden'));
        menu ? ok(`${sname}: cabinet switcher opens`) : fail(`${sname}: cabinet switcher`);
        await page.keyboard.press('Escape');
        if (sname === 'desktop') {
          await page.click('#b-rail');
          const col = await page.evaluate(() => document.getElementById('shell').classList.contains('rail-collapsed'));
          col ? ok('desktop: menu collapses') : fail('desktop: menu collapse');
          await page.click('#b-rail');
        }
        if (sname === 'phone') {
          await page.click('#navmore');
          const shown = await page.evaluate(() => getComputedStyle(document.getElementById('sheet')).display !== 'none');
          shown ? ok('phone: More sheet opens') : fail('phone: More sheet');
          await page.click('#sheet button[data-t=system]');
          await page.waitForTimeout(400);
          (await page.evaluate(() => location.hash)) === '#system' ? ok('phone: More sheet navigates') : fail('phone: More sheet navigation');
        }
        // cabinet climate card: with the sensor on it shows a temperature, otherwise it says it is not set up
        await page.evaluate(() => { location.hash = 'overview'; });
        await page.waitForTimeout(800);
        const clim = await page.evaluate(() => ({ on: !document.getElementById('climkpis').classList.contains('hidden'),
          t: document.querySelector('#k-ct .kv').textContent, off: document.getElementById('clim-off').textContent }));
        if (clim.on) { /°C/.test(clim.t) ? ok(`${sname}: climate card shows ${clim.t}`) : fail(`${sname}: climate card has no reading (${clim.t})`); }
        else { /not set up/.test(clim.off) ? ok(`${sname}: climate card says the sensor is not set up`) : fail(`${sname}: climate card is empty`); }
        // calls page: add contacts, emergency numbers must be refused
        await page.evaluate(() => { location.hash = 'calls'; });
        await page.waitForTimeout(800);
        await page.click('#call-add');
        await page.fill('#call-rows .crow:nth-child(1) .cname', 'Security desk');
        await page.fill('#call-rows .crow:nth-child(1) .cnum', 'sip:desk@company.example');
        await page.click('#call-add');
        await page.fill('#call-rows .crow:nth-child(2) .cname', 'Bad');
        await page.fill('#call-rows .crow:nth-child(2) .cnum', '1-1-2');
        await page.click('#call-save');
        await page.waitForTimeout(700);
        const msg = await page.textContent('#call-msg');
        /refused/.test(msg) ? ok(`${sname}: emergency number refused (${msg.slice(0, 60)}...)`) : fail(`${sname}: emergency number NOT refused: ${msg}`);
        const rows = await page.$$eval('#call-rows .crow', (r) => r.length);
        rows === 1 ? ok(`${sname}: only the valid contact was kept`) : fail(`${sname}: ${rows} rows after save`);
        // remove it again so repeated runs start clean
        await page.click('#call-rows .crow [data-a=del]');
        await page.click('#call-save');
        await page.waitForTimeout(500);
      }
      await ctx.close();
    }
  }
  await browser.close();
  console.log(failed ? `\n${failed} problem(s)` : '\nAll checks passed');
  process.exit(failed ? 1 : 0);
})();
