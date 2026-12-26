// The pages around the conversation: lessons, coffee room, notebook, progress and settings.
import './icons.js';
import './words.js';
import {change, choose, explain, file, get, load, post, save as download} from './api.js';
import {portrait} from './portrait.js';
import * as talk from './talk.js';
import * as voice from './voice.js';
import {NAMES, lang, save, saved, setLang, t} from '/reader/text.js';
import {choice, closeSheet, confirm, dress, el, icon, iconButton, notice, openSheet, redraw} from '/reader/ui.js';

export const TOPICS = await (await fetch('/course.json')).json();
export const topic = id => TOPICS.find(topic => topic.id === id);
export const go = (...parts) => { location.hash = '#/' + parts.join('/'); };

const root = document.getElementById('app');
const others = () => Object.entries(NAMES).filter(([code]) => code !== file.settings.base);

// ----- getting around -----------------------------------------------------------------------------

const PLACES = {'': home, coffee, words, progress};

async function render() {
  const [, place = '', id, ...rest] = location.hash.split('/');
  closeSheet();
  if (place !== 'talk') talk.leave();
  if (fresh()) return root.replaceChildren(welcome());
  try {
    if (place === 'book') {                     // the reader has finished a chapter: #/book/<language>/<title>/<the last page>
      if (file.settings.target !== id) { await change({target: id}); await load(); }
      return location.replace(`#/chat/${rest.join('/')}`);
    }
    if (place === 'lesson' || place === 'chat') {
      const [subject = '', page = ''] = [id ?? '', ...rest].map(decodeURIComponent);
      const session = await post('session', place === 'lesson' ? {topic: id} : {mode: 'coffee', subject, page});
      history.replaceState(null, '', '#/talk/' + session.id);
      return root.replaceChildren(rail('talk'), talk.screen(session));
    }
    if (place === 'talk') return root.replaceChildren(rail('talk'), talk.screen(await get('session?id=' + id)));
    root.replaceChildren(rail(place), (PLACES[place] ?? home)());
    scrollTo(0, 0);
  } catch (error) {
    explain(error);
    if (place) go('');
  }
}

/** The places of the app, and the language of everything one click away. */
function rail(place) {
  const link = (name, sign, href) => el('a', {href, ariaCurrent: name === place ? 'page' : null}, icon(sign), el('span', {}, t(name || 'home')));
  return el('nav.rail', {}, el('a.logo', {href: '#/'}, el('img', {src: '/reader/icon.svg', alt: ''}), el('span', {}, 'Parliamo')),
    link('', 'home', '#/'), link('coffee', 'coffee', '#/coffee'), link('books', 'book', '/reader/'), link('words', 'words', '#/words'), link('progress', 'progress', '#/progress'),
    el('span.grow'), choice(t('language'), Object.keys(NAMES).map(code => [code, code.toUpperCase()]), file.settings.base, speak),
    el('div.tools-row', {}, iconButton('phone', t('phone'), () => { location.href = '/phone.html'; }), iconButton('user', t('profiles'), () => openSheet(profiles)),
      iconButton('gear', t('settings'), () => openSheet(settings))));
}

/** Another language for the whole app, at once. */
async function speak(base) {
  await set({base});
}

async function set(values) {
  try {
    await change(values);
    if ('base' in values || 'target' in values) await load();
  } catch (error) { return explain(error); }
  follow();
  const open = document.querySelector('dialog.sheet');
  if (!('auto_speak' in values || 'instructions' in values)) repaint();
  if (open) redraw();
}

/** The reader on this computer uses the same languages. */
function follow() {
  setLang(file.settings.base);
  if (file.settings.target !== 'fr') save('learn', file.settings.target);
}

/** Draw the page again without leaving the conversation. */
function repaint() {
  const [, place = ''] = location.hash.split('/');
  if (fresh()) return root.replaceChildren(welcome());
  root.replaceChildren(rail(place), place === 'talk' ? talk.repaint() : (PLACES[place] ?? home)());
}

// ----- first visit --------------------------------------------------------------------------------

const seen = () => 'met:' + file.profile.id;
const fresh = () => !saved(seen()) && !file.started;

