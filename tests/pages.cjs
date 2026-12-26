// Every page in a real browser, with a stand-in for the model and a small book: node tests/pages.cjs [name]
// PLAYWRIGHT_MODULE and CHROMIUM_PATH say where these are, unless Playwright is installed in the usual way.
'use strict';
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const {spawn} = require('node:child_process');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE ?? 'playwright');

const WEB = path.join(__dirname, '../web');
const DESK = {width: 1280, height: 860}, PHONE = {width: 390, height: 780};
const text = (page, what) => page.locator(what).first().innerText();

/** Waits until something is true on the page. Unlike Playwright's own function, it also waits for promises. */
async function until(page, fn, value) {
  for (const end = Date.now() + 10000; !await page.evaluate(fn, value);) {
    if (Date.now() > end) throw new Error(`This never became true: ${fn}`);
    await page.waitForTimeout(50);
  }
}

/** The teacher's home page of a new learner. */
async function home(page, base) {
  await page.goto(base);
  await page.waitForSelector('.rail, .meet');
  await page.evaluate(async () => {
    const {post, choose} = await import('/api.js');
    await choose((await post('profile', {name: 'Anna', base: 'fr'})).id);
  });
  await page.reload();
  await page.click('.meet .main');
  await page.waitForSelector('main.home');
}

async function shelf(page, base) {
  await page.goto(base + 'reader/');
  await page.click('.learn');
  await page.waitForSelector('.shelf .book');
}

/** The word on which the light stands, or nothing. */
const lit = page => page.evaluate(() => {
  const glow = document.querySelector('.glow');
  if (!glow || glow.hidden) return '';
  const {left, top, width, height} = glow.getBoundingClientRect(), range = document.caretRangeFromPoint(left + width / 2, top + height / 2);
  const all = range?.startContainer.data ?? '', at = range?.startOffset ?? 0;
  return all.slice(0, at).match(/\S*$/)[0] + all.slice(at).match(/^\S*/)[0];
});

