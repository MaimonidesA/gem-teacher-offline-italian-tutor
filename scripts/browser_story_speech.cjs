/* Mixed-language Story Time speech: real speech API, synthetic WAVs and isolated saved feedback. */
const assert = require('assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn } = require('child_process');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const fixture = String.raw`
import hashlib,json,signal,threading
from teacher import config,engine
from teacher.server import AppServer
engine.model_info=lambda *a,**k:{'capabilities':[]}
engine.inventory=lambda:[]
def query(endpoint,*args,**kwargs):
    if endpoint=='/api/chat': raise AssertionError('The browser must not request another model pass to split speech.')
    return {'models':[]}
engine.query=query
server=AppServer(('127.0.0.1',0))
lock=threading.Lock()
def synthesize(text,language,*args,**kwargs):
    with lock:
        with (config.DATA/'synthesis.jsonl').open('a') as output: output.write(json.dumps({'text':text,'language':language})+'\n')
    digest=hashlib.sha256((language+'\0'+text).encode()).hexdigest()
    output=config.DATA/'speech'/(digest+'.wav')
    output.write_bytes((config.DATA/'fixture.wav').read_bytes())
    return output
server.speech.synthesize=synthesize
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
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'parliamo-story-speech-'));
  let server, browser, logs = '', heldSpeech, holdText = '';
  const errors = [], external = [], helpCalls = [], speechCalls = [];
  const french = [
    { text: 'Cette expression parle de ce que l’on voit.', language: 'fr' },
    { text: 'Ho visto una stella.', language: 'it' },
    { text: 'Cela signifie : j’ai vu une étoile.', language: 'fr' }
  ];
  const english = [
    { text: 'This expression describes what you saw.', language: 'en' },
    { text: 'Ho visto una stella.', language: 'it' },
    { text: 'It means: I saw a star.', language: 'en' }
  ];
  const mixed = [english[0], french[1], french[2]];
  const responseFor = (segments, language = segments[0].language) => ({
    text: segments.map((segment, index) => index === 1 ? `**${segment.text}**` : segment.text).join('\n\n'),
    language, speech_segments: segments.map((segment, index) => ({ ...segment, text: segment.text + (index < segments.length - 1 ? '\n\n' : '') })), heard: '', feedback_kind: 'text'
  });
  let response = responseFor(french);
  try {
    fs.writeFileSync(path.join(temporary, 'fixture.wav'), wav(6));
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
      const Native = window.Audio; window.__audios = []; window.__plays = []; window.__overlaps = []; window.__injected = false;
      window.Audio = function (...args) {
        const audio = new Native(...args); window.__audios.push(audio);
        audio.addEventListener('play', () => {
          window.__plays.push({ text: audioPlayer.segment?.text, language: audioPlayer.segment?.language });
          if (window.__audios.filter(item => !item.paused && !item.ended).length > 1) window.__overlaps.push('overlap');
        });
        return audio;
      };
      window.Audio.prototype = Native.prototype;
    });
    await page.route('**/*', route => { if (new URL(route.request().url()).origin === base) return route.continue(); external.push(route.request().url()); return route.abort(); });
    await page.route('**/api/story/help', route => { helpCalls.push(route.request().postDataJSON()); return route.fulfill({ json: response }); });
    await page.route('**/api/speech', route => {
      const data = route.request().postDataJSON(); speechCalls.push(data);
      if (data.text === holdText) { holdText = ''; heldSpeech = route; return; }
      return route.continue();
    });
    const syntheses = () => fs.existsSync(path.join(temporary, 'synthesis.jsonl')) ? fs.readFileSync(path.join(temporary, 'synthesis.jsonl'), 'utf8').trim().split('\n').filter(Boolean).map(line => JSON.parse(line)) : [];
    const selectWord = async () => {
      await page.locator('.story-word').first().evaluate(element => element.scrollIntoView({ block: 'center', behavior: 'instant' }));
      await page.evaluate(() => { document.activeElement?.blur(); const range = document.createRange(); range.selectNodeContents(document.querySelector('.story-word')); getSelection().removeAllRanges(); getSelection().addRange(range); });
      await page.locator('.story-selection-toolbar:not([hidden])').waitFor();
    };
    const playing = segment => page.waitForFunction(segment => audioPlayer.segment?.text === segment.text && audioPlayer.segment?.language === segment.language && audioPlayer.phase === 'playing' && !audioPlayer.element.paused && audioPlayer.element.readyState >= 2 && Number.isFinite(audioPlayer.element.duration), segment);
    const finishSegment = () => page.evaluate(() => { audioPlayer.element.currentTime = audioPlayer.element.duration - 0.02; });
    const finishSequence = async segments => { for (const segment of segments) { await playing(segment); await finishSegment(); } await page.waitForFunction(() => !audioPlayer.active); };
    const assertRequests = (start, segments) => {
      assert.deepEqual(speechCalls.slice(start).map(({ text, language }) => ({ text, language })), segments);
      assert(speechCalls.slice(start).every(item => !item.text.includes('*')), 'Segmented speech requests must use their clean spoken text');
    };
    const explain = async segments => {
      response = responseFor(segments); const before = speechCalls.length, helps = helpCalls.length, plays = await page.evaluate(() => window.__plays.length);
      await selectWord(); await page.locator('[data-story="selection-toolbar-explain"]').tap();
      await until(() => speechCalls.length === before + segments.length, 'all language segments');
      await finishSequence(segments); assertRequests(before, segments); assert.equal(helpCalls.length, helps + 1);
      assert.deepEqual(await page.evaluate(start => window.__plays.slice(start), plays), segments);
      return page.locator('[data-selection-action="explain"] .story-feedback');
    };
    await page.goto(base); await page.waitForFunction(() => state.data);
    await page.evaluate(async () => { await api('/api/settings', { auto_speak: true, auto_translate: true }); await refresh(); });
    await page.locator('.sidebar [data-view="story"]').click(); await page.locator('.story-passage').waitFor();

    // Italian quotations use an Italian voice inside French or English explanations, in original order.
    let feedback = await explain(french);
    assert.equal(await feedback.locator('strong').textContent(), french[1].text);
    assert(!(await feedback.textContent()).includes('**'));
    const replayStart = speechCalls.length, replayHelps = helpCalls.length;
    await feedback.locator('[data-story="feedback-play"]').click(); await finishSequence(french); assertRequests(replayStart, french); assert.equal(helpCalls.length, replayHelps);
    await page.locator('[data-field="support"]').selectOption('en'); feedback = await explain(english); assert.equal(helpCalls.at(-1).language, 'en');
    await explain(mixed);

    // Long language segments split at word/sentence boundaries without dropping or cutting a word.
    const longText = 'Voici un exemple complet pour apprendre ensemble. '.repeat(45).trim();
    response = responseFor([{ text: longText, language: 'fr' }]); const longStart = speechCalls.length;
    await selectWord(); await page.locator('[data-story="selection-toolbar-explain"]').tap();
    await until(() => speechCalls.slice(longStart).map(segment => segment.text).join(' ') === longText, 'complete long speech chunks');
    const chunks = speechCalls.slice(longStart).map(({ text, language }) => ({ text, language }));
    assert(chunks.length > 1 && chunks.every(segment => segment.text.length <= 1500 && segment.language === 'fr'));
    await finishSequence(chunks);

    // Rendering emphasis never makes model-supplied HTML executable.
    response = { ...responseFor([french[0]], 'fr'), text: '**Une explication** avec *un exemple*. <img src="/not-a-real-image" onerror="window.__injected=true">' };
    await selectWord(); await page.locator('[data-story="selection-toolbar-explain"]').tap(); await finishSequence([french[0]]);
    feedback = page.locator('[data-selection-action="explain"] .story-feedback');
    assert.equal(await feedback.locator('strong').textContent(), 'Une explication'); assert.equal(await feedback.locator('em').textContent(), 'un exemple');
    assert.equal(await feedback.locator('img').count(), 0); assert.equal(await page.evaluate(() => window.__injected), false);

    // Legacy flat feedback remains playable; the actual speech API removes formatting before synthesis.
    response = { text: 'Voici **une explication** avec *un exemple*.', language: 'fr', heard: '', feedback_kind: 'text' };
    await selectWord(); await page.locator('[data-story="selection-toolbar-explain"]').tap();
    await page.waitForFunction(() => audioPlayer.active && !audioPlayer.element.paused && audioPlayer.element.readyState >= 2);
    await finishSegment(); await page.waitForFunction(() => !audioPlayer.active);
    assert.deepEqual(syntheses().at(-1), { text: 'Voici une explication avec un exemple.', language: 'fr' });
    assert(!(await page.locator('[data-selection-action="explain"] .story-feedback').textContent()).includes('*'));

    // Per-language feedback survives the real progress API, reload and explicit replay without another model call.
    await page.locator('[data-story="selection-clear"]').click(); await page.locator('[data-field="support"]').selectOption('fr');
    await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    const question = page.locator('.story-question').first(), questionId = await question.getAttribute('data-question-card');
    response = responseFor(french); await question.locator('textarea').fill('La mia risposta usa un esempio italiano.');
    const answerStart = speechCalls.length; await question.locator('form button').click(); await finishSequence(french); assertRequests(answerStart, french);
    await until(async () => {
      const chapter = await page.evaluate(() => api('/api/story/chapter?book_id=little-prince&number=1'));
      return JSON.stringify(chapter.progress.answers[questionId]?.speech_segments) === JSON.stringify(responseFor(french).speech_segments);
    }, 'saved multilingual feedback');
    const beforeReload = helpCalls.length;
    await page.reload(); await page.waitForFunction(() => state.data); await page.locator('.sidebar [data-view="story"]').click();
    await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    await page.locator(`[data-result="answer:${questionId}"]`).waitFor(); const savedReplay = speechCalls.length;
    await page.locator(`[data-result="answer:${questionId}"]`).click(); await finishSequence(french); assertRequests(savedReplay, french); assert.equal(helpCalls.length, beforeReload);

    // The guide replays feedback segments before its own support-language instruction.
    await page.locator('[data-story="guide-start"]').click(); await page.locator('[data-story="guide-question"]').click();
    await page.locator('[data-guide-stage="question"]').waitFor(); await page.evaluate(() => audioPlayer.stop());
    response = responseFor(english, 'en'); const guidedQuestion = page.locator('.story-question.is-guided');
    await guidedQuestion.locator('textarea').fill('Un’altra risposta in italiano.'); await guidedQuestion.locator('form button').click();
    await page.locator('[data-guide-stage="feedback"]').waitFor(); await finishSequence(english);
    const guideReplayStart = speechCalls.length, guideHelpCount = helpCalls.length;
    await page.locator('[data-story="guide-replay"]').click(); await until(() => speechCalls.length >= guideReplayStart + 4, 'guide multilingual replay and instruction');
    assert.deepEqual(speechCalls.slice(guideReplayStart, guideReplayStart + 3).map(({ text, language }) => ({ text, language })), english);
    assert.equal(speechCalls[guideReplayStart + 3].language, 'fr'); assert.equal(helpCalls.length, guideHelpCount);
    await page.locator('[data-story="guide-stop"]').click(); assert(await page.evaluate(() => window.__audios.every(item => item.paused || item.ended)));

    // Pausing while the next Italian segment loads never starts it on arrival; navigation cancels the rest.
    response = responseFor(french); holdText = french[1].text; await selectWord(); await page.locator('[data-story="selection-toolbar-explain"]').tap();
    await until(() => heldSpeech, 'held Italian speech'); await playing(french[0]); await finishSegment();
    await page.waitForFunction(text => audioPlayer.segment?.text === text && audioPlayer.phase === 'preparing', french[1].text);
    await page.locator('[data-story="floating-toggle"]').tap(); await heldSpeech.continue(); heldSpeech = null;
    await page.waitForFunction(() => audioPlayer.audio && audioPlayer.paused && audioPlayer.element.readyState >= 2);
    assert.equal(await page.evaluate(() => audioPlayer.element.paused), true);
    await page.locator('[data-story="floating-toggle"]').tap(); await playing(french[1]);
    const beforeNavigation = await page.evaluate(() => window.__plays.length);
    await page.locator('.story-page-navigation[data-nav-location="floating"] [data-story="page-next"]').tap();
    await page.waitForFunction(() => document.querySelector('.story-page-navigation')?.getAttribute('aria-busy') === 'false'); await page.waitForTimeout(120);
    assert.equal(await page.evaluate(() => window.__plays.length), beforeNavigation); assert(await page.evaluate(() => window.__audios.every(item => item.paused || item.ended)));
    assert.deepEqual(await page.evaluate(() => window.__overlaps), []); assert.deepEqual(errors, []); assert.deepEqual(external, []);
    console.log(JSON.stringify({ passed: true, frenchItalianFrench: true, englishItalianEnglish: true, threeLanguageOrder: true, longSegmentsPreserveWords: true, explicitReplay: true, savedFeedbackReplay: true, guideFeedbackReplay: true, safeEmphasis: true, legacyFormattingCleanedBySpeechAPI: true, pendingItalianPause: true, navigationCancelsQueue: true, noAdditionalModelSegmentation: true, realSpeechAPI: true, realProgressStorage: true, errors }));
  } catch (error) {
    if (browser) for (const context of browser.contexts()) for (const page of context.pages()) console.error(await page.evaluate(() => ({ stage: document.querySelector('.story-guide')?.dataset.guideStage, error: document.querySelector('.story-error')?.textContent, audio: { active: audioPlayer.active, paused: audioPlayer.paused, segment: audioPlayer.segment, time: audioPlayer.element.currentTime }, plays: window.__plays, selection: getSelection().toString(), activeElement: document.activeElement?.id, word: document.querySelector('.story-word')?.getBoundingClientRect(), dock: document.querySelector('.story-floating-controls')?.getBoundingClientRect() })).catch(() => null));
    console.error(logs.slice(-1500)); throw error;
  } finally {
    if (heldSpeech) await heldSpeech.abort().catch(() => {});
    if (browser) await browser.close();
    if (server) { server.kill('SIGTERM'); await new Promise(resolve => { if (server.exitCode !== null) return resolve(); server.once('exit', resolve); setTimeout(() => { if (server.exitCode === null) server.kill('SIGKILL'); resolve(); }, 5000).unref(); }); }
    fs.rmSync(temporary, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); process.exit(1); });