function welcome() {
  const {settings: {base, target, level}} = file;
  const levels = el('div.levels', {}, ['A0', 'A1', 'A2', 'B1', 'B2'].map(code => el('button', {type: 'button', ariaPressed: String(code === level), onclick: () => set({level: code})}, t(code))));
  return el('main.meet', {}, el('div.faces', {}, portrait('sofia'), portrait('serena')), el('h1', {}, 'Parliamo'), el('p', {}, t('meet')),
    el('h2', {}, t('language')), choice(t('language'), Object.entries(NAMES), base, speak),
    el('h2', {}, t('learnt')), choice(t('learnt'), others(), target, value => set({target: value})),
    el('h2', {}, t('yourLevel')), levels,
    el('button.main', {type: 'button', onclick: () => { save(seen(), true); render(); }}, t('start'), icon('next')));
}

// ----- lessons ------------------------------------------------------------------------------------

const GREETING = {fr: ['Bonjour !', 'Bon après-midi !', 'Bonsoir !'], en: ['Good morning!', 'Good afternoon!', 'Good evening!'], it: ['Buongiorno!', 'Buon pomeriggio!', 'Buonasera!']};
const openLesson = topic => file.sessions.find(session => session.topic === topic.id && session.lesson?.status === 'active');
const count = (key, n, ...rest) => t(n === 1 ? rest[0] : key, {n});

function home() {
  const {settings: {target, daily_goal: goal, teacher}, stats, completed, profile} = file, hour = new Date().getHours();
  const next = TOPICS.find(topic => openLesson(topic)) ?? TOPICS.find(topic => !completed.includes(topic.id)) ?? TOPICS[0], open = openLesson(next);
  const left = open?.lesson.goals.filter(goal => !goal.evidence).length;
  const ring = el('div.day', {title: t('today')}, el('b', {}, String(stats.today)), el('small', {}, `/ ${goal}`));
  ring.style.setProperty('--part', Math.min(1, stats.today / goal));
  return el('main.home', {},
    el('section.hero', {}, el('div.stars'), el('div.greet', {}, el('p.hi', {lang: target}, GREETING[target][hour < 5 || hour > 17 ? 2 : hour > 12 ? 1 : 0]),
      el('p', {}, !file.sessions.length ? t('helloNew') : profile.name === 'Mon profil' ? t('hello') : t('helloName', profile)),
      el('div.next', {}, icon(next.icon), el('div', {}, el('b', {}, next.title[lang]), el('small', {}, open ? count('goalsLeft', left, 'goalLeft') : next.about[lang]))),
      el('div.actions', {}, el('button.main', {onclick: () => open ? go('talk', open.id) : go('lesson', next.id)}, icon('play'), t(open ? 'goOn' : 'firstLesson')),
        el('button', {onclick: () => go('coffee')}, icon('coffee'), t('chatFreely')))),
    portrait(teacher), el('div.score', {}, ring, el('span', {}, stats.streak ? count('streak', stats.streak, 'streakOne') : t('streakNone')))),
    el('div.learning', {}, el('h2', {}, t('learnt')), choice(t('learnt'), others(), target, value => set({target: value}))),
    trouble(),
    [1, 2, 3].map(unit => el('section.unit', {}, el('h2', {}, el('i', {}, String(unit)), t('unit' + unit)), el('div.topics', {}, TOPICS.filter(topic => topic.unit === unit).map(card)))),
    el('div.more', {}, el('a.wide', {href: '/reader/'}, icon('book'), el('div', {}, el('b', {}, t('books')), el('small', {}, t('readOn')))),
      el('a.wide', {href: '#/words'}, icon('words'), el('div', {}, el('b', {}, t('words')), el('small', {}, stats.due ? count('due', stats.due, 'dueOne') : t('review'))))));
}

function card(topic) {
  const open = openLesson(topic), done = file.completed.includes(topic.id), goals = open?.lesson.goals ?? [];
  return el('button.topic', {type: 'button', className: `topic of-${topic.icon}${done ? ' done' : ''}`, onclick: () => open ? go('talk', open.id) : go('lesson', topic.id)},
    icon(topic.icon), el('b', {}, topic.title[lang]), el('span', {}, topic.about[lang]),
    el('small', {}, done && !open ? [icon('check'), t('done')] : goals.length ? goals.map(goal => el('i', {className: goal.evidence ? 'on' : ''})) : topic.level));
}

/** What keeps the teacher from answering, if anything. */
function trouble() {
  const box = el('p.trouble', {hidden: true});
  get('health').then(({error, model, models}) => {
    const problem = error ?? (models.some(({name}) => name === model) ? null : 'noModel');
    if (!problem) return post('warm').catch(() => {});
    box.textContent = t(problem, {model});
    box.hidden = false;
  }).catch(explain);
  return box;
}

