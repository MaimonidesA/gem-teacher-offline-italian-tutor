// A conversation: the teacher's face and voice, the learner's microphone, the corrections and the recap.
import {TOPICS, cards, go, topic} from './app.js';
import {change, explain, file, load, post, stream} from './api.js';
import {portrait} from './portrait.js';
import * as voice from './voice.js';
import {lang, saved, save, t} from '/reader/text.js';
import {closeSheet, el, icon, notice, openSheet} from '/reader/ui.js';

export const NAME = {sofia: 'Sofia', serena: 'Serena'};
const HOLD = 300;       // the microphone hands over a draft after this silence, in milliseconds
let view;               // the conversation on the screen: {session, state, nodes…}

const teacher = () => ({name: NAME[file.settings.teacher]});
const lesson = () => view.session.lesson;

export function leave() {
  voice.hush();
  voice.deafen();
  if (view) drop();
  view = null;
}

// ----- the screen ---------------------------------------------------------------------------------

export function screen(session) {
  const kept = view?.session.id === session.id && view;
  if (!kept) leave();
  view = kept || {session, state: 'idle'};
  view.recap = false;
  view.face = portrait(file.settings.teacher);
  view.status = el('p.status', {role: 'status'});
  view.log ??= el('div.log', {}, session.messages.map(bubble));
  view.side = el('aside.side', {}, el('div.presence', {}, view.face, el('b', {}, teacher().name), view.status), el('div.plan'));
  view.input = el('input', {placeholder: t('write'), ariaLabel: t('write'), lang: session.target, maxLength: 1200, autocomplete: 'off'});
  view.mic = el('button.mic', {type: 'button', onclick: press}, icon('mic'));
  view.dock = el('form.speak', {onsubmit: write}, el('div.helps', {}, help('hint', 'bulb'), help('simplify', 'feather'),
    session.mode === 'coffee' && el('button', {type: 'button', onclick: newSubject}, icon('swap'), t('newSubject'))),
  el('div.row', {}, toggle('hands', 'hands', t('handsFree'), t('handsFreeHow')), view.input, view.mic, toggle('blind', 'eye', t('hideText'), t('hideText'))));
  view.end = el('div.end');
  const page = el('main.talk', {}, view.side, el('section.stage', {}, view.log, view.end, view.dock));
  page.classList.toggle('blind', saved('blind', false));
  plan();
  set(view.state);
  if (session.lesson && session.lesson.status !== 'active') recap();
  requestAnimationFrame(() => down(false));
  if (!session.messages.length && !view.turn) turn('start');
  else if (!kept) post('warm', {id: session.id}).catch(() => {});
  return page;
}

/** The same conversation in another language. */
export const repaint = () => screen(view.session);

function set(state) {
  view.state = state;
  view.face.dataset.state = view.mic.dataset.state = state;
  view.status.textContent = {idle: t('ready'), listening: t('listening'), thinking: t('thinking', teacher()), speaking: t('speaking', teacher())}[state];
  view.mic.ariaLabel = view.mic.title = t(state === 'listening' ? 'enough' : 'speakNow');
  if (state !== 'listening') view.mic.style.removeProperty('--level');
}

const down = (smooth = true) => view?.log.lastElementChild?.scrollIntoView({block: 'nearest', behavior: smooth ? 'smooth' : 'instant'});

const help = (action, sign) => el('button', {type: 'button', onclick: () => turn(action)}, icon(sign), t(action));

/** A small switch that this browser remembers. */
function toggle(key, sign, label, title) {
  const button = el('button.round', {type: 'button', title, ariaLabel: label, ariaPressed: String(saved(key, key === 'hands')), onclick() {
    save(key, !saved(key, key === 'hands'));
    this.ariaPressed = String(saved(key));
    if (key === 'blind') view.log.closest('.talk').classList.toggle('blind', saved(key));
    if (key === 'hands') { notice(title); if (!saved(key) && view.state !== 'listening') voice.deafen(); }
  }}, icon(sign));
  return button;
}

/** The goals and the grammar of a lesson, or the subject of a free conversation. */
function plan() {
  const {session} = view, box = view.side.querySelector('.plan');
  if (!lesson()) return box.replaceChildren(el('h2', {}, session.subject || t('freeTalk')));
  const {goals, grammar} = lesson();
  box.replaceChildren(el('h2', {}, topic(session.topic).title[lang]),
    el('ol.goals', {ariaLabel: t('goals')}, goals.map(goal => el('li', {className: goal.evidence ? 'done' : ''}, el('i', {}, goal.evidence ? icon('check') : ''), goal[lang]))),
    el('details.rule', {}, el('summary', {}, t('grammar')), el('p', {}, grammar[lang] ?? grammar.en ?? grammar.fr), el('p', {lang: session.target}, el('em', {}, grammar.example))),
    ...lesson().status === 'active' && session.turns ? [el('button.quiet', {onclick: finish}, t('finish'))] : []);
}

