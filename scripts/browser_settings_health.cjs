/* Isolated settings regression. All state lives in a disposable directory. */
const assert = require('assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const {spawn} = require('child_process');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const fixture = String.raw`
import signal, threading
from teacher.server import AppServer
server = AppServer(('127.0.0.1', 0))
signal.signal(signal.SIGTERM, lambda *args: threading.Thread(target=server.shutdown, daemon=True).start())
print('PORT=' + str(server.server_port), flush=True)
try: server.serve_forever()
finally: server.server_close()
`;

(async () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'parliamo-settings-browser-'));
  let server, browser, logs = '';
  try {
    server = spawn('python3', ['-c', fixture], {
      cwd: path.resolve(__dirname, '..'), env: {...process.env, PARLIAMO_DATA: temp, PARLIAMO_LAN: '0'},
    });
    const port = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error('Fixture startup timed out: ' + logs)), 10000);
      server.stdout.on('data', data => {
        logs += data;
        const match = logs.match(/PORT=(\d+)/);
        if (match) { clearTimeout(timeout); resolve(match[1]); }
      });
      server.stderr.on('data', data => { logs += data; });
      server.on('exit', code => { clearTimeout(timeout); reject(Error('Fixture exited ' + code + ': ' + logs)); });
    });
    const base = 'http://127.0.0.1:' + port;
    browser = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_PATH});
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    const errors = [], external = [], writes = [];
    page.on('pageerror', error => errors.push(error.message));
    let health = {online: true, model: 'teacher:local', placement: 'Non chargé', models: [{name: 'teacher:local'}, {name: 'other:local'}], audio: true, whisper: true, busy: false};
    let warmupFails = true, disconnected = false;
    await page.route('**/*', route => {
      const req = route.request(), url = new URL(req.url());
      if (url.origin !== base) { external.push(req.url()); return route.abort(); }
      if (req.method() === 'POST') writes.push(url.pathname);
      if (url.pathname === '/api/health') return disconnected ? route.abort() : route.fulfill({json: health});
      if (url.pathname === '/api/warmup') return route.fulfill(warmupFails
        ? {status: 503, json: {error: 'Teacher is still starting. Try again.'}} : {json: {ok: true}});
      return route.continue();
    });
    await page.goto(base);
    await page.waitForFunction(() => state.health?.online);
    await page.evaluate(() => { state.data.settings.base = 'en'; updateChrome(); });
    await page.locator('.sidebar [data-view="settings"]:visible').click();
    await page.waitForFunction(() => document.querySelector('#status-text').textContent.endsWith('Not loaded'));
    await page.locator('#instructions').fill('Keep this unsaved teaching preference.');
    await page.locator('#level').selectOption('B2');
    await page.locator('#model').selectOption('other:local');
    await page.evaluate(() => { window.originalSettingsForm = document.querySelector('#settings-form'); });

    const assertDraft = async () => {
      assert.equal(await page.locator('#instructions').inputValue(), 'Keep this unsaved teaching preference.');
      assert.equal(await page.locator('#level').inputValue(), 'B2');
      assert.equal(await page.locator('#model').inputValue(), 'other:local');
      assert(await page.evaluate(() => document.querySelector('#settings-form') === window.originalSettingsForm));
    };
    health = {...health, online: false, models: [{name: 'new:local'}]};
    await page.locator('[data-action="diagnostic"]').click();
    await page.waitForFunction(() => document.querySelector('#status-text').textContent === 'Teacher unavailable · Check Preferences');
    await assertDraft();
    assert.equal(await page.locator('#model option[value="new:local"]').count(), 1);

    const warmup = page.locator('[data-action="warmup"]');
    await warmup.click();
    await page.waitForFunction(() => document.querySelector('#toast').textContent.includes('Teacher is still starting'));
    assert.equal(await warmup.isDisabled(), false);
    await assertDraft();

    warmupFails = false;
    health = {...health, online: true, placement: '0 % GPU', vram_mb: 0};
    await warmup.click();
    await page.waitForFunction(() => document.querySelector('#toast').textContent === 'Sofia is ready.');
    await assertDraft();
    assert.equal(await warmup.isDisabled(), false);
    assert.match(await page.locator('#system-status').textContent(), /0 MB/);
    health = {...health, busy: true};
    await page.locator('[data-action="diagnostic"]').click();
    await page.waitForFunction(() => document.querySelector('#status-text').textContent === 'Teacher busy · A reply is in progress');
    await page.evaluate(() => setSupportLocale('fr'));
    await page.waitForFunction(() => document.querySelector('[data-action="warmup"]').textContent === 'Préparer Sofia');

    disconnected = true;
    await page.locator('[data-action="diagnostic"]').click();
    await page.waitForFunction(() => state.health === null);
    assert.equal(await page.locator('#status-dot.ready').count(), 0);
    await assertDraft();
    assert.deepEqual(errors, []);
    assert.deepEqual(external, []);
    assert.deepEqual(writes, ['/api/warmup', '/api/warmup']);
    console.log(JSON.stringify({passed: true, checks: ['unsaved settings retained', 'new models without changed selection', 'warmup retry', 'CPU-only status', 'French and English status', 'disconnection clears readiness'], errors, external}));
  } finally {
    if (browser) await browser.close();
    if (server && server.exitCode === null) {
      server.kill('SIGTERM');
      await new Promise(resolve => server.once('exit', resolve));
    }
    fs.rmSync(temp, {recursive: true, force: true});
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
