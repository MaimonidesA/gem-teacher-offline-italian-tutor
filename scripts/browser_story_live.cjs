/* Mobile reader with an isolated database, a fake Chromium mic and the real AudioWorklet. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const fixture = String.raw`
import math, struct, wave
from teacher import config, engine, speech
from teacher.server import AppServer
speech.transcribe = lambda *a, **k: (config.DATA/'heard.txt').read_text(encoding='utf-8')
engine.model_info = lambda *a, **k: {'capabilities': []}
engine.inventory = lambda: []
engine.query = lambda *a, **k: {'models': []}
server = AppServer(('127.0.0.1', 0))
def wav(file, samples):
    file.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(file), 'wb') as audio:
        audio.setparams((1, 2, 16000, 0, 'NONE', ''))
        audio.writeframes(samples)
# Leave silence after the tone so the reader has to detect the end of each reply.
tone = b''.join(struct.pack('<h', int(6000*math.sin(i*math.pi*880/16000))) for i in range(16000))
wav(config.DATA/'mic.wav', tone + bytes(3*32000))
wav(config.DATA/'story/audio'/('a'*64+'.wav'), bytes(30*32000))
wav(config.DATA/'speech'/('b'*64+'.wav'), bytes(30*32000))
print('http://127.0.0.1:'+str(server.server_port), flush=True)
server.serve_forever()
`;

(async () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'parliamo-live-'));
  const server = spawn('python3', ['-c', fixture], {
    cwd: path.resolve(__dirname, '..'), env: { ...process.env, PARLIAMO_DATA: temp }
  });
  let browser, page, logs = '';
  server.stderr.on('data', chunk => { logs += chunk; });
  try {
    const [url] = await once(server.stdout, 'data', { signal: AbortSignal.timeout(10000) });
    const base = url.toString().trim();
    browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, args: [
      '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
      '--use-file-for-fake-audio-capture=' + path.join(temp, 'mic.wav')
    ] });
    page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, permissions: ['microphone'] });
    page.setDefaultTimeout(10000);
    const errors = [], help = [], speech = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.addInitScript(() => {
      const Audio = window.Audio, get = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      window.streams = [];
      window.overlap = false;
      window.Audio = function (...args) {
        const audio = new Audio(...args);
        if (String(args[0]).startsWith('/story-audio/')) window.narrator = audio;
        audio.addEventListener('play', () => { if (streams.some(stream => stream.active)) window.overlap = true; });
        return audio;
      };
      window.Audio.prototype = Audio.prototype;
      navigator.mediaDevices.getUserMedia = async options => {
        if (!audioPlayer.element.paused || window.narrator?.paused === false || streams.some(stream => stream.active)) window.overlap = true;
        const stream = await get(options);
        if (window.silentMic) stream.getAudioTracks().forEach(track => { track.enabled = false; });
        streams.push(stream);
        if (window.delayMic) await new Promise(resolve => { window.releaseMic = resolve; });
        return stream;
      };
    });
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin === base) return route.continue();
      errors.push(route.request().url());
      return route.abort();
    });
    await page.route('**/api/story/speech', route => route.fulfill({ json: {
      url: '/story-audio/' + 'a'.repeat(64) + '.wav', narration: 'imported', duration: 30
    } }));
    await page.route('**/api/speech', route => {
      speech.push(route.request().postDataJSON());
      return route.fulfill({ json: { url: '/audio/' + 'b'.repeat(64) + '.wav' } });
    });
    await page.route('**/api/story/help', route => {
      const data = route.request().postDataJSON();
      help.push(data);
      return route.fulfill({ json: { text: data.action === 'translate' ? 'When' : 'Très bien.', language: data.language } });
    });
    let receive;
    await page.route('**/api/story/live', route => {
      if (receive) return receive(route);
      errors.push('Unexpected microphone submission');
      return route.abort();
    });
    const live = page.locator('[data-field="live"]');
    const continuous = page.locator('[data-field="auto-continue"]');
    const play = page.locator('[data-story="floating-toggle"]');
    const passage = page.locator('.story-passage');
    const speaking = () => page.waitForFunction(() => audioPlayer.phase === 'playing' && !audioPlayer.element.paused);
    const finishPrompt = () => page.evaluate(() => { audioPlayer.element.currentTime = audioPlayer.element.duration - .1; });
    // Let each player emit a genuine ended event, keeping the test independent of the clip length.
    const endPage = async id => {
      await page.waitForFunction(id => document.querySelector('.story-passage')?.dataset.sectionId === id &&
        window.narrator?.readyState >= 2 && !narrator.paused, id);
      await page.evaluate(() => { narrator.currentTime = narrator.duration - .1; });
    };
    const listen = async (id, question) => {
      await speaking();
      const uploaded = new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(Error('No spoken reply for ' + id)), 10000);
        receive = route => { clearTimeout(timer); receive = null; resolve(route); };
      });
      await finishPrompt();
      const route = await uploaded;
      const data = route.request().postDataJSON(), wav = Buffer.from(data.audio, 'base64');
      assert.deepEqual([data.book_id, data.chapter, data.section_id, data.question_id], ['little-prince', 1, id, question]);
      assert.equal(wav.toString('ascii', 0, 4), 'RIFF');
      assert.equal(wav.readUInt32LE(24), 16000);
      assert(wav.length > 6400 && wav.subarray(44).some(sample => sample));
      assert(await page.evaluate(() => streams.every(stream => !stream.active)), 'Release the microphone before sending');
      return route;
    };
    const say = async (id, text, question) => {
      const route = await listen(id, question);
      fs.writeFileSync(path.join(temp, 'heard.txt'), text);
      // Only recognition is stubbed. Exercise the local WAV validation and command grammar.
      const response = await route.fetch();
      assert.equal(response.status(), 200, await response.text());
      await route.fulfill({ response });
    };
    const first = 'c1-s1', second = 'c1-s2';
    await page.goto(base);
    await page.waitForFunction(() => state.data);
    await page.locator('.sidebar [data-view="story"]').tap();
    await passage.waitFor();
    assert(!await live.isChecked());
    await live.check();
    await continuous.check();
    await play.tap();
    await endPage(first);
    await page.locator('.story-passage[data-section-id="c1-s2"]').waitFor();
    assert.equal(speech.length, 0, 'Continuous reading skips the teacher');
    await continuous.uncheck();
    await endPage(second);
    await speaking();
    await play.tap();
    await page.locator('[data-story="page-previous"]').tap();
    await page.locator('.story-passage[data-section-id="c1-s1"]').waitFor();
    assert.equal(await page.evaluate(() => streams.length), 0, 'An interrupted prompt must not open the microphone');

    await play.tap();
    await endPage(first);
    await say(first, 'Continua');
    await endPage(second);
    await say(second, 'Page précédente');
    await endPage(first);
    await say(first, 'Translate quando into English');
    await speaking();
    assert.equal(speech.at(-1).language, 'en');
    assert.equal(help.length, 1, 'Page turns should not be sent to the teacher for evaluation');
    assert.deepEqual([help[0].action, help[0].selected_text, help[0].language], ['translate', 'Quando', 'en']);
    assert.equal(help[0].text, undefined);
    assert.equal(await page.locator('.story-word.is-discussed').first().textContent(), 'Quando');
    assert.match(await page.locator('.story-live-reply').innerText(), /When/);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    await say(first, 'What does “continue” mean?');
    await speaking();
    assert.equal(await passage.getAttribute('data-section-id'), first);
    assert.equal(help[1].action, 'explain');
    assert.deepEqual(help[1].teacher_context, { text: 'When', language: 'en' });
    await say(first, 'Les questions');
    const card = page.locator('.story-question:visible');
    const question = await card.getAttribute('data-question-card'), answer = 'Il bambino ha visto un disegno.';
    await say(first, answer, question);
    await speaking();
    assert.deepEqual([help[2].action, help[2].question_id, help[2].text], ['answer', question, answer]);
    assert.equal(help[2].audio, undefined, 'Use the transcript without sending audio twice');
    assert.equal(await card.locator('textarea').inputValue(), answer);
    await say(first, 'Question suivante');
    await speaking();
    const secondQuestion = await card.getAttribute('data-question-card');
    assert.notEqual(secondQuestion, question);
    await say(first, 'Traduis la question en anglais', secondQuestion);
    await speaking();
    assert.deepEqual([help[3].action, help[3].question_id, help[3].language], ['translate', secondQuestion, 'en']);
    assert.equal(await card.locator('textarea').inputValue(), '', 'An explanation must leave the exercise open');

    // A reply arriving after opt-out cannot resume playback or change the bookmark.
    const late = await listen(first, secondQuestion);
    await live.uncheck();
    await late.fulfill({ json: { action: 'next', text: 'Next page' } });
    await page.waitForTimeout(150);
    assert.equal(await passage.getAttribute('data-section-id'), first);
    await live.check();
    await card.locator('[data-story="question-play"]').tap();
    const unknown = await listen(first, secondQuestion);
    await unknown.fulfill({ json: { action: 'page-next', text: 'untrusted', url: 'https://example.invalid/' } });
    await page.locator('[data-story="floating-cancel"]').waitFor({ state: 'hidden' });
    assert.equal(await passage.getAttribute('data-section-id'), first);
    assert.equal(help.length, 4);
    // Cancel while permission is pending and verify late access is immediately released.
    await page.evaluate(() => { window.delayMic = true; });
    await card.locator('[data-story="question-play"]').tap();
    await speaking();
    await finishPrompt();
    await page.waitForFunction(() => !!window.releaseMic);
    await page.locator('[data-story="floating-cancel"]').tap();
    await page.evaluate(() => { window.delayMic = false; window.releaseMic(); });
    await page.waitForFunction(() => streams.every(stream => !stream.active));
    // Silence releases the mic without uploading, looping or changing an answer.
    await page.evaluate(() => { window.silentMic = true; });
    await card.locator('[data-story="question-play"]').tap();
    await speaking();
    await finishPrompt();
    await page.locator('[data-story="floating-record"].story-recording:not(:disabled)').waitFor();
    await page.waitForFunction(() => streams.every(stream => !stream.active), null, { timeout: 15000 });
    assert.equal(await card.locator('textarea').inputValue(), '');
    assert.equal(await passage.getAttribute('data-section-id'), first);
    await page.evaluate(() => { window.silentMic = false; });
    // A background tab should release its microphone without submitting a partial answer.
    await card.locator('[data-story="question-play"]').tap();
    await speaking();
    await finishPrompt();
    await page.locator('[data-story="floating-record"].story-recording:not(:disabled)').waitFor();
    await page.evaluate(() => {
      Object.defineProperty(document, 'hidden', { value: true });
      Object.defineProperty(document, 'visibilityState', { value: 'hidden' });
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await page.waitForFunction(() => streams.every(stream => !stream.active));
    assert.equal(await page.evaluate(() => window.overlap), false);
    await page.reload();
    await page.waitForFunction(() => state.data);
    await page.locator('.sidebar [data-view="story"]').tap();
    assert(!await live.isChecked(), 'Microphone opt-in must not persist across reloads');
    assert.deepEqual(errors, []);
    console.log('Story live mode passed with mobile audio, automatic listening, page turns, translation, exercise and cancellation.');
  } catch (error) {
    console.error(await page?.locator('.story-floating-controls').innerText({ timeout: 500 }).catch(() => 'No reader controls'));
    console.error(logs.slice(-1000));
    throw error;
  } finally {
    if (browser) await browser.close();
    if (server.exitCode === null && server.kill()) await once(server, 'exit');
    fs.rmSync(temp, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