// ----- messages -----------------------------------------------------------------------------------

function bubble({id, role, content, payload}) {
  const {target} = view.session;
  if (role === 'user') {
    const node = el('div.mine', {id}, el('p.words', {}, content), ...correction(payload.assessment));
    if (payload.assessment?.corrected) compare(node);
    return node;
  }
  return el('div.theirs', {id}, (payload.segments ?? [{language: target, text: content}]).map(({language, text}) =>
    el(language === target ? 'p.said' : 'p.aside', {}, split(text, language).flatMap(part => [sentence(part, language), ' ']))));
}

/** The sentences of a text. What stands between « and » stays together. */
function split(text, language) {
  const parts = [];
  for (const {segment} of new Intl.Segmenter(language, {granularity: 'sentence'}).segment(text)) {
    if (parts.length && (parts.at(-1).match(/«/g) ?? []).length > (parts.at(-1).match(/»/g) ?? []).length) parts[parts.length - 1] += segment;
    else parts.push(segment);
  }
  return parts.map(part => part.trim());
}

/** A sentence that can be touched: hear it again, slowly, translate it, keep it. */
function sentence(text, language, content) {
  const node = el('span.sentence', {lang: language, role: 'button', tabIndex: 0, onclick: () => tools(node, text, language),
    onkeydown: event => { if (event.key === 'Enter') tools(node, text, language); }}, content ?? text);
  return node;
}

function tools(node, text, language) {
  const open = node.nextElementSibling?.matches('.tools'), chosen = String(getSelection()).trim();
  view.log.closest('.talk').querySelector('.tools')?.remove();
  if (open && !chosen) return;
  const words = chosen && text.includes(chosen) ? chosen : text, other = file.settings.teacher === 'sofia' ? 'serena' : 'sofia', {base, target} = view.session;
  const answer = el('p.meaning');
  let meaning;
  const translated = async () => meaning ??= (await post('translate', {text: words, from: language, to: base})).text;
  const speak = options => { voice.hush(); voice.say(words, language, options).catch(explain); };
  const act = (sign, label, fn) => el('button', {type: 'button', onclick: async event => {
    event.currentTarget.disabled = true;
    await Promise.resolve(fn()).catch(explain);
    event.target.closest('button').disabled = false;
  }}, icon(sign), label);
  node.after(el('span.tools', {role: 'toolbar'}, words !== text && el('b', {}, words), act('sound', t('hear'), () => speak()), act('slow', t('slowly'), () => speak({slow: true})),
    language === 'it' && act('user', t('voiceOf', {name: NAME[other]}), () => speak({teacher: other})),
    language !== base && act('globe', t('meaning'), async () => { answer.replaceChildren(sentence(await translated(), base)); }),
    language === target && act('star', t('keep'), async () => {
      await post('bookmark', {text: words, ...language !== base && {[base]: await translated()}});
      answer.replaceChildren(await translated());
      notice(t('kept'));
    }), answer));
}

/** Under the learner's words: a tick, or the right sentence with what changed and why. */
function correction(found) {
  if (!found) return [];
  const {corrected, explanation, language = view.session.base} = found;
  if (!corrected) return [el('i.right', {title: t('perfect'), ariaLabel: t('perfect'), role: 'img'}, icon('check'))];
  return [el('div.correction', {}, el('small', {}, t('better')), sentence(corrected, view.session.target, el('span', {}, corrected.split(/(\s+)/).map(word => word.trim() ? el('span.word', {}, word) : word))),
    explanation && el('p.aside', {}, sentence(explanation, language)))];
}