// ----- coffee room --------------------------------------------------------------------------------

const IDEAS = {
  fr: ['un livre que j’ai aimé', 'la cuisine de chez moi', 'un voyage dont je rêve', 'une série du moment', 'mon travail', 'un souvenir d’enfance', 'la musique', 'ce week-end'],
  en: ['a book I loved', 'the food I grew up with', 'a trip I dream of', 'a series I’m watching', 'my work', 'a childhood memory', 'music', 'this weekend'],
  it: ['un libro che ho amato', 'la cucina di casa mia', 'un viaggio che sogno', 'una serie del momento', 'il mio lavoro', 'un ricordo d’infanzia', 'la musica', 'questo fine settimana'],
};

function coffee() {
  const input = el('input.field', {placeholder: t('subject'), ariaLabel: t('subject'), maxLength: 400});
  const start = subject => go('chat', encodeURIComponent(subject)), ideas = IDEAS[lang];
  return el('main.coffee', {}, el('section.hero', {}, el('div.stars'), el('div.greet', {}, el('h1', {}, t('coffeeTitle')), el('p', {}, t('coffeeAbout')),
    el('form.ask', {onsubmit: event => { event.preventDefault(); start(input.value.trim()); }}, input, el('button.main', {}, t('sitDown'))),
    el('div.ideas', {}, ideas.map(idea => el('button', {type: 'button', onclick: () => start(idea)}, idea)),
      el('button', {type: 'button', onclick: () => start(ideas[Math.floor(Math.random() * ideas.length)])}, icon('star'), t('surprise')))), portrait(file.settings.teacher)),
  el('section', {}, el('h2', {}, t('earlier')), past(file.sessions.filter(session => session.mode === 'coffee').slice(0, 12))));
}

const day = date => new Date(date).toLocaleDateString(lang, {weekday: 'long', day: 'numeric', month: 'long'});

/** Earlier conversations, to read or to go on with. */
function past(sessions) {
  if (!sessions.length) return el('p.soft', {}, t('nothingYet'));
  return el('ul.past', {}, sessions.map(session => el('li', {}, el('a', {href: '#/talk/' + session.id}, icon(session.mode === 'coffee' ? 'coffee' : topic(session.topic).icon),
    el('div', {}, el('b', {}, session.mode === 'coffee' ? session.subject || t('freeTalk') : topic(session.topic).title[lang]),
      el('small', {}, `${day(session.started)} · ${count('sentences', session.turns, 'sentence')}`)), icon('next')))));
}

// ----- notebook -----------------------------------------------------------------------------------

const MEANING = {fr: 'translation', en: 'english', it: 'italian'};
const meaning = book => book[MEANING[lang]] || book.translation || book.english || book.italian;

function words() {
  const {bookmarks, stats, settings: {target}} = file, search = el('input.field', {type: 'search', placeholder: t('search'), ariaLabel: t('search')});
  const list = el('ul.words'), text = el('input.field', {placeholder: t('addWord'), ariaLabel: t('addWord'), lang: target, maxLength: 300});
  const draw = () => {
    const wanted = search.value.toLowerCase();
    list.replaceChildren(...bookmarks.filter(book => `${book.text} ${meaning(book)} ${book.note}`.toLowerCase().includes(wanted)).map(book => el('li', {},
      iconButton('sound', t('hear'), () => { voice.hush(); voice.say(book.text, target).catch(explain); }),
      el('button.entry', {type: 'button', onclick: () => edit(book)}, el('b', {lang: target}, book.text), el('span', {}, meaning(book)), book.note && el('small', {}, book.note)))));
  };
  search.oninput = draw;
  draw();
  return el('main.notebook', {}, el('header.head', {}, el('h1', {}, t('words')), stats.due > 0 && el('button.main', {onclick: reviewWords}, icon('cards'), count('due', stats.due, 'dueOne'))),
    el('form.ask', {onsubmit: async event => {
      event.preventDefault();
      const word = text.value.trim(), base = file.settings.base;
      if (!word) return;
      event.submitter.disabled = true;
      try { Object.assign(file, await post('bookmark', {text: word, [base]: (await post('translate', {text: word, from: target, to: base})).text})); repaint(); } catch (error) { explain(error); event.submitter.disabled = false; }
    }}, text, el('button.main', {}, icon('plus'), t('keep'))),
    bookmarks.length > 8 && search, bookmarks.length ? list : el('p.soft', {}, t('noWords')));
}

