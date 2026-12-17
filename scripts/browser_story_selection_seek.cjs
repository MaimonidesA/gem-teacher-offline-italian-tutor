/* Isolated selected-text playback: real HTTP audio/range serving, browser seeking and local chapters. */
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
  for (let i = 0; i < 16000 * seconds; i++) buffer.writeInt16LE(Math.round(6000 * Math.sin(i * Math.PI * 880 / 16000)), 44 + i * 2);
  return buffer;
}

(async () => {
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'parliamo-selection-seek-'));
  let server, browser, logs = '', timing = 'aligned';
  const errors = [], external = [], narrationRequests = [], mediaResponses = [];
  try {
    const narratorUrl = '/story-audio/' + 'a'.repeat(64) + '.wav';
    const teacherUrl = '/audio/' + 'b'.repeat(64) + '.wav';
    const audio = wav(90);
    for (const [directory, url] of [['story/audio', narratorUrl], ['speech', teacherUrl]]) {
      fs.mkdirSync(path.join(temporary, directory), { recursive: true });
      fs.writeFileSync(path.join(temporary, directory, path.basename(url)), audio);
    }
    server = spawn('python3', ['-c', fixture], { cwd: path.resolve(__dirname, '..'), env: { ...process.env, PARLIAMO_DATA: temporary } });
    const base = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error(logs || 'Fixture startup timed out')), 10000);
      server.stdout.on('data', chunk => {
        logs += chunk;
        const url = logs.match(/http:\/\/127\.0\.0\.1:\d+/);
        if (url) { clearTimeout(timeout); resolve(url[0]); }
      });
      server.stderr.on('data', chunk => { logs += chunk; });
      server.once('exit', code => { clearTimeout(timeout); reject(Error('Fixture exited ' + code + ': ' + logs)); });
    });
    browser = await chromium.launch({ headless: true, executablePath: process.env.CHROMIUM_PATH });
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
    page.setDefaultTimeout(10000);
    page.on('pageerror', error => errors.push(error.message));
    page.on('response', response => {
      const pathname = new URL(response.url()).pathname;
      if (![narratorUrl, teacherUrl].includes(pathname)) return;
      const headers = response.headers();
      mediaResponses.push({ pathname, status: response.status(), range: response.request().headers().range,
        acceptsRanges: headers['accept-ranges'], contentRange: headers['content-range'] });
    });
    await page.addInitScript(() => {
      const NativeAudio = window.Audio;
      window.__audios = []; window.__playStarts = []; window.__overlaps = [];
      window.Audio = function (...args) {
        const audio = new NativeAudio(...args);
        window.__audios.push(audio);
        audio.addEventListener('play', () => {
          window.__playStarts.push({ src: audio.src, time: audio.currentTime });
          if (window.__audios.filter(item => !item.paused && !item.ended).length > 1) window.__overlaps.push('overlap');
        });
        return audio;
      };
      window.Audio.prototype = NativeAudio.prototype;
    });
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin === base) return route.continue();
      external.push(route.request().url()); return route.abort();
    });
    // Both audio routes must implement real byte ranges; an intercepted WAV would hide server seek bugs.
    for (const url of [narratorUrl, teacherUrl]) {
      const response = await page.request.get(base + url, { headers: { Range: 'bytes=44-59' } });
      assert.equal(response.status(), 206);
      assert.equal(response.headers()['accept-ranges'], 'bytes');
      assert.equal(response.headers()['content-range'], `bytes 44-59/${audio.length}`);
      assert.deepEqual(await response.body(), audio.subarray(44, 60));
    }
    await page.route('**/api/speech', route => route.fulfill({ json: { url: teacherUrl } }));
    await page.route('**/api/story/speech', async route => {
      const request = route.request().postDataJSON(); narrationRequests.push(request);
      const words = await page.locator('.story-word').evaluateAll(nodes => nodes.map(node => ({ text: node.textContent, index: Number(node.dataset.word), start: Number(node.dataset.word) + 2, end: Number(node.dataset.word) + 2.9 })));
      return route.fulfill({ json: { url: narratorUrl, narration: 'imported', timing: timing === 'sparse' ? 'aligned' : timing, duration: 90, playback_rate: request.slow ? 0.75 : 1, words: timing === 'sparse' ? words.filter(word => word.index !== 6) : timing === 'aligned' ? words : [] } });
    });
    const selectWords = async (start, end = start, offset = 0) => {
      await page.locator(`[data-word="${start}"]`).scrollIntoViewIfNeeded();
      const text = await page.evaluate(({ start, end, offset }) => {
        const first = document.querySelector(`[data-word="${start}"]`).firstChild;
        const last = document.querySelector(`[data-word="${end}"]`).firstChild;
        const range = document.createRange(); range.setStart(first, offset); range.setEnd(last, last.length);
        getSelection().removeAllRanges(); getSelection().addRange(range); return range.toString();
      }, { start, end, offset });
      await page.waitForFunction(text => document.querySelector('.story-selection blockquote')?.textContent === text, text);
      await page.locator('.story-selection-toolbar:not([hidden])').waitFor();
      return text;
    };
    const narratorState = () => page.evaluate(() => {
      const item = window.__audios.filter(audio => audio.src.includes('/story-audio/')).at(-1);
      return item ? { time: item.currentTime, paused: item.paused, rate: item.playbackRate, count: window.__audios.length, playingStarts: window.__playStarts.filter(event => event.src.includes('/story-audio/')) } : null;
    });
    const playingAt = async (expected, rate = 1) => {
      await page.waitForFunction(({ expected, rate }) => {
        const audio = window.__audios.filter(item => item.src.includes('/story-audio/')).at(-1);
        return audio && !audio.paused && audio.readyState >= 2 && audio.playbackRate === rate && audio.currentTime >= expected && audio.currentTime < expected + 1.5;
      }, { expected, rate });
      const current = await narratorState();
      assert(current.time >= expected && current.time < expected + 1.5, 'Playback must begin at the selected word’s media time');
      return current;
    };
    const readSelection = async () => { await page.locator('[data-story="selection-toolbar-read"]').tap(); };
    const paused = () => page.waitForFunction(() => window.__audios.filter(item => item.src.includes('/story-audio/')).at(-1)?.paused);
    await page.goto(base); await page.waitForFunction(() => state.data);
    await page.evaluate(async () => { await api('/api/settings', { auto_speak: true, auto_translate: true }); await refresh(); });
    await page.locator('.sidebar [data-view="story"]').click(); await page.locator('.story-passage').waitFor();

    // Selecting within a word seeks its start before the very first play event.
    await selectWords(5, 5, 1); await readSelection();
    const initial = await playingAt(7);
    assert.equal(narrationRequests.length, 1);
    assert(initial.playingStarts[0].time >= 7 && initial.playingStarts[0].time < 7.2, 'The first play must not briefly start at zero');
    const initialAudioCount = initial.count;
    await page.evaluate(() => { window.__firstNarrator = window.__audios.find(item => item.src.includes('/story-audio/')); });

    // Both paused and actively playing audio are reused for word and sentence selection.
    await page.locator('[data-story="floating-toggle"]').tap(); await paused();
    await selectWords(11, 14); await readSelection();
    assert.equal((await playingAt(13)).count, initialAudioCount);
    await selectWords(2); await readSelection();
    assert.equal((await playingAt(4)).count, initialAudioCount);
    assert.equal(narrationRequests.length, 1);
    assert(await page.evaluate(() => window.__firstNarrator === window.__audios.filter(item => item.src.includes('/story-audio/')).at(-1)));

    // Seeking from a teacher explanation stops the teacher and uses the same book recording.
    await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    await page.locator('[data-story="question-play"]').first().click();
    await page.waitForFunction(() => audioPlayer.active && !audioPlayer.element.paused && audioPlayer.element.readyState >= 2);
    await selectWords(7); await readSelection(); await playingAt(9);
    assert.equal(await page.evaluate(() => audioPlayer.active), false);
    assert.equal(await page.evaluate(() => audioPlayer.element.paused), true);
    assert.equal(narrationRequests.length, 1);

    // Imported slow playback changes rate, not the timestamp in the original WAV.
    await page.locator('[data-field="slow"]').check();
    await selectWords(9, 12); await readSelection(); await playingAt(11, 0.75);
    assert.equal(narrationRequests.at(-1).slow, true);
    assert.equal(narrationRequests.length, 2);

    // Selection editing is protected; a deliberate tap on surrounding content clears it.
    await page.locator('[data-story="floating-toggle"]').tap(); await paused();
    const selected = await selectWords(3, 5);
    await page.locator('[data-story="selection-toolbar-ask"]').tap();
    const editor = page.locator('#story-selection-question');
    await editor.fill('Pourquoi cette expression ?'); await editor.tap();
    assert.equal(await page.locator('.story-selection blockquote').textContent(), selected);
    assert.equal(await editor.inputValue(), 'Pourquoi cette expression ?');
    assert(await page.locator('.story-selection-toolbar').isVisible());
    await page.locator('.story-reader-heading h2').tap();
    await page.waitForFunction(() => !document.querySelector('.story-selection'));
    assert.equal(await page.locator('.story-selection-toolbar:not([hidden])').count(), 0);
    assert.equal(await page.evaluate(() => CSS.highlights?.has('story-selection') || false), false);
    assert.equal(await page.evaluate(() => getSelection().toString()), '');

    // Translation in both languages and the other selection actions fit beside selected text on the narrowest supported phone.
    await page.setViewportSize({ width: 320, height: 740 }); await selectWords(4);
    const toolbar = page.locator('.story-selection-toolbar');
    assert.equal(await toolbar.locator('button').count(), 6);
    const rect = await toolbar.boundingBox();
    assert(rect.x >= 0 && rect.x + rect.width <= 320 && rect.y >= 0 && rect.y + rect.height <= 740, 'All selection actions must fit inside the phone viewport');
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    for (const button of await toolbar.locator('button').all()) {
      const box = await button.boundingBox(); assert(box.width >= 36 && box.height >= 36, 'Selection actions must remain touch sized');
    }
    if (process.env.STORY_SEEK_SCREENSHOT) {
      fs.mkdirSync(path.dirname(process.env.STORY_SEEK_SCREENSHOT), { recursive: true });
      await page.screenshot({ path: process.env.STORY_SEEK_SCREENSHOT });
    }
    // The popup can fall above or below the selection, depending on the phone.
    // Tap a different word that the learner can actually see.
    const outsideWord = await page.evaluate(() => [...document.querySelectorAll('.story-word')].find(word => {
      if (Math.abs(Number(word.dataset.word) - 4) < 3) return false;
      const rect = word.getBoundingClientRect();
      return document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2) === word;
    })?.dataset.word);
    assert(outsideWord, 'Some of the surrounding passage should remain visible');
    await page.locator(`[data-word="${outsideWord}"]`).tap();
    await page.waitForFunction(() => !document.querySelector('.story-selection'));

    // Deterministic Chrome case: touch events can retain an unchanged native
    // range. Preserve an inside/handle tap, but dismiss a short outside tap.
    const unchangedSelection = await selectWords(4);
    const retainedTap = async kind => page.evaluate(kind => {
      const selection = getSelection(), range = selection.getRangeAt(0), bounds = [...range.getClientRects()].filter(rect => rect.width && rect.height);
      let target = document.querySelector('[data-word="4"]'), x, y;
      if (kind === 'inside') { x = (bounds[0].left + bounds[0].right) / 2; y = (bounds[0].top + bounds[0].bottom) / 2; }
      else if (kind === 'handle') { x = bounds.at(-1).right; y = bounds.at(-1).bottom + 10; }
      else { target = document.querySelector('[data-word="17"]'); const r = target.getBoundingClientRect(); x = r.left + r.width / 2; y = r.top + r.height / 2; }
      const options = { bubbles: true, pointerId: 81, pointerType: 'touch', clientX: x, clientY: y, button: 0 };
      target.dispatchEvent(new PointerEvent('pointerdown', options));
      target.dispatchEvent(new PointerEvent('pointerup', options));
      return selection.toString();
    }, kind);
    assert.equal(await retainedTap('inside'), unchangedSelection);
    await page.waitForTimeout(150); assert.equal(await page.locator('.story-selection blockquote').textContent(), unchangedSelection);
    assert.equal(await retainedTap('handle'), unchangedSelection);
    await page.waitForTimeout(150); assert.equal(await page.locator('.story-selection blockquote').textContent(), unchangedSelection);
    assert.equal(await retainedTap('outside'), unchangedSelection, 'Synthetic touch preserves the native range until the application dismisses it');
    await page.waitForFunction(() => !document.querySelector('.story-selection'));
    assert.equal(await page.evaluate(() => getSelection().toString()), '');

    // Missing a single word uses the nearest aligned point and discloses the approximation.
    timing = 'sparse';
    await page.locator('[data-story="chapter"][data-number="3"]').click(); await page.locator('.story-passage').waitFor();
    await selectWords(6); await readSelection();
    await page.waitForFunction(() => {
      const audio = window.__audios.filter(item => item.src.includes('/story-audio/')).at(-1);
      return audio && !audio.paused && (audio.currentTime >= 7 && audio.currentTime < 7.8 || audio.currentTime >= 9 && audio.currentTime < 9.8);
    });
    assert.match(await page.locator('.story-audio-status').textContent(), /plus proche|nearest/i);

    // A media backend that silently clamps a seek to zero must never read the wrong words aloud.
    await page.locator('[data-story="floating-toggle"]').tap(); await paused();
    const beforeClamped = await page.evaluate(() => {
      const audio = window.__audios.filter(item => item.src.includes('/story-audio/')).at(-1);
      const native = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'currentTime');
      Object.defineProperty(audio, 'currentTime', { configurable: true, get() { return native.get.call(this); }, set() { native.set.call(this, 0); } });
      window.__clampedNarrator = audio;
      return window.__playStarts.length;
    });
    await selectWords(8); await readSelection();
    await page.waitForFunction(() => /impossible|could not seek/i.test(document.querySelector('.story-audio-status')?.textContent || ''));
    await page.waitForTimeout(100);
    assert.equal(await page.evaluate(() => window.__playStarts.length), beforeClamped, 'A failed seek must never start narration from zero');
    assert(await page.evaluate(() => window.__clampedNarrator.paused && window.__clampedNarrator.currentTime === 0));
    await page.evaluate(() => { delete window.__clampedNarrator.currentTime; });
    await readSelection(); await playingAt(10, 0.75);

    // Untimed recordings cannot honestly seek to a word. Loading one must remain silent.
    timing = 'unavailable';
    await page.locator('[data-story="chapter"][data-number="2"]').click(); await page.locator('.story-passage').waitFor();
    const beforeUntimed = await page.evaluate(() => window.__playStarts.length);
    await selectWords(6); await readSelection();
    await page.waitForFunction(() => /synchron|timing|repér|align|mot/i.test(document.querySelector('.story-audio-status')?.textContent || document.querySelector('.story-error')?.textContent || ''));
    await page.waitForTimeout(150);
    assert.equal(await page.evaluate(() => window.__playStarts.length), beforeUntimed, 'Unavailable timings must never fall back to playback from zero');
    assert(await page.evaluate(() => window.__audios.every(item => item.paused)));
    for (const url of [narratorUrl, teacherUrl]) assert(mediaResponses.some(response => response.pathname === url), 'The browser must consume audio from the actual local HTTP server');
    for (const response of mediaResponses) {
      assert.equal(response.acceptsRanges, 'bytes');
      if (response.range) {
        assert.equal(response.status, 206, 'A browser Range request must receive partial audio, not an entire-file 200 response');
        assert.match(response.contentRange, /^bytes \d+-\d+\/\d+$/);
      }
    }
    assert.deepEqual(await page.evaluate(() => window.__overlaps), []);
    assert.deepEqual(errors, []); assert.deepEqual(external, []);
    console.log(JSON.stringify({ passed: true, realAudioHTTP: true, audioRangeResponses: mediaResponses.filter(response => response.range && response.status === 206).length, initialSeekBeforePlay: true, partialWordAndSentence: true, reusedPausedAndPlayingNarrator: true, teacherStopped: true, slowMediaTimeline: true, outsideAndPassageTapsDismiss: true, retainedNativeRangeDismissal: true, insideTextAndHandlesRetained: true, editorRetainsQuote: true, touchActionsAt320: true, nearestWordDisclosed: true, clampedSeekStaysSilent: true, failedSeekCanRetry: true, untimedStaysSilent: true, noAudioOverlap: true, errors }));
  } catch (error) {
    if (browser) for (const context of browser.contexts()) for (const page of context.pages()) console.error(await page.evaluate(() => ({ selection: document.querySelector('.story-selection')?.textContent, audio: document.querySelector('.story-audio-status')?.textContent, error: document.querySelector('.story-error')?.textContent, playback: window.__playStarts })).catch(() => null));
    console.error(logs.slice(-1500)); throw error;
  } finally {
    if (browser) await browser.close();
    if (server) { server.kill('SIGTERM'); await new Promise(resolve => { if (server.exitCode !== null) return resolve(); server.once('exit', resolve); setTimeout(() => { if (server.exitCode === null) server.kill('SIGKILL'); resolve(); }, 5000).unref(); }); }
    fs.rmSync(temporary, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); process.exit(1); });