/** Mark the words of the corrected sentence that the learner did not say. */
function compare(box) {
  const words = text => text.toLowerCase().replace(/’/g, "'").match(/[\p{L}\p{N}']+/gu)?.join('') ?? '';
  const mine = box.querySelector('.words').textContent.split(/\s+/).map(words), right = [...box.querySelectorAll('.correction .word')];
  // The longest common run of words, in order; everything else is new.
  const length = Array.from({length: mine.length + 1}, () => new Array(right.length + 1).fill(0));
  for (let i = mine.length - 1; i >= 0; i--) for (let j = right.length - 1; j >= 0; j--) {
    length[i][j] = mine[i] === words(right[j].textContent) ? length[i + 1][j + 1] + 1 : Math.max(length[i + 1][j], length[i][j + 1]);
  }
  for (let i = 0, j = 0; j < right.length;) {
    if (i < mine.length && mine[i] === words(right[j].textContent)) { i++; j++; } else if (i < mine.length && length[i + 1][j] >= length[i][j + 1]) i++;
    else right[j++].classList.add('new');
  }
}

// ----- one turn -----------------------------------------------------------------------------------

/**
 * Send something to the teacher and play the answer as it arrives. `ready` holds the answer back while the learner may still go on
 * speaking: until then the first sentence is prepared but neither shown nor said.
 */
async function turn(action, words = {}, ready) {
  const mine = view, {session} = mine, stop = mine.turn = new AbortController(), alive = () => view === mine && mine.turn === stop;
  const own = () => {
    const node = bubble({id: '', role: 'user', content: words.text ?? '', payload: {}});
    node.classList.toggle('waiting', !words.text);
    mine.log.append(node);
    down();
    return node;
  };
  let said, box, line, language, last;
  voice.hush();
  if (!ready) { set('thinking'); if (action === 'reply') said = own(); }
  try {
    for await (const event of stream('turn', {id: session.id, action, ...words}, stop.signal)) {
      if (event.say) fetch(voice.address(event.say, event.in)).catch(() => {});
      if (ready) { await ready; ready = null; if (alive()) said = own(); }
      if (event.review) { note(session, event); continue; }      // the learner may already be answering
      if (!alive()) return;
      if (event.heard && said) { said.classList.remove('waiting'); said.querySelector('.words').textContent = event.heard; }
      if (event.say) {
        if (!box) { box = el('div.theirs'); mine.log.append(box); set('speaking'); }
        if (language !== event.in) { language = event.in; line = el(language === session.target ? 'p.said' : 'p.aside'); box.append(line); }
        const node = sentence(event.say, language);
        line.append(node, ' ');
        down();
        if (file.settings.auto_speak) last = voice.say(event.say, language, {onstart: () => now(node)}).catch(explain);
      }
      if (event.done) {
        const {said: id, answer, segments, xp} = event.done;
        if (said) { said.id = id; session.turns++; session.messages.push({id, role: 'user', content: event.heard, payload: {}}); }
        box.id = answer;
        session.messages.push({id: answer, role: 'assistant', content: '', payload: {segments}});
        if (action === 'topic') session.subject = words.text;
        earn(xp);
        plan();
        mine.turn = null;
        Promise.resolve(last).then(() => { if (view === mine && !mine.turn && mine.state !== 'listening') rest(); });
      }
    }
  } catch (error) {
    if (said && !said.id) said.remove();
    if (box && !box.id) box.remove();
    if (error.name === 'AbortError' || !alive()) return;
    mine.input.value ||= words.text ?? '';
    mine.turn = null;
    set('idle');
    explain(error);
  }
}

/** Light up the sentence being said. */
function now(node) {
  view?.log.querySelector('.now')?.classList.remove('now');
  node?.classList.add('now');
}

/** After an answer: the microphone opens again if the learner speaks hands-free. */
function rest() {
  now();
  set('idle');
  if (lesson() && lesson().status !== 'active') recap();
  else if (voice.hearing() && saved('hands', true)) hear();
}

/** The teacher's notes about one sentence have arrived. */
function note(session, {review, of}) {
  const message = session.messages.find(message => message.id === of), node = document.getElementById(of), reached = goals => goals.filter(goal => goal.evidence).length;
  message.payload = {assessment: review.assessment, word: review.word};
  const before = session.lesson, after = review.lesson;
  if (after) session.lesson = after;
  if (view?.session !== session) return;
  const fresh = bubble(message);
  node?.replaceWith(fresh);
  if (fresh.nextElementSibling === view.log.lastElementChild) down();
  if (!after) return;
  plan();
  if (reached(after.goals) > reached(before.goals)) view.side.querySelector('.goals').classList.add('cheer');
  if (after.status !== before.status && view.state === 'idle') recap();
}

function earn(points) {
  if (!points) return;
  file.stats.today += points;
  const spark = el('span.earn', {ariaHidden: 'true'}, `+${points}`);
  view.face.append(spark);
  setTimeout(() => spark.remove(), 1600);
}

// ----- speaking and writing -----------------------------------------------------------------------

function press() {
  if (view.state === 'listening') return view.ear?.finish();
  drop();
  hear();
}

/** Forget the answer that is being written. */
function drop() {
  view.turn?.abort();
  view.turn = null;
}

async function hear() {
  const mine = view;
  voice.hush();
  set('listening');
  try {
    let release, sent;
    mine.ear = await voice.listen({
      level: value => mine.mic.style.setProperty('--level', value),
      async draft(wav) {
        const ready = new Promise(done => { release = done; }), audio = await wav;
        if (view !== mine || mine.state !== 'listening') return;
        sent = turn('reply', {audio, hold: file.settings.pause_ms - HOLD}, ready);
      },
      resumed() { drop(); sent = null; },
      async end(wav) {
        mine.ear = null;
        if (view !== mine) return;
        if (!wav) { set('idle'); return voice.deafen(); }
        set('thinking');
        if (sent) release();
        else turn('reply', {audio: await wav});
      },
    });
    if (view !== mine) voice.deafen();
  } catch (error) {
    set('idle');
    explain({message: error.name === 'InsecureError' ? 'insecure' : 'noMicrophone'});
  }
}

function write(event) {
  event.preventDefault();
  const text = view.input.value.trim();
  if (!text) return view.input.focus();
  view.ear?.cancel();
  voice.deafen();
  view.input.value = '';
  turn('reply', {text});
}

function newSubject() {
  const input = el('input.field', {placeholder: t('subject'), maxLength: 400});
  openSheet(() => el('form', {onsubmit: event => { event.preventDefault(); const text = input.value.trim(); if (text) { closeSheet(); turn('topic', {text}); } }},
    el('h2', {}, t('newSubject')), input, el('div.actions', {}, el('button.main', {}, t('send')))));
  input.focus();
}

addEventListener('keydown', event => {
  if (!view || event.target.closest('input, textarea, dialog, button, .sentence')) return;
  if (event.code === 'Space') { event.preventDefault(); press(); }
  if (event.code === 'Escape') { voice.hush(); view.ear?.cancel(); }
});

// ----- the end of a lesson ------------------------------------------------------------------------

async function finish() {
  drop();
  voice.hush();
  lesson().status = 'ended_early';
  plan();
  await recap();
}

async function recap() {
  const mine = view, {session} = mine;
  if (mine.recap) return;
  mine.recap = true;
  voice.deafen();
  mine.dock.hidden = true;
  if (!session.lesson.summary && session.turns) {
    mine.end.replaceChildren(el('div.recap.writing', {}, el('p', {}, t('writing', teacher()))));
    mine.end.scrollIntoView({behavior: 'smooth'});
    try { Object.assign(session, await post('finish', {id: session.id})); } catch (error) { explain(error); }
    await load().catch(() => {});
    if (view !== mine) return;
  }
  plan();
  const {status, summary, words} = session.lesson, all = status !== 'ended_early', next = TOPICS.find(topic => !file.completed.includes(topic.id) && topic.id !== session.topic);
  const again = async () => { mine.recap = false; mine.dock.hidden = false; mine.end.replaceChildren(); Object.assign(session, await post('resume', {id: session.id})); turn('again'); };
  mine.end.replaceChildren(el('div.recap', {className: all ? 'recap won' : 'recap'}, el('h2', {}, t(all ? 'bravo' : 'soFar')),
    summary && el('p.lead', {}, sentence(summary.overview, summary.language ?? session.base)),
    summary && el('section', {}, el('h3', {}, t('remember')), el('ul', {}, summary.points.map(point => el('li', {}, sentence(point, summary.language ?? session.base))))),
    summary && el('section', {}, el('h3', {}, t('nextStep')), el('p', {}, summary.next_step)),
    level(session),
    el('div.actions', {}, el('button.main', {onclick: () => practise(session, words)}, icon('cards'), t('practise')),
      !all && el('button', {onclick: () => again().catch(explain)}, t('resumeGoals')),
      next && el('button', {onclick: () => go('lesson', next.id)}, t('nextLesson')), el('button.quiet', {onclick: () => go('')}, t('backHome')))));
  mine.end.scrollIntoView({behavior: 'smooth', block: 'start'});
}

/** After an easy or a hard lesson: another level. */
function level({difficulty}) {
  const levels = ['A0', 'A1', 'A2', 'B1', 'B2'], other = levels[levels.indexOf(file.settings.level) + (difficulty >= 3 ? 1 : difficulty <= -3 ? -1 : 9)];
  return other && el('p.suggest', {}, t(difficulty > 0 ? 'levelUp' : 'levelDown', {level: other}),
    el('button', {onclick: async event => { await change({level: other}); event.target.closest('p').remove(); }}, t('tryIt')));
}

function practise(session, words) {
  cards(words.map((word, index) => ({text: word.text, meaning: word[lang] || word.fr || word.en || word.it, language: session.target,
    answer: remembered => post('practise', {id: session.id, index, remembered})})));
}