function edit(book) {
  const sense = el('input.field', {value: meaning(book), maxLength: 500}), note = el('input.field', {value: book.note, placeholder: t('note'), maxLength: 500});
  const act = async (path, body) => { try { Object.assign(file, await post(path, body)); closeSheet(); repaint(); } catch (error) { explain(error); } };
  openSheet(() => el('form.edit', {onsubmit: event => { event.preventDefault(); act('bookmark', {text: book.text, [lang]: sense.value, note: note.value}); }},
    el('h2', {lang: book.target}, book.text), sense, note, el('div.actions', {}, el('button.main', {}, t('keepIt')),
      el('button.quiet', {type: 'button', onclick: () => confirm(t('removeWord'), t('remove'), () => act('forget', {id: book.id}))}, icon('bin'), t('remove')))));
}

function reviewWords() {
  const today = new Date().toLocaleDateString('sv');
  cards(file.bookmarks.filter(book => book.due <= today).slice(0, 20).map(book => ({text: book.text, meaning: meaning(book), language: book.target,
    answer: async remembered => Object.assign(file, await post('recall', {id: book.id, remembered}))})), repaint);
}

/** Cards: the meaning first, the word on the back. Forgotten ones come again at the end. */
export function cards(list, finished = () => {}) {
  const deck = [...list];
  let shown = false;
  const next = remembered => {
    const card = deck.shift();
    if (!card.again) card.answer(remembered).catch(explain);
    if (!remembered) deck.push({...card, again: true});
    shown = false;
    if (deck.length) redraw(); else { closeSheet(); notice(t('cardsDone')); finished(); }
  };
  openSheet(() => {
    const {text, meaning, language} = deck[0];
    return el('div.card', {}, el('small', {}, String(deck.length)), el('p.front', {}, meaning), shown
      ? el('div', {}, el('p.back', {lang: language}, text), iconButton('sound', t('hear'), () => voice.say(text, language).catch(explain)),
        el('div.actions', {}, el('button', {onclick: () => next(false)}, t('forgot')), el('button.main', {onclick: () => next(true)}, icon('check'), t('knew'))))
      : el('div.actions', {}, el('button.main', {onclick: () => { shown = true; redraw(); voice.hush(); voice.say(text, language).catch(explain); }}, t('show'))));
  });
}

// ----- progress -----------------------------------------------------------------------------------

function progress() {
  const {stats, bookmarks, sessions, settings: {daily_goal: goal}} = file, best = Math.max(goal, ...stats.week.map(day => day.xp));
  const figure = (value, label) => el('div', {}, el('b', {}, value.toLocaleString(lang)), el('span', {}, t(label)));
  const bar = ({day, xp}) => {
    const node = el('div.bar', {title: `${xp} ${t('points')}`, className: xp >= goal ? 'bar full' : 'bar'}, el('b', {}, xp ? String(xp) : ''), el('i'), el('small', {}, new Date(day + 'T12:00').toLocaleDateString(lang, {weekday: 'short'})));
    node.style.setProperty('--part', xp / best);
    return node;
  };
  const week = el('div.week', {}, stats.week.map(bar));
  week.style.setProperty('--goal', goal / best);
  return el('main.progress', {}, el('h1', {}, t('progress')),
    el('div.figures', {}, figure(stats.streak, 'daysRow'), figure(stats.lessons, 'lessonsDone'), figure(bookmarks.length, 'wordsKept'), figure(stats.xp, 'points')),
    el('section.panel-card', {}, el('h2', {}, t('thisWeek')), week),
    el('section', {}, el('h2', {}, t('history')), past(sessions)),
    el('button.quiet', {onclick: () => download(`parliamo-${new Date().toLocaleDateString('sv')}.json`).catch(explain)}, icon('get'), t('exportAll')));
}

// ----- settings -----------------------------------------------------------------------------------

