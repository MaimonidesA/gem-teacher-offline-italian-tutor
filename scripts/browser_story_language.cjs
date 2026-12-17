/* Language curriculum regression: real temporary chapters/SQLite, deterministic teacher speech. */
const assert = require('assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn } = require('child_process');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const legacySection = 'Quale dettaglio del brano ti sembra più importante? Spiega la tua scelta.';
const legacyChapter = 'Racconta un momento in cui qualcuno ha capito male una tua idea.';
const oldSectionAnswer = 'Il disegno è il dettaglio che considero importante.';
const oldFeedback = 'Votre ancienne réflexion est conservée.';
const oldChapterAnswer = 'Una volta il mio amico non ha capito il mio progetto.';
const notes = 'Parole da ricordare: disegno, capire, invece.';
const newFeedback = 'La phrase italienne est claire. Votre exemple emploie bien cette expression.';
const fixture = String.raw`
import json,signal,threading
from teacher import engine
from teacher.server import AppServer
from teacher.story import StoryLibrary
engine.model_info=lambda *a,**k:{'capabilities':[]}
engine.inventory=lambda:[]
engine.query=lambda *a,**k:{'models':[]}
server=AppServer(('127.0.0.1',0))
library=StoryLibrary(server.store)
sections=library.seed()[1]['sections']
progress={'section_id':'c1-s1','completed_sections':[s['id'] for s in sections],
 'completed':True,'notes':'Parole da ricordare: disegno, capire, invece.',
 'answers':{'c1-s1-q3':{'answer':'Il disegno è il dettaglio che considero importante.',
                      'feedback':'Votre ancienne réflexion est conservée.','language':'fr'},
            'c1-q2':'Una volta il mio amico non ha capito il mio progetto.'}}
with server.store.connect() as db:
 db.execute('INSERT INTO story_progress VALUES (?,?,?)',('little-prince',1,json.dumps(progress)))
def stop(*args): threading.Thread(target=server.shutdown,daemon=True).start()
signal.signal(signal.SIGTERM,stop)
print('http://127.0.0.1:'+str(server.server_port),flush=True)
try: server.serve_forever()
finally: server.server_close()
`;

function wav() {
  const b = Buffer.alloc(44 + 32000);
  b.write('RIFF'); b.writeUInt32LE(b.length - 8, 4); b.write('WAVEfmt ', 8);
  b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(16000, 24); b.writeUInt32LE(32000, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34);
  b.write('data', 36); b.writeUInt32LE(b.length - 44, 40);
  return b;
}

(async () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'parliamo-language-stories-'));
  let server, browser, logs = '';
  const errors = [], external = [], speech = [], help = [], guidedQuestions = [];
  try {
    server = spawn('python3', ['-c', fixture], {
      cwd: path.resolve(__dirname, '..'), env: { ...process.env, PARLIAMO_DATA: temp, PARLIAMO_LAN: '0' }
    });
    const base = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error(logs || 'Fixture startup timed out')), 10000);
      server.stdout.on('data', chunk => {
        logs += chunk;
        const match = logs.match(/http:\/\/127\.0\.0\.1:\d+/);
        if (match) { clearTimeout(timeout); resolve(match[0]); }
      });
      server.stderr.on('data', chunk => { logs += chunk; });
      server.once('exit', code => { clearTimeout(timeout); reject(Error('Fixture exited ' + code + ': ' + logs)); });
    });
    browser = await chromium.launch({ headless: true, executablePath: process.env.CHROMIUM_PATH });
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
    page.setDefaultTimeout(10000);
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin === base) return route.continue();
      external.push(route.request().url()); return route.abort();
    });
    const teacher = '/audio/' + 'a'.repeat(64) + '.wav';
    await page.route('**' + teacher, route => route.fulfill({ contentType: 'audio/wav', body: wav() }));
    await page.route('**/api/speech', route => {
      speech.push(route.request().postDataJSON()); return route.fulfill({ json: { url: teacher } });
    });
    await page.route('**/api/story/help', route => {
      const request = route.request().postDataJSON(); help.push(request);
      return route.fulfill({ json: { text: newFeedback, language: request.language, heard: '', feedback_kind: 'text' } });
    });
    const getChapter = () => page.evaluate(() => api('/api/story/chapter?book_id=little-prince&number=1'));
    const stage = name => page.locator(`[data-guide-stage="${name}"]`).waitFor();
    const openStory = async () => {
      await page.waitForFunction(() => state.data);
      await page.locator('.sidebar [data-view="story"]').click();
      await page.locator('[data-story="chapter"][data-number="1"]').click();
      await page.locator('.story-passage[data-section-id="c1-s1"]').waitFor();
      assert.equal(await page.locator('.story-question:visible').count(), 0);
      await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    };
    const checkArchive = async () => {
      const archive = page.locator('.story-previous-questions');
      await archive.evaluate(element => { element.open = true; });
      assert.equal(await archive.locator('[data-previous-question]').count(), 2);
      assert.equal(await archive.locator('textarea, input, form').count(), 0, 'Archived work is read-only');
      const section = archive.locator('[data-previous-question="c1-s1-q3"]');
      assert.equal(await section.locator('p[lang="it"]').textContent(), legacySection);
      assert((await section.textContent()).includes(oldSectionAnswer));
      assert((await section.textContent()).includes(oldFeedback));
      const chapter = archive.locator('[data-previous-question="c1-q2"]');
      assert.equal(await chapter.locator('p[lang="it"]').textContent(), legacyChapter);
      assert((await chapter.textContent()).includes(oldChapterAnswer));
      assert.equal(await page.locator('[data-question-card="c1-s1-q3"], [data-question-card="c1-q2"]').count(), 0);
    };
    const checkProgress = (chapter, answers = {}) => {
      assert.equal(chapter.progress.completed, true, 'An existing chapter completion survives the curriculum revision');
      assert.deepEqual(chapter.progress.completed_sections, chapter.sections.map(section => section.id));
      assert.equal(chapter.progress.notes, notes);
      assert.deepEqual(chapter.progress.answers['c1-s1-q3'], { answer: oldSectionAnswer, feedback: oldFeedback, language: 'fr' });
      assert.equal(chapter.progress.answers['c1-q2'], oldChapterAnswer);
      for (const [id, answer] of Object.entries(answers)) {
        assert.equal(chapter.progress.answers[id].answer, answer);
        assert.equal(chapter.progress.answers[id].feedback, newFeedback);
      }
    };
    await page.goto(base); await openStory();
    const initial = await getChapter(); checkProgress(initial);
    assert.equal(initial.curriculum_version, 'language-v1');
    assert.deepEqual(initial.previous_questions.map(question => question.id), ['c1-s1-q3', 'c1-q2']);
    assert.match(await page.locator('.story-language-practice-hint').textContent(), /répondre en français ou en anglais/);
    await checkArchive();
    const first = initial.sections[0].questions[0].id;
    const firstCard = page.locator(`[data-question-card="${first}"]`);
    const draft = 'Penso che la parola descriva una forma.';
    await firstCard.locator('textarea').fill(draft);
    await page.locator('[data-story="question-select"][data-question="c1-s1-q3-language-v1"]').click();
    assert.equal(await firstCard.isVisible(), false, 'Picking a different exercise hides the previous question');
    assert.equal(await page.locator('[data-question-card="c1-s1-q3-language-v1"] textarea').inputValue(), '');
    await page.locator(`[data-story="question-select"][data-question="${first}"]`).click();
    assert.equal(await firstCard.locator('textarea').inputValue(), draft);
    await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    assert.equal(await page.locator('.story-question:visible').count(), 0, 'Collapsing questions returns to reading');
    await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
    assert.equal(await firstCard.locator('textarea').inputValue(), draft);
    await firstCard.locator('textarea').fill('');
    await page.locator('[data-story="questions-toggle"][data-scope="chapter"]').click();
    await page.locator('[data-story="question-select"][data-question="c1-q2-language-v1"]').click();
    assert.equal(await page.locator('.story-question:visible').count(), 1, 'Only the chosen chapter exercise should be open');
    assert.equal(await page.locator('[data-question-card="c1-q2-language-v1"] textarea').inputValue(), '');

    // The guide uses the revised exercise even though the old question was already answered.
    await page.locator('[data-story="guide-start"]').click(); await stage('reading');
    assert.match(await page.locator('.story-guide-message').textContent(), /comprendre les phrases/);
    await page.locator('[data-story="guide-question"]').click(); await stage('question');
    const savedAnswers = {};
    const answerGuided = async () => {
      const card = page.locator('.story-question.is-guided');
      const id = await card.getAttribute('data-question-card');
      assert(!['c1-s1-q3', 'c1-q2'].includes(id), 'Archived questions must not reappear as guided exercises');
      assert.equal(guidedQuestions.includes(id), false, 'A guided exercise is asked only once');
      guidedQuestions.push(id);
      const answer = id === 'c1-s1-q3-language-v1' ? 'Il rumore mi mette paura.' : 'La mia frase italiana per ' + id + '.';
      savedAnswers[id] = answer;
      await card.locator('textarea').fill(answer);
      const persisted = page.waitForResponse(response => {
        if (!response.url().endsWith('/api/story/progress') || response.request().method() !== 'POST') return false;
        return response.request().postDataJSON().answers?.[id]?.feedback === newFeedback;
      });
      await card.locator('form button').click(); await stage('feedback'); await persisted;
      assert.equal(help.at(-1).question_id, id);
      assert.match(await page.locator('.story-guide-message').textContent(), /La phrase italienne est claire/);
      await page.locator('[data-story="guide-next"]').click();
      await page.waitForFunction(() => document.querySelector('.story-guide').dataset.guideStage !== 'feedback');
    };
    while (await page.locator('[data-guide-stage="question"]').count()) await answerGuided();
    await stage('section-end');
    assert(guidedQuestions.includes('c1-s1-q3-language-v1'));
    await page.locator('[data-story="guide-next"]').click(); await stage('question');
    while (await page.locator('[data-guide-stage="question"]').count()) await answerGuided();
    await stage('finish');
    assert(guidedQuestions.includes('c1-q2-language-v1'));
    assert.deepEqual(guidedQuestions, [...initial.sections[0].questions, ...initial.questions].map(question => question.id));
    assert(speech.some(part => part.language === 'it' && part.text === initial.sections[0].questions[2].prompt));
    await page.locator('[data-story="guide-stop"]').click(); await stage('idle');
    checkProgress(await getChapter(), savedAnswers);

    // Reload through real HTTP/SQLite and print the notebook with both generations of work.
    await page.reload(); await openStory(); await checkArchive();
    const reloaded = await getChapter(); checkProgress(reloaded, savedAnswers);
    assert.deepEqual(reloaded.previous_questions, initial.previous_questions);
    await page.locator('.story-previous-questions [data-story="notebook-chapter"]').click();
    const notebook = page.locator('.story-print-dialog'); await notebook.waitFor();
    for (const text of [legacySection, legacyChapter, oldSectionAnswer, oldChapterAnswer, oldFeedback, notes,
      reloaded.sections[0].questions[2].prompt, savedAnswers['c1-s1-q3-language-v1'], newFeedback]) {
      assert((await notebook.textContent()).includes(text), 'Notebook should include ' + text);
    }
    assert.equal(await notebook.locator('textarea, input').count(), 0);
    await notebook.locator('[data-notebook-close]').click();

    // Both UI languages remain usable at narrow phone widths; English support also guides aloud.
    for (const language of ['fr', 'en']) {
      await page.evaluate(async base => { await api('/api/settings', { base }); }, language);
      await page.reload(); await openStory();
      await page.locator('[data-field="support"]').selectOption(language);
      assert.match(await page.locator('.story-language-practice-hint').textContent(), language === 'fr' ? /français ou en anglais/ : /French or English/);
      await checkArchive();
      for (const [width, height] of [[320, 740], [390, 844]]) {
        await page.setViewportSize({ width, height });
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false,
          'Language hints and archived answers must fit ' + language + ' at ' + width + 'px');
      }
    }
    await page.locator('[data-story="guide-start"]').click(); await stage('reading');
    assert.match(await page.locator('.story-guide-message').textContent(), /understand the sentences/);
    await page.locator('[data-story="guide-stop"]').click(); await stage('idle');
    assert.deepEqual(errors, []); assert.deepEqual(external, []);
    const report = { passed: true, previousPromptsAndAnswersPreserved: true, readOnlyArchive: true,
      revisedAnswersPersistSeparately: true, chapterCompletionAndNotesPreserved: true,
      notebookHasBothGenerations: true, guideUsesCurrentQuestions: true, mobileFrenchAndEnglish: true,
      noExternalRequests: true, guidedQuestions, errors };
    if (process.env.STORY_LANGUAGE_REPORT) {
      fs.mkdirSync(path.dirname(process.env.STORY_LANGUAGE_REPORT), { recursive: true });
      fs.writeFileSync(process.env.STORY_LANGUAGE_REPORT, JSON.stringify(report, null, 2));
    }
    console.log(JSON.stringify(report));
  } catch (error) {
    console.error(logs.slice(-1500)); throw error;
  } finally {
    if (browser) await browser.close();
    if (server) {
      server.kill('SIGTERM');
      await new Promise(resolve => {
        if (server.exitCode !== null) return resolve();
        server.once('exit', resolve);
        setTimeout(() => { if (server.exitCode === null) server.kill('SIGKILL'); resolve(); }, 5000).unref();
      });
    }
    fs.rmSync(temp, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); process.exit(1); });