const CHECKS = {
  async 'every word of the pages exists in three languages'() {
    const files = ['', 'reader/'].flatMap(folder => fs.readdirSync(path.join(WEB, folder)).filter(name => /\.js$/.test(name) && name !== 'qrcodegen.js')
      .map(name => fs.readFileSync(path.join(WEB, folder, name), 'utf8'))).join('\n');
    const known = new Map([...files.matchAll(/^ {2}(\w+): (\[(?:'|").*\]),?$/gm)].map(([, name, words]) => [name, Function('return ' + words)()]));
    for (const [name, words] of known) assert.ok(words.length === 3 && words.every(Boolean), `${name}: ${words}`);
    const wanted = new Set([...files.matchAll(/\bt\('(\w+)'[,)]/g)].map(([, name]) => name));
    assert.deepEqual([...wanted].filter(name => !known.has(name)), []);
    assert.ok(wanted.size > 100 && known.size >= wanted.size);
  },

  async 'the first visit is French, another language takes a click'(page, {base}) {
    await page.goto(base);
    await page.waitForSelector('.meet');
    assert.match(await text(page, '.meet'), /J’apprends|apprendre/);
    await page.click('.meet .choice button:has-text("English")');
    await until(page, () => document.documentElement.lang === 'en' && /learn/i.test(document.querySelector('.meet').textContent));
    await page.click('.meet .choice button:has-text("Italiano")');
    await until(page, () => document.documentElement.lang === 'it' && !/learn/i.test(document.querySelector('.meet').textContent));
    await page.click('.meet .main');
    await page.waitForSelector('main.home');
    const seen = {};
    for (const [code, places] of [['EN', []], ['IT', []], ['FR', []]]) {
      await page.click(`.rail .choice button:has-text("${code}")`);
      await until(page, code => document.documentElement.lang === code, code.toLowerCase());
      for (const [place, name] of [['', 'home'], ['coffee', 'coffee'], ['words', 'notebook'], ['progress', 'progress']]) {
        await page.evaluate(place => { location.hash = '#/' + place; }, place);
        await until(page, name => document.querySelector('main')?.className === name, name);
        places.push(await text(page, 'main'));
      }
      seen[code] = places;
    }
    for (const i of [0, 1, 2, 3]) assert.equal(new Set(Object.values(seen).map(places => places[i])).size, 3, `page ${i} is the same in two languages`);
  },

  async 'a lesson: a mistake, its correction, the recap and the cards'(page, {base}) {
    await home(page, base);
    await page.click('.topic >> nth=0');
    await page.waitForSelector('.theirs[id]:not([id=""])');
    await page.fill('.row input', 'Io chiamo Anna.');
    await page.keyboard.press('Enter');
    await page.waitForSelector('.correction');
    assert.equal(await text(page, '.correction .sentence'), 'Mi chiamo Anna.');
    assert.deepEqual(await page.locator('.correction .word.new').allInnerTexts(), ['Mi']);
    await page.click('.said .sentence >> nth=-1');
    await page.click('.tools button:has-text("Traduire")');
    await until(page, () => document.querySelector('.meaning')?.textContent === 'Bonjour.');
    await page.click('.plan button.quiet');
    await page.waitForSelector('.recap:not(.writing)');
    assert.match(await text(page, '.recap'), /Bravo !/);
    await page.click('.recap .main');
    await page.click('.sheet .main');                       // turn the card
    assert.ok(await text(page, '.sheet .back'));
    await page.keyboard.press('Escape');
    await page.waitForSelector('.sheet', {state: 'detached'});
  },

  async 'talking: the page hears the end of the sentence by itself'(page, {base}) {
    await home(page, base);
    await page.goto(base + '#/coffee');
    await page.click('.ideas button >> nth=0');
    await page.waitForSelector('.theirs[id]:not([id=""])');
    await page.click('.mic');
    await page.waitForSelector('.mine .right');
    assert.equal(await text(page, '.mine .words'), 'Mi chiamo Anna.');
    await page.waitForSelector('.theirs >> nth=1');
    await page.waitForSelector('.mic[data-state=listening]');        // hands-free: the microphone opens again
    await page.click('.round[aria-pressed=true] >> nth=0');
    await page.click('.mic');
  },

  async 'the notebook'(page, {base}) {
    await home(page, base);
    await page.goto(base + '#/words');
    await page.fill('.notebook .ask input', 'la pioggia');
    await page.keyboard.press('Enter');
    await page.waitForSelector('.words .entry:has-text("la pioggia")');
    assert.match(await text(page, '.words li:has-text("la pioggia")'), /Bonjour\./);
    await page.click('.notebook .head .main');
    await page.click('.sheet .main');
    await page.click('.sheet .main');
    await page.waitForSelector('.words .entry:has-text("la pioggia")');
  },

  async 'settings and learners'(page, {base}) {
    await home(page, base);
    await page.click('.tools-row button:last-child');
    await page.click('.settings button:has-text("Sombre")');
    await until(page, () => document.documentElement.dataset.theme === 'dark');
    await page.click('.settings .teachers button:has-text("Serena")');
    await page.click('.settings summary');
    await page.waitForSelector('.settings select.field >> nth=1');
    await page.keyboard.press('Escape');
    await page.click('.tools-row button:nth-child(2)');
    await page.fill('.sheet input', 'Anna');
    await page.click('.sheet .ask .main');
    await page.waitForSelector('.meet');
    await page.goto(base + 'phone.html');
    await page.waitForSelector('.phone-page h1');
  },

  async 'a book: the light follows the voice into the next chapter'(page, {base}) {
    await shelf(page, base);
    await page.click('.book[href="#/book/sea"]');
    await page.click('.chapters a >> nth=0');
    await page.click('.dock .play');
    const words = new Set();
    await until(page, async () => (await import('/reader/player.js')).now.state === 'playing');
    for (let i = 0; i < 40 && !words.has('calmo.'); i++) { words.add(await lit(page)); await page.waitForTimeout(200); }
    words.delete('');
    const all = 'Anna guarda la pioggia. «Andiamo al mare?» chiede a suo fratello. Il mare è calmo.'.split(' ');
    assert.deepEqual([...words].filter(word => !all.includes(word)), []);
    assert.ok(words.size > 9, `the light was only seen on ${[...words].join(' ')}`);
    assert.equal(await page.evaluate(() => location.hash), '#/read/sea/2');
    await page.click('.dock .play');
    await until(page, async () => (await import('/reader/player.js')).now.state === 'paused');
  },

  async 'help with a word of a book'(page, {base}) {
    await shelf(page, base);
    await page.goto(base + 'reader/#/read/sea/1');
    await page.dblclick('.text p >> nth=0', {position: {x: 20, y: 14}});
    await page.click('.selection button:has-text("Gemma")');
    const frame = page.frameLocator('iframe.asking');
    await frame.locator('.theirs .sentence').first().waitFor();
    assert.equal(await frame.locator('blockquote p').innerText(), 'Anna');
    await frame.locator('.helps button').last().click();
    await frame.locator('.notice, [role=status]').first().waitFor({state: 'attached'});
  },

  async 'the reader’s own EPUB'(page, {base, epub}) {
    await shelf(page, base);
    const [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.click('.book.add')]);
    await chooser.setFiles(epub);
    await page.waitForSelector('.details h1:has-text("Il gatto")');
    assert.deepEqual(await page.locator('.chapters a span').allInnerTexts(), ['Mattina', 'Sera']);
    await page.click('.chapters a >> nth=1');
    await page.waitForSelector('.text p:has-text("Il gatto esce di casa.")');
    await page.goBack();
    await page.click('.details > button.quiet');
    await page.waitForSelector('.shelf .book');
    assert.equal(await page.locator('.book[href^="#/book/local-"]').count(), 0);
  },

  async 'another device keeps the book for the way'(page, {away, context, problems}) {
    await shelf(page, away);
    await page.goto(away + 'reader/#/read/sea/1');
    await page.click('.dock .play');
    await until(page, async () => (await import('/reader/player.js')).now.state === 'playing');
    await page.evaluate(() => navigator.serviceWorker.ready);
    await until(page, async () => (await (await caches.open('parliamo')).keys()).length >= 3);
    await page.reload();                                    // now the worker is in charge
    await page.waitForSelector('.text p');
    await context.setOffline(true);
    await page.goto('about:blank');
    await page.goto(away + 'reader/#/read/sea/2');
    await page.waitForSelector('.text p:has-text("Anna ride.")');
    await page.click('.dock .play');
    await until(page, async () => (await import('/reader/player.js')).now.state === 'playing');
    assert.ok(problems.splice(0).every(problem => /net::ERR_/.test(problem)));      // it looks for new books and finds no network
  },
};

(async () => {
  const teacher = spawn('python3', ['-W', 'ignore', path.join(__dirname, 'support.py')], {stdio: ['pipe', 'pipe', 'inherit']});
  const {port, speech, epub} = JSON.parse(await new Promise((done, fail) => { teacher.stdout.once('data', done); teacher.once('exit', () => fail(new Error('no teacher'))); }));
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ['--autoplay-policy=no-user-gesture-required', '--use-fake-ui-for-media-stream',
    '--use-fake-device-for-media-stream', `--use-file-for-fake-audio-capture=${speech}%noloop`]});
  const checks = Object.entries(CHECKS).filter(([name]) => name.includes(process.argv[2] ?? ''));
  let failed = 0;
  for (const [name, check] of checks) {
    const context = await browser.newContext({viewport: /book|EPUB|device/.test(name) ? PHONE : DESK, locale: 'fr-FR'}), page = await context.newPage(), problems = [];
    page.setDefaultTimeout(10000);
    page.on('pageerror', error => problems.push(error.message));
    page.on('console', message => message.type() === 'error' && problems.push(message.text()));
    try {
      await check(page, {base: `http://127.0.0.1:${port}/`, away: `http://parliamo.localhost:${port}/`, epub, context, problems});
      assert.deepEqual(problems, [], 'errors on the page');
      console.log('ok     ' + name);
    } catch (error) {
      failed++;
      console.log(`FAILED ${name}\n${error.message}\n${problems.join('\n')}`);
      if (process.env.PICTURES) await page.screenshot({path: path.join(process.env.PICTURES, `failed-${failed}.png`)});
    }
    await context.close();
  }
  await browser.close();
  teacher.stdin.end();
  console.log(failed ? `${failed} of ${checks.length} failed` : `all ${checks.length} are fine`);
  process.exitCode = failed ? 1 : 0;
})();