function settings() {
  const now = file.settings, row = (key, control) => el('section', {}, el('h3', {}, t(key)), control);
  const pick = (key, choices) => choice(t(key), choices, now[key], value => set({[key]: value}));
  const wishes = el('textarea.field', {rows: 3, maxLength: 1500, placeholder: t('wishesHint'), onchange: event => set({instructions: event.target.value})}, now.instructions);
  return el('div.settings', {}, el('h2', {}, t('settings')),
    row('language', choice(t('language'), Object.entries(NAMES), now.base, speak)),
    row('learnt', choice(t('learnt'), others(), now.target, value => set({target: value}))),
    row('level', choice(t('level'), ['A0', 'A1', 'A2', 'B1', 'B2'].map(code => [code, code === 'A0' ? t('A0') : code]), now.level, value => set({level: value}))),
    row('teacher', el('div.teachers', {}, Object.entries(talk.NAME).map(([code, name]) => el('button', {type: 'button', ariaPressed: String(code === now.teacher),
      onclick: async () => { await set({teacher: code}); voice.hush(); voice.say({fr: `Bonjour, je suis ${name} !`, en: `Hello, I’m ${name}!`, it: `Ciao, sono ${name}!`}[file.settings.target], file.settings.target).catch(explain); }}, portrait(code), name)))),
    row('rate', pick('speech_rate', [[1.2, t('slower')], [1, t('normal')], [.88, t('faster')]])),
    row('wait', pick('pause_ms', [500, 650, 900, 1400].map(value => [value, amount(value / 1000, 'second', 2)]))),
    row('goal', pick('daily_goal', [20, 30, 50, 100].map(value => [value, String(value)]))),
    el('label.switch', {}, t('aloud'), el('input', {type: 'checkbox', checked: now.auto_speak, onchange: event => set({auto_speak: event.target.checked})})),
    row('theme', choice(t('theme'), ['auto', 'light', 'sepia', 'dark'].map(name => [name, t(name)]), saved('theme', 'auto'), value => { save('theme', value); dress(); redraw(); })),
    row('wishes', wishes), el('details', {}, el('summary', {}, t('machine')), machine()));
}

const amount = (value, unit, digits = 1) => value.toLocaleString(lang, {style: 'unit', unit, unitDisplay: 'narrow', maximumFractionDigits: digits});

/** The microphone, the model and what the computer is doing. */
function machine() {
  const box = el('div'), {settings: now} = file;
  const list = (key, options, value, onchange) => el('label', {}, t(key), el('select.field', {onchange: event => onchange(event.target.value)},
    options.map(([code, label]) => el('option', {value: code, selected: code === value}, label))));
  Promise.all([get('health'), navigator.mediaDevices?.enumerateDevices().catch(() => []) ?? []]).then(([health, devices]) => {
    const {models, graphics, error, version} = health;
    box.replaceChildren(
      list('microphone', [['', t('standard')], ...devices.filter(({kind, deviceId}) => kind === 'audioinput' && deviceId && deviceId !== 'default').map(({deviceId, label}) => [deviceId, label || deviceId.slice(0, 8)])], now.mic_device, value => set({mic_device: value})),
      models.length ? list('model', models.map(({name, size}) => [name, `${name} · ${amount(size / 1e9, 'gigabyte')}`]), now.model, value => set({model: value})) : '',
      el('p', {}, error ? t(error, {model: now.model}) : graphics == null ? t('asleep') : graphics ? t('onGraphics', {n: graphics}) : t('onProcessor')), el('p', {}, `${t('private')} Parliamo ${version}`));
  }).catch(explain);
  return box;
}

function profiles() {
  const name = el('input.field', {placeholder: t('name'), maxLength: 40, required: true});
  const move = async id => { closeSheet(); await choose(id).catch(explain); follow(); location.hash = '#/'; render(); };
  return el('div.settings', {}, el('h2', {}, t('profiles')),
    el('div.people', {}, file.profiles.map(({id, name}) => el('button', {type: 'button', ariaPressed: String(id === file.profile.id), onclick: () => move(id)}, el('i', {}, name.slice(0, 1).toUpperCase()), name))),
    el('form.ask', {onsubmit: async event => { event.preventDefault(); try { await move((await post('profile', {name: name.value, base: lang})).id); } catch (error) { explain(error); } }}, name, el('button.main', {}, icon('plus'), t('create'))),
    el('button.quiet', {type: 'button', onclick: async () => { if (!name.value.trim()) return name.focus(); try { await post('rename', {name: name.value}); await load(); redraw(); } catch (error) { explain(error); } }}, t('rename')));
}

// ----- start --------------------------------------------------------------------------------------

// Earlier versions of the phone app open the help for a passage here.
if (location.hash.startsWith('#passage=')) location.replace('/ask.html' + location.search + location.hash);
dress();
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', dress);
addEventListener('hashchange', async () => { if (!location.hash.startsWith('#/talk/')) await load().catch(explain); render(); });
try {
  await load();
  follow();
  await render();
} catch (error) {
  explain(error);
}
