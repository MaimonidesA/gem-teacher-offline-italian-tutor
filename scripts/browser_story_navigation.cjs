/* Real-database phone navigation: section/chapter boundaries, safe saves and audio cancellation. */
const assert = require('assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn } = require('child_process');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const fixture = String.raw`
import signal,threading
from teacher import engine
from teacher.server import AppServer
engine.model_info=lambda *a,**k:{'capabilities':[]}
engine.inventory=lambda:[]
engine.query=lambda *a,**k:{'models':[]}
server=AppServer(('127.0.0.1',0))
def stop(*args): threading.Thread(target=server.shutdown,daemon=True).start()
signal.signal(signal.SIGTERM,stop)
print('http://127.0.0.1:'+str(server.server_port),flush=True)
try: server.serve_forever()
finally: server.server_close()
`;

function wav(seconds) {
  const buffer = Buffer.alloc(44 + 32000 * seconds);
  buffer.write('RIFF'); buffer.writeUInt32LE(buffer.length - 8, 4); buffer.write('WAVEfmt ', 8);
  buffer.writeUInt32LE(16, 16); buffer.writeUInt16LE(1, 20); buffer.writeUInt16LE(1, 22);
  buffer.writeUInt32LE(16000, 24); buffer.writeUInt32LE(32000, 28); buffer.writeUInt16LE(2, 32);
  buffer.writeUInt16LE(16, 34); buffer.write('data', 36); buffer.writeUInt32LE(buffer.length - 44, 40);
  return buffer;
}
async function until(check, label) {
  const deadline = Date.now() + 10000;
  while (!await check()) {
    if (Date.now() > deadline) throw Error('Timed out waiting for ' + label);
    await new Promise(resolve => setTimeout(resolve, 20));
  }
}

(async () => {
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'parliamo-story-navigation-'));
  let server, browser, logs = '', heldProgress, heldNarration, heldSpeech;
  let holdProgress = false, failProgress = false, holdNarration = false, holdSpeech = false;
  const errors = [], external = [], saves = [], narrationRequests = [], speechRequests = [];
  try {
    const narratorUrl = '/story-audio/' + 'a'.repeat(64) + '.wav';
    const teacherUrl = '/audio/' + 'b'.repeat(64) + '.wav';
    for (const [directory, url] of [['story/audio', narratorUrl], ['speech', teacherUrl]]) {
      fs.mkdirSync(path.join(temporary, directory), { recursive: true });
      fs.writeFileSync(path.join(temporary, directory, path.basename(url)), wav(90));
    }
    server = spawn('python3', ['-c', fixture], { cwd: path.resolve(__dirname, '..'), env: { ...process.env, PARLIAMO_DATA: temporary } });
    const base = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error(logs || 'Fixture startup timed out')), 10000);
      server.stdout.on('data', chunk => { logs += chunk; const url = logs.match(/http:\/\/127\.0\.0\.1:\d+/); if (url) { clearTimeout(timeout); resolve(url[0]); } });
      server.stderr.on('data', chunk => { logs += chunk; });
      server.once('exit', code => { clearTimeout(timeout); reject(Error('Fixture exited ' + code + ': ' + logs)); });
    });
    browser = await chromium.launch({ headless: true, executablePath: process.env.CHROMIUM_PATH });
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
    page.setDefaultTimeout(10000); page.on('pageerror', error => errors.push(error.message));
    await page.addInitScript(() => {
      const Native = window.Audio; window.__audios = []; window.__plays = [];
      window.Audio = function (...args) { const audio = new Native(...args); window.__audios.push(audio); audio.addEventListener('play', () => window.__plays.push(audio.src)); return audio; };
      window.Audio.prototype = Native.prototype;
    });
    await page.route('**/*', route => { if (new URL(route.request().url()).origin === base) return route.continue(); external.push(route.request().url()); return route.abort(); });
    await page.route('**/api/story/progress', route => {
      saves.push(route.request().postDataJSON());
      if (holdProgress) { holdProgress = false; heldProgress = route; return; }
      if (failProgress) { failProgress = false; return route.fulfill({ status: 503, json: { error: 'Temporary save failure' } }); }
      return route.continue();
    });
    const narrationReply = route => route.fulfill({ json: { url: narratorUrl, narration: 'imported', timing: 'aligned', duration: 90, words: [{ text: 'Quando', index: 0, start: 0, end: 90 }] } });
    const speechReply = route => route.fulfill({ json: { url: teacherUrl } });
    await page.route('**/api/story/speech', route => { narrationRequests.push(route.request().postDataJSON()); if (holdNarration) { holdNarration = false; heldNarration = route; return; } return narrationReply(route); });
    await page.route('**/api/speech', route => { speechRequests.push(route.request().postDataJSON()); if (holdSpeech) { holdSpeech = false; heldSpeech = route; return; } return speechReply(route); });
    const floating = page.locator('.story-page-navigation[data-nav-location="floating"]');
    const next = floating.locator('[data-story="page-next"]');
    const previous = floating.locator('[data-story="page-previous"]');
    const readChapter = (book, number) => page.evaluate(({ book, number }) => api(`/api/story/chapter?book_id=${book}&number=${number}`), { book, number });
    const chapterNumber = () => page.locator('.story-chapter[aria-current="page"]').getAttribute('data-number').then(Number);
    const atSection = async (chapter, index) => {
      const section = chapter.sections[index];
      const selector = chapter.mode === 'paper' ? `[data-question-card="${section.questions[0].id}"]` : `.story-passage[data-section-id="${section.id}"]`;
      await page.waitForFunction(({ number, selector }) => document.querySelector('.story-chapter[aria-current="page"]')?.dataset.number === String(number) && !!document.querySelector(selector), { number: chapter.number, selector });
      await floating.waitFor();
      assert.equal(await page.locator('.story-page-navigation').count(), 1, 'Only the floating dock should have page navigation');
      assert.equal(await page.locator('[data-story="page-previous"], [data-story="page-next"]').count(), 2);
      assert.equal(await page.locator('[data-story="previous"], [data-story="next"], [data-story="play"], [data-story="ask-teacher"], [data-story="ask-record"], [data-story-form="ask"]').count(), 0, 'Duplicate inline controls must stay removed');
    };
    const bookmark = (book, chapter, index) => until(async () => (await readChapter(book, chapter.number)).progress.section_id === chapter.sections[index].id, 'saved destination bookmark');
    const allPaused = () => page.evaluate(() => window.__audios.every(audio => audio.paused || audio.ended));
    const layout = async () => {
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      const viewport = page.viewportSize(), dock = await page.locator('.story-floating-controls').boundingBox();
      assert(dock.x >= 0 && dock.x + dock.width <= viewport.width + 1 && dock.y >= 0 && dock.y + dock.height <= viewport.height + 1);
      for (const button of [next, previous]) { const rect = await button.boundingBox(); assert(rect.width >= 40 && rect.height >= 40, 'Navigation must remain touch sized'); }
    };
    await page.goto(base); await page.waitForFunction(() => state.data);
    await page.evaluate(async () => { await api('/api/settings', { auto_speak: true }); await refresh(); });
    await page.locator('.sidebar [data-view="story"]').click(); await floating.waitFor();
    const catalog = await page.evaluate(() => api('/api/story'));
    const first = await readChapter('little-prince', 1), second = await readChapter('little-prince', 2);
    assert(first.sections.length >= 2); await atSection(first, 0);
    assert.match(await floating.locator('.story-page-position').textContent(), /1\s*\/\s*\d+/);
    assert.match(await floating.locator('.story-page-position').textContent(), /chapitre\s*1|chapter\s*1/i);
    assert(await previous.isDisabled());

    // Saving a draft is a prerequisite to leaving; navigation is not a completion action.
    const firstQuestion = first.sections[0].questions[0].id, answer = 'La mia risposta rimane nel capitolo giusto.';
    await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    await page.locator(`[data-question-card="${firstQuestion}"] textarea`).fill(answer);
    holdProgress = true; await next.tap(); await until(() => heldProgress, 'held draft save');
    await atSection(first, 0); assert.equal(heldProgress.request().postDataJSON().answers[firstQuestion].answer, answer);
    assert(await next.isDisabled(), 'A pending navigation must not skip several pages');
    assert.equal(await floating.getAttribute('aria-busy'), 'true');
    for (const action of ['floating-toggle', 'floating-record', 'floating-ask', 'record', 'guide-start']) {
      assert(await page.locator(`[data-story="${action}"]`).isDisabled(), 'Old-page audio controls must remain disabled while navigation saves');
    }
    await heldProgress.continue(); heldProgress = null; await atSection(first, 1); await bookmark('little-prince', first, 1);
    const savedFirst = await readChapter('little-prince', 1);
    assert.equal(savedFirst.progress.answers[firstQuestion].answer, answer); assert.equal(savedFirst.progress.completed, false); assert.deepEqual(savedFirst.progress.completed_sections, []);
    assert.match(await floating.locator('.story-page-position').textContent(), /2\s*\//);

    // A failed save keeps the page and draft intact; a deliberate retry succeeds.
    const secondQuestion = first.sections[1].questions[0].id, secondAnswer = 'Un’altra risposta da conservare.';
    await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    await page.locator(`[data-question-card="${secondQuestion}"] textarea`).fill(secondAnswer);
    failProgress = true; await previous.tap(); await page.locator('.story-error').first().waitFor(); await atSection(first, 1);
    assert.equal(await page.locator(`[data-question-card="${secondQuestion}"] textarea`).inputValue(), secondAnswer);
    assert.match(await floating.locator('.story-page-unavailable').textContent(), /non enregistr|not saved/i);
    await previous.tap(); await atSection(first, 0); await bookmark('little-prince', first, 0);
    assert.equal((await readChapter('little-prince', 1)).progress.answers[secondQuestion].answer, secondAnswer);

    // First/last section boundaries move naturally between adjacent chapters in both directions.
    for (let index = 1; index < first.sections.length; index++) { await next.tap(); await atSection(first, index); }
    await next.tap(); await atSection(second, 0); await bookmark('little-prince', second, 0);
    await previous.tap(); await atSection(first, first.sections.length - 1); await bookmark('little-prince', first, first.sections.length - 1);
    assert.equal((await readChapter('little-prince', 1)).progress.completed, false);
    await next.tap(); await atSection(second, 0);

    // Narration stops immediately while navigation waits for a save; late narration/teacher requests stay silent.
    await page.locator('[data-story="floating-toggle"]').tap();
    await page.waitForFunction(() => window.__audios.some(audio => audio.src.includes('/story-audio/') && !audio.paused));
    holdProgress = true; await previous.tap(); await until(() => heldProgress, 'save after narrator interruption');
    assert(await allPaused());
    assert(await page.evaluate(() => window.__audios.every(audio => !audio.src.includes('/story-audio/'))),
      'A manual turn releases the old recording before the bookmark finishes saving');
    await heldProgress.continue(); heldProgress = null; await atSection(first, first.sections.length - 1);
    holdNarration = true; await page.locator('[data-story="floating-toggle"]').tap(); await until(() => heldNarration, 'pending narrator');
    await next.tap(); await atSection(second, 0); const playsBeforeLateNarration = await page.evaluate(() => window.__plays.length);
    await narrationReply(heldNarration); heldNarration = null; await page.waitForTimeout(120);
    assert.equal(await page.evaluate(() => window.__plays.length), playsBeforeLateNarration); assert(await allPaused());
    await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    holdSpeech = true; await page.locator('[data-story="question-play"]').first().click(); await until(() => heldSpeech, 'pending teacher');
    await previous.tap(); await atSection(first, first.sections.length - 1); const playsBeforeLateTeacher = await page.evaluate(() => window.__plays.length);
    await speechReply(heldSpeech); heldSpeech = null; await page.waitForTimeout(120);
    assert.equal(await page.evaluate(() => window.__plays.length), playsBeforeLateTeacher); assert(await allPaused());

    // The last digital page disables forward navigation rather than wrapping around the book.
    const lastNumber = Math.max(...catalog.books.find(book => book.id === 'little-prince').chapters.map(chapter => chapter.number));
    const last = await readChapter('little-prince', lastNumber);
    await page.locator(`[data-story="chapter"][data-number="${lastNumber}"]`).click(); await atSection(last, 0);
    for (let index = 1; index < last.sections.length; index++) { await next.tap(); await atSection(last, index); }
    assert(await next.isDisabled());
    assert.equal((await readChapter('little-prince', lastNumber)).progress.completed, false);

    // The single page bar fits on a narrow phone and stays visible at either end of the page.
    for (const [width, height] of [[320, 740], [390, 844]]) {
      await page.setViewportSize({ width, height });
      await page.waitForFunction(() => Math.abs(parseFloat(document.querySelector('.story-floating-controls').style.getPropertyValue('--story-visible-height')) - window.visualViewport.height) < .5);
      for (const end of [false, true]) {
        await page.evaluate(end => window.scrollTo(0, end ? document.documentElement.scrollHeight : 0), end);
        await layout();
        const rect = await floating.boundingBox();
        assert(rect.x >= 0 && rect.x + rect.width <= width + 1 && rect.y >= 0 && rect.y + rect.height <= height + 1);
        assert.match(await floating.locator('.story-page-position').textContent(), /chapitre|chapter/i);
      }
      if (process.env.STORY_NAVIGATION_ARTIFACTS) { fs.mkdirSync(process.env.STORY_NAVIGATION_ARTIFACTS, { recursive: true }); await page.screenshot({ path: path.join(process.env.STORY_NAVIGATION_ARTIFACTS, `story-navigation-${width}.png`) }); }
    }

    // Paper chapters use the same controls and preserve unsaved notes and answers before moving.
    await page.locator('[data-story="book"][data-book="hitchhikers-guide"]').click(); await page.locator('.story-paper-reader').waitFor();
    const paperFirst = await readChapter('hitchhikers-guide', 1), paperSecond = await readChapter('hitchhikers-guide', 2);
    await atSection(paperFirst, 0); assert(await previous.isDisabled());
    const paperQuestion = paperFirst.sections[0].questions[0].id, notes = 'Parole da ricordare: viaggio, domanda, sorpresa.';
    await page.locator(`#story-notes`).fill(notes); await page.locator(`[data-question-card="${paperQuestion}"] textarea`).fill('Una risposta dal mio libro italiano.');
    await next.tap(); await atSection(paperSecond, 0);
    const savedPaper = await readChapter('hitchhikers-guide', 1);
    assert.equal(savedPaper.progress.notes, notes); assert.equal(savedPaper.progress.answers[paperQuestion].answer, 'Una risposta dal mio libro italiano.');
    assert.equal(savedPaper.progress.completed, false); assert.deepEqual(savedPaper.progress.completed_sections, []);
    await previous.tap(); await atSection(paperFirst, 0); assert.equal(await page.locator('#story-notes').inputValue(), notes);
    await page.locator('[data-story="guide-start"]').click(); await page.waitForFunction(() => audioPlayer.active && !audioPlayer.element.paused);
    await next.tap(); await atSection(paperSecond, 0); assert(await allPaused()); assert.equal(await page.locator('.story-guide').getAttribute('data-guide-stage'), 'idle');
    const paperLastNumber = Math.max(...catalog.books.find(book => book.id === 'hitchhikers-guide').chapters.map(chapter => chapter.number));
    await page.locator(`[data-story="chapter"][data-number="${paperLastNumber}"]`).click(); await atSection(await readChapter('hitchhikers-guide', paperLastNumber), 0);
    assert(await next.isDisabled());
    assert.equal(await chapterNumber(), paperLastNumber); await layout();
    assert.deepEqual(errors, []); assert.deepEqual(external, []);
    console.log(JSON.stringify({ passed: true, realDatabase: true, singleFloatingNavigation: true, chapterAndPagePosition: true, crossChapterBothDirections: true, bookBoundaries: true, savedAnswersBeforeLeaving: true, failedSaveStaysAndRetries: true, destinationBookmark: true, paperNotesAndAnswers: true, narrationStopsImmediately: true, lateAudioCancelled: true, guideStopsOnNavigation: true, noAutomaticCompletion: true, mobile320And390: true, errors }));
  } catch (error) {
    if (browser) for (const context of browser.contexts()) for (const page of context.pages()) console.error(await page.evaluate(() => ({ navigation: [...document.querySelectorAll('.story-page-navigation')].map(element => element.outerHTML), error: document.querySelector('.story-error')?.textContent, chapter: document.querySelector('.story-chapter[aria-current="page"]')?.dataset.number, questions: [...document.querySelectorAll('[data-question-card]')].map(element => element.dataset.questionCard) })).catch(() => null));
    console.error(logs.slice(-1500)); throw error;
  } finally {
    for (const route of [heldProgress, heldNarration, heldSpeech]) if (route) await route.abort().catch(() => {});
    if (browser) await browser.close();
    if (server) { server.kill('SIGTERM'); await new Promise(resolve => { if (server.exitCode !== null) return resolve(); server.once('exit', resolve); setTimeout(() => { if (server.exitCode === null) server.kill('SIGKILL'); resolve(); }, 5000).unref(); }); }
    fs.rmSync(temporary, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); process.exit(1); });
