/* Isolated phone playback regression: real browser media, local chapters, deterministic teacher. */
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

async function until(check, label) {
  const deadline = Date.now() + 10000;
  while (!check()) {
    if (Date.now() > deadline) throw Error('Timed out: ' + label);
    await new Promise(resolve => setTimeout(resolve, 20));
  }
}

(async () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'parliamo-floating-stories-'));
  let server, browser, logs = '', heldHelp, heldSpeech, heldNarration;
  let holdHelp = false, holdSpeech = false, holdNarration = false, holdSpeechText = '';
  const speech = [], help = [], narration = [], errors = [], external = [];
  const explanation = 'Apprivoiser signifie créer un lien avec quelqu’un. Prenons un exemple plus simple.';
  let helpText = explanation;
  try {
    const microphone = path.join(temp, 'microphone.wav');
    fs.writeFileSync(microphone, wav(3));
    server = spawn('python3', ['-c', fixture], { cwd: path.resolve(__dirname, '..'), env: { ...process.env, PARLIAMO_DATA: temp } });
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
    browser = await chromium.launch({
      headless: true, executablePath: process.env.CHROMIUM_PATH,
      args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--use-file-for-fake-audio-capture=' + microphone]
    });
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, permissions: ['microphone'] });
    page.setDefaultTimeout(10000);
    page.on('pageerror', error => errors.push(error.message));
    await page.addInitScript(() => {
      const NativeAudio = window.Audio;
      window.__audios = []; window.__overlaps = []; window.__holdMicrophone = false;
      window.Audio = function (...args) {
        const audio = new NativeAudio(...args);
        window.__audios.push(audio);
        audio.addEventListener('play', () => {
          if (window.__audios.filter(item => !item.paused && !item.ended).length > 1) window.__overlaps.push('overlap');
        });
        return audio;
      };
      window.Audio.prototype = NativeAudio.prototype;
      const getUserMedia = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      navigator.mediaDevices.getUserMedia = async constraints => {
        if (window.__holdMicrophone) {
          window.__holdMicrophone = false;
          await new Promise(resolve => { window.__releaseMicrophone = resolve; });
        }
        return getUserMedia(constraints);
      };
    });
    const narratorUrl = '/story-audio/' + 'a'.repeat(64) + '.wav';
    const teacherUrl = '/audio/' + 'b'.repeat(64) + '.wav';
    const audio = wav(90);
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin === base) return route.continue();
      external.push(route.request().url()); return route.abort();
    });
    for (const url of [narratorUrl, teacherUrl]) await page.route('**' + url, route => {
      const range = /^bytes=(\d+)-(\d*)$/.exec(route.request().headers().range || '');
      if (!range) return route.fulfill({ contentType: 'audio/wav', headers: { 'Accept-Ranges': 'bytes' }, body: audio });
      const start = Number(range[1]), end = range[2] ? Math.min(Number(range[2]), audio.length - 1) : audio.length - 1;
      return route.fulfill({ status: 206, contentType: 'audio/wav', headers: { 'Accept-Ranges': 'bytes', 'Content-Range': `bytes ${start}-${end}/${audio.length}` }, body: audio.subarray(start, end + 1) });
    });
    const speechReply = route => route.fulfill({ json: { url: teacherUrl } });
    const narrationReply = route => route.fulfill({ json: { url: narratorUrl, narration: 'imported', timing: 'aligned', duration: 90, words: [{ text: 'Quando', index: 0, start: 0, end: 90 }] } });
    const helpReply = route => {
      const data = route.request().postDataJSON();
      return route.fulfill({ json: { text: helpText, language: data.language, heard: data.audio ? 'Peux-tu expliquer cela avec des mots plus simples ?' : '', feedback_kind: 'text' } });
    };
    await page.route('**/api/speech', route => {
      const data = route.request().postDataJSON(); speech.push(data);
      if (holdSpeech || data.text === holdSpeechText) { holdSpeech = false; holdSpeechText = ''; heldSpeech = route; return; }
      return speechReply(route);
    });
    await page.route('**/api/story/speech', route => { narration.push(route.request().postDataJSON()); if (holdNarration) { holdNarration = false; heldNarration = route; return; } return narrationReply(route); });
    await page.route('**/api/story/help', route => { help.push(route.request().postDataJSON()); if (holdHelp) { holdHelp = false; heldHelp = route; return; } return helpReply(route); });

    const dock = page.locator('.story-floating-controls');
    const toggle = page.locator('[data-story="floating-toggle"]');
    const record = page.locator('[data-story="floating-record"]');
    const ask = page.locator('[data-story="floating-ask"]');
    const openQuestion = async () => { if (await page.locator('#story-floating-question').count()) await ask.tap(); await ask.tap(); };
    const playbackState = value => page.waitForFunction(value => document.querySelector('.story-floating-controls')?.dataset.playback === value, value);
    const toggleWithoutJump = async () => {
      const before = await page.evaluate(() => scrollY);
      await toggle.tap(); await page.waitForTimeout(80);
      assert(Math.abs(await page.evaluate(() => scrollY) - before) <= 2, 'Floating play/pause must preserve the page scroll position');
    };
    const screenshot = async name => {
      if (!process.env.STORY_FLOATING_ARTIFACTS) return;
      fs.mkdirSync(process.env.STORY_FLOATING_ARTIFACTS, { recursive: true });
      await page.screenshot({ path: path.join(process.env.STORY_FLOATING_ARTIFACTS, name) });
    };
    const teacherPlaying = () => page.waitForFunction(() => !audioPlayer.element.paused && audioPlayer.element.readyState >= 2);
    const narratorPlaying = () => page.waitForFunction(() => window.__audios.some(item => item.src.includes('/story-audio/') && !item.paused && item.readyState >= 2));
    const narratorState = () => page.evaluate(() => {
      const audio = window.__audios.filter(item => item.src.includes('/story-audio/')).at(-1);
      return audio ? { time: audio.currentTime, paused: audio.paused, count: window.__audios.filter(item => item.src.includes('/story-audio/')).length } : null;
    });
    const visibleDock = async () => {
      // setViewportSize can complete before the app's resize animation frame.
      // Await its actual viewport update, then sample layout and viewport atomically.
      await page.waitForFunction(() => {
        const element = document.querySelector('.story-floating-controls'), viewport = window.visualViewport;
        const height = viewport?.height || innerHeight, inset = Math.max(0, innerHeight - height - (viewport?.offsetTop || 0));
        return element && Math.abs(parseFloat(element.style.getPropertyValue('--story-visible-height')) - height) < .5
          && Math.abs(parseFloat(element.style.getPropertyValue('--story-viewport-inset')) - inset) < .5;
      });
      const metrics = await page.evaluate(() => {
        const element = document.querySelector('.story-floating-controls'), style = element && getComputedStyle(element), viewport = window.visualViewport;
        return { box: element?.getBoundingClientRect().toJSON(), width: innerWidth, height: innerHeight, scroll: document.documentElement.scrollWidth,
          visual: viewport && { width: viewport.width, height: viewport.height, top: viewport.offsetTop, left: viewport.offsetLeft },
          css: style && { visibleHeight: style.getPropertyValue('--story-visible-height'), inset: style.getPropertyValue('--story-viewport-inset'), maxHeight: style.maxHeight, bottom: style.bottom },
          focused: document.activeElement?.id, keyboard: element?.classList.contains('is-keyboard') };
      });
      const { box } = metrics;
      assert(box && box.x >= 0 && box.y >= 0 && box.right <= metrics.width + 1 && box.bottom <= metrics.height + 1, 'Playback controls must remain entirely in the viewport: ' + JSON.stringify(metrics));
      assert(metrics.scroll <= metrics.width, 'The mobile page must not overflow horizontally: ' + JSON.stringify(metrics));
      for (const button of [toggle, record, ask]) {
        const rect = await button.boundingBox();
        assert(rect.width >= 40 && rect.height >= 40, 'Floating controls must remain touch-sized');
      }
      return metrics;
    };
    await page.goto(base); await page.waitForFunction(() => state.data);
    await page.evaluate(async () => { await api('/api/settings', { auto_speak: true, auto_translate: true }); await refresh(); });
    await page.locator('.sidebar [data-view="story"]').click(); await page.locator('.story-passage').waitFor(); await dock.waitFor();
    await visibleDock();

    // Scrolling never separates the controls from the reader. Pause and resume preserve the same recording.
    await toggle.tap(); await narratorPlaying(); await playbackState('narrator-playing');
    await page.evaluate(() => { window.__audios.find(item => item.src.includes('/story-audio/')).currentTime = 7.25; window.scrollTo(0, document.documentElement.scrollHeight); });
    assert(await page.evaluate(() => scrollY > 100), 'This regression must exercise an actually scrolled page');
    await visibleDock(); await toggleWithoutJump(); await playbackState('narrator-paused');
    const narratorPaused = await narratorState();
    assert(narratorPaused.paused && narratorPaused.time >= 7.25);
    await page.waitForTimeout(120); assert.equal((await narratorState()).time, narratorPaused.time);
    await toggleWithoutJump(); await narratorPlaying(); assert.equal(narration.length, 1);
    assert.equal((await narratorState()).count, 1); assert((await narratorState()).time >= narratorPaused.time);

    // The floating question action pauses narration and exposes the typed question without a trip to the page top.
    await openQuestion(); await page.locator('#story-floating-question').fill('Peux-tu expliquer le mot apprivoiser ?');
    await page.locator('[data-story-form="floating-ask"] button').click(); await teacherPlaying(); await playbackState('teacher-playing');
    const questionPause = await narratorState(); assert(questionPause.paused);
    await page.evaluate(() => { audioPlayer.element.currentTime = 4.5; window.scrollTo(0, document.documentElement.scrollHeight); });
    await visibleDock(); const speechBeforePause = speech.length; await toggleWithoutJump(); await playbackState('teacher-paused');
    const teacherPaused = await page.evaluate(() => ({ time: audioPlayer.element.currentTime, paused: audioPlayer.element.paused, src: audioPlayer.element.src }));
    assert(teacherPaused.paused && teacherPaused.time >= 4.5);
    await page.waitForTimeout(120); assert.equal(await page.evaluate(() => audioPlayer.element.currentTime), teacherPaused.time);
    await screenshot('story-floating-question-mobile.png');
    await ask.tap();
    await page.locator('.story-passage').evaluate(element => element.scrollIntoView({ block: 'center' }));
    await screenshot('story-floating-mobile.png');
    await page.setViewportSize({ width: 320, height: 740 }); await visibleDock(); await screenshot('story-floating-320.png');
    await page.setViewportSize({ width: 390, height: 844 });
    await toggleWithoutJump(); await teacherPlaying(); assert.equal(speech.length, speechBeforePause);
    assert.equal(await page.evaluate(() => audioPlayer.element.src), teacherPaused.src);
    assert(await page.evaluate(time => audioPlayer.element.currentTime >= time, teacherPaused.time));
    assert.equal((await narratorState()).time, questionPause.time, 'Resuming the teacher must leave the narrator paused');

    // A microphone interruption is silent before permission/initialization finishes, and refers to the French explanation.
    await page.evaluate(() => { window.__holdMicrophone = true; }); await record.tap();
    await page.waitForFunction(() => !!window.__releaseMicrophone);
    await playbackState('recording');
    assert(await page.evaluate(() => audioPlayer.element.paused), 'Teacher must stop immediately, even while microphone access is pending');
    assert((await narratorState()).paused);
    await page.evaluate(() => { window.__releaseMicrophone(); window.__releaseMicrophone = null; });
    await page.waitForFunction(() => document.querySelector('[data-story="record"]')?.classList.contains('story-recording'));
    await page.waitForTimeout(800); await record.tap(); await teacherPlaying();
    assert(help.at(-1).audio); assert.equal(help.at(-1).action, 'explain');
    assert.deepEqual(help.at(-1).teacher_context, { text: explanation, language: 'fr' });
    assert.equal(help.at(-1).language, 'fr');

    // A typed clarification keeps the spoken context too; a smaller viewport leaves the input above the dock.
    await openQuestion(); await page.setViewportSize({ width: 390, height: 480 });
    await page.locator('#story-floating-question').fill('Puoi spiegarlo in un altro modo?'); await page.locator('#story-floating-question').focus();
    const keyboardMetrics = await visibleDock();
    const questionBox = await page.locator('#story-floating-question').boundingBox(), controlsBox = await dock.boundingBox();
    assert(questionBox.y >= controlsBox.y && questionBox.y + questionBox.height <= controlsBox.y + controlsBox.height, 'Focused question must remain visible within the floating composer');
    await screenshot('story-floating-keyboard-sized-mobile.png');
    if (process.env.STORY_FLOATING_ARTIFACTS) fs.writeFileSync(path.join(process.env.STORY_FLOATING_ARTIFACTS, 'story-floating-keyboard-metrics.json'), JSON.stringify({ ...keyboardMetrics, questionBox }, null, 2));
    await page.locator('[data-story-form="floating-ask"] button').click(); await teacherPlaying();
    assert.deepEqual(help.at(-1).teacher_context, { text: explanation, language: 'fr' });
    await page.setViewportSize({ width: 390, height: 844 });

    // Italian spoken questions are also eligible for clarification without changing the learner's support language.
    await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    await page.locator('[data-story="question-play"]').first().click(); await teacherPlaying();
    const italianQuestion = speech.at(-1).text; assert.equal(speech.at(-1).language, 'it');
    await openQuestion(); await page.locator('#story-floating-question').fill('Que signifie cette question ?');
    await page.locator('[data-story-form="floating-ask"] button').click(); await teacherPlaying();
    assert.deepEqual(help.at(-1).teacher_context, { text: italianQuestion, language: 'it' });

    // One-tap simpler French is a contextual clarification, including when the normal support language is English.
    await page.locator('[data-field="support"]').selectOption('en');
    await page.locator('[data-story="question-play"]').first().click(); await teacherPlaying();
    await page.locator('[data-story="floating-simplify"]').tap(); await teacherPlaying();
    assert.equal(help.at(-1).language, 'fr'); assert.equal(help.at(-1).action, 'explain');
    assert.deepEqual(help.at(-1).teacher_context, { text: italianQuestion, language: 'it' });
    assert.equal(speech.at(-1).language, 'fr');

    // Pause works during teacher synthesis too: completing the old request never causes unrequested playback.
    holdSpeech = true; await page.locator('[data-story="question-play"]').first().click(); await until(() => heldSpeech, 'held teacher speech');
    await playbackState('loading'); await toggle.tap(); await playbackState('teacher-paused'); await speechReply(heldSpeech); heldSpeech = null; await page.waitForTimeout(150);
    assert(await page.evaluate(() => audioPlayer.element.paused), 'Paused pending speech must remain silent when ready');
    await toggle.tap(); await teacherPlaying();

    // A pending narrator request can be paused; explicit resume remains available without overlapping the teacher.
    await page.locator('[data-story="page-next"]').tap();
    await page.locator('.story-passage[data-section-id="c1-s2"]').waitFor();
    holdNarration = true; await toggle.tap(); await until(() => heldNarration, 'held narrator speech');
    await toggle.tap(); await narrationReply(heldNarration); heldNarration = null; await page.waitForTimeout(150);
    assert(await page.evaluate(() => window.__audios.every(item => item.paused || item.ended)));
    await toggle.tap(); await narratorPlaying();

    // Leave while teacher synthesis is pending: the finished request cannot speak in a different page/profile.
    await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    holdSpeech = true; await page.locator('[data-story="question-play"]').first().click(); await until(() => heldSpeech, 'held speech before navigation');
    await page.locator('.sidebar [data-view="learn"]').click(); await speechReply(heldSpeech); heldSpeech = null;
    await page.waitForTimeout(150); assert.equal(await dock.count(), 0);
    assert(await page.evaluate(() => window.__audios.every(item => item.paused || item.ended)));
    await page.locator('.sidebar [data-view="story"]').click(); await dock.waitFor();
    holdHelp = true; await openQuestion(); await page.locator('#story-floating-question').fill('Une question avant de changer de profil.');
    await page.locator('[data-story-form="floating-ask"] button').click(); await until(() => heldHelp, 'held help before profile change');
    const speechBeforeProfile = speech.length;
    await page.evaluate(async () => { const p = await api('/api/profiles', { name: 'Another reader', base: 'en' }); await switchProfile(p.id); });
    await helpReply(heldHelp); heldHelp = null; await page.waitForTimeout(150); assert.equal(speech.length, speechBeforeProfile);
    await page.locator('.sidebar [data-view="story"]').click(); await dock.waitFor();
    assert(await page.evaluate(() => window.__audios.every(item => item.paused || item.ended)));
    await openQuestion(); await page.locator('#story-floating-question').fill('Une question pour mon nouveau profil.');
    await page.locator('[data-story-form="floating-ask"] button').click(); await teacherPlaying();
    assert.equal(help.at(-1).teacher_context, undefined, 'A new profile must not inherit another reader’s explanation');
    await ask.tap();
    for (const [width, height] of [[320, 740], [390, 844], [844, 390]]) {
      await page.setViewportSize({ width, height }); await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight)); await visibleDock();
    }
    // The physical-book lesson uses the same teacher controls, with no manufactured book narration.
    await page.setViewportSize({ width: 390, height: 844 });
    await page.locator('[data-story="book"][data-book="hitchhikers-guide"]').click(); await page.locator('.story-paper-reader').waitFor();
    await page.locator('[data-story="guide-start"]').click(); await teacherPlaying(); await visibleDock();
    await toggle.tap(); assert(await page.evaluate(() => audioPlayer.element.paused)); await toggle.tap(); await teacherPlaying();
    await page.locator('[data-story="guide-stop"]').click(); assert(await page.evaluate(() => audioPlayer.element.paused));

    // At a natural segment boundary, pausing also holds a queued chunk that is still being synthesized.
    const firstSegment = 'Voici la première partie de mon explication. '.repeat(33);
    const secondSegment = 'Voici la deuxième partie, avec un exemple plus simple.';
    helpText = firstSegment + secondSegment; holdSpeechText = secondSegment;
    const beforeQueue = speech.length;
    await openQuestion(); await page.locator('#story-floating-question').fill('Peux-tu donner une explication plus longue ?');
    await page.locator('[data-story-form="floating-ask"] button').click(); await teacherPlaying(); await until(() => heldSpeech, 'held second teacher segment');
    assert.equal(speech.length, beforeQueue + 2, 'The fixture must exercise two queued speech segments');
    await page.evaluate(() => { audioPlayer.element.currentTime = 89.8; });
    await page.waitForFunction(text => audioPlayer.segment?.text === text && audioPlayer.phase === 'preparing', secondSegment);
    await playbackState('loading'); await toggle.tap(); await playbackState('teacher-paused');
    await speechReply(heldSpeech); heldSpeech = null; await page.waitForTimeout(150);
    assert(await page.evaluate(() => audioPlayer.element.paused)); assert.equal(await page.evaluate(() => audioPlayer.element.currentTime), 0);
    assert.equal(await page.evaluate(() => audioPlayer.segment.text), secondSegment);
    await toggle.tap(); await teacherPlaying(); assert.equal(speech.length, beforeQueue + 2, 'Resuming a queued segment must reuse its prepared audio');
    await page.evaluate(() => { audioPlayer.element.currentTime = 5.25; }); await toggle.tap();
    const queuedPause = await page.evaluate(() => audioPlayer.element.currentTime);
    await page.waitForTimeout(100); assert.equal(await page.evaluate(() => audioPlayer.element.currentTime), queuedPause);
    await toggle.tap(); await teacherPlaying(); assert(await page.evaluate(time => audioPlayer.element.currentTime >= time, queuedPause));

    assert.deepEqual(await page.evaluate(() => window.__overlaps), []); assert.deepEqual(errors, []); assert.deepEqual(external, []);
    const report = { passed: true, mobileFloatingControls: true, exactNarratorResume: true, exactTeacherResume: true, immediateMicrophoneInterruption: true, spokenClarificationContext: true, typedClarificationContext: true, italianQuestionContext: true, simplerFrenchShortcut: true, pendingSpeechPause: true, pendingNarrationPause: true, queuedSegmentBoundaryPause: true, stalePlaybackCancelled: true, profileIsolation: true, keyboardSizedViewport: true, bothBooks: true, noAudioOverlap: true, errors };
    if (process.env.STORY_FLOATING_REPORT) { fs.mkdirSync(path.dirname(process.env.STORY_FLOATING_REPORT), { recursive: true }); fs.writeFileSync(process.env.STORY_FLOATING_REPORT, JSON.stringify(report, null, 2)); }
    console.log(JSON.stringify(report));
  } catch (error) {
    if (browser) for (const context of browser.contexts()) for (const page of context.pages()) console.error(await page.evaluate(() => ({ dock: document.querySelector('.story-floating-controls')?.outerHTML, error: document.querySelector('.story-error')?.textContent, audio: window.__audios?.map(item => ({ src: item.src, paused: item.paused, time: item.currentTime })) })).catch(() => null));
    console.error(logs.slice(-1500)); throw error;
  } finally {
    for (const route of [heldHelp, heldSpeech, heldNarration]) if (route) await route.abort().catch(() => {});
    if (browser) await browser.close();
    if (server) { server.kill('SIGTERM'); await new Promise(resolve => { if (server.exitCode !== null) return resolve(); server.once('exit', resolve); setTimeout(() => { if (server.exitCode === null) server.kill('SIGKILL'); resolve(); }, 5000).unref(); }); }
    fs.rmSync(temp, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); process.exit(1); });
