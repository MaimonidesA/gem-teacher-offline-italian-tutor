// The screens around the text: first visit, shelf, book page and settings.
import {cover} from './covers.js';
import {readEpub} from './epub.js';
import * as library from './library.js';
import {on, platform} from './platform.js';
import * as player from './player.js';
import * as reader from './reader.js';
import {NAMES, lang, length, save, saved, setLang, size, t} from './text.js';
import {bind, choice, closeSheet, confirm, dress, el, forget, icon, iconButton, notice, openSheet, put, redraw, refresh} from './ui.js';

const LANGUAGES = [['fr', 'FR'], ['en', 'EN'], ['it', 'IT']];
const root = document.getElementById('app');
const learning = () => saved('learn') ?? (lang === 'it' ? 'en' : 'it');

// ----- getting around -----------------------------------------------------------------------------

function go(kind, id, chapter, replace) {
  const hash = '#/' + [kind, id, chapter].filter(part => part != null).join('/');
  if (replace) { history.replaceState(null, '', hash); render(); } else location.hash = hash;
}

function render() {
  const [, kind, id, chapter] = location.hash.split('/'), book = library.book(id), stay = root.dataset.at === location.hash ? scrollY : 0;
  forget();
  root.dataset.at = location.hash;
  document.documentElement.lang = lang;
  root.replaceChildren(...!saved('learn') ? welcome() : book && kind === 'read' ? [bar(book), ...reader.screen(book, Number(chapter), go)]
    : book && kind === 'book' ? [bar(), details(book), mini()] : [bar(), shelf(), mini()]);
  if (kind !== 'read') scrollTo(0, stay);
  document.title = book ? `${book.title} · Parliamo` : 'Parliamo';
}
addEventListener('hashchange', () => { closeSheet(); render(); });

/** The Android back button. Returns false on the first screen, where it leaves the app. */
window.onBack = () => {
  if (closeSheet()) return true;
  const [, kind, id] = location.hash.split('/');
  if (kind !== 'read' && kind !== 'book') return false;
  go(kind === 'read' ? 'book' : '', kind === 'read' ? id : null, null, true);
  return true;
};

function speak(language) {
  setLang(language);
  render();
  redraw();
}

function bar(book) {
  const {teacher} = platform.about();
  return el('header.bar', {},
    location.hash.length > 2 ? iconButton('up', t(book ? 'chapters' : 'library'), window.onBack) : el('span.logo', {}, el('img', {src: 'icon.svg', alt: ''}), 'Parliamo'),
    el('span.grow'),
    book ? iconButton('list', t('chapters'), () => go('book', book.id)) : choice(t('iSpeak'), LANGUAGES, lang, speak),
    teacher && iconButton('chat', t('openTeacher'), () => visit(teacher)),
    iconButton('gear', t('settings'), () => openSheet(settings)));
}

// ----- first visit --------------------------------------------------------------------------------

function welcome() {
  const learn = {fr: ['it', 'en'], en: ['it'], it: ['en']}[lang];
  return [el('main.welcome', {}, el('img.big', {src: 'icon.svg', alt: ''}), el('h1', {}, 'Parliamo'), el('p', {}, t('welcome')),
    el('h2', {}, t('iSpeak')), choice(t('iSpeak'), Object.entries(NAMES), lang, speak),
    el('h2', {}, t('iLearn')), learn.map(language => el('button.learn', {type: 'button', onclick: () => { save('learn', language); render(); }},
      el('b', {}, NAMES[language]), el('span', {}, t('start')), icon('next'))))];
}

// ----- shelf --------------------------------------------------------------------------------------

function shelf() {
  const books = library.books(learning()), series = books.filter(book => book.series), others = books.filter(book => !book.series);
  const last = books.filter(book => reader.place(book)).sort((a, b) => reader.place(b).at - reader.place(a).at)[0];
  const card = book => el('a.book', {href: '#/book/' + book.id}, cover(book).node());
  return el('main.shelf', {},
    choice(t('iLearn'), ['it', 'en'].map(language => [language, NAMES[language]]), learning(), language => { save('learn', language); render(); }),
    outdated() && el('p.update', {}, t('update'), el('button', {onclick: () => platform.open(library.app.url)}, t('getUpdate'))),
    last && bind(resume(last), card => { card.hidden = player.now.book === last && player.now.state !== 'idle'; }),
    series.length > 0 && el('section', {}, el('h2', {lang: learning()}, series[0].seriesTitle), el('div.books', {}, series.map(card))),
    el('section', {}, series.length > 0 && el('h2', {}, t('otherBooks')), el('div.books', {}, others.map(card),
      el('button.book.add', {type: 'button', onclick: add}, icon('plus'), t('addBook')))));
}

const newer = (a, b) => a.localeCompare(b, 'en', {numeric: true}) > 0;
const outdated = () => platform.android && library.app.version && newer(library.app.version, platform.about().version);

function resume(book) {
  const {chapter, word} = reader.place(book), entry = book.chapters.find(([number]) => number === chapter) ?? book.chapters[0];
  const open = () => go('read', book.id, entry[0]);
  return el('section.resume', {}, el('button.open', {type: 'button', onclick: open}, cover(book).node(),
    el('span', {}, el('small', {}, t('resume')), el('b', {lang: book.language}, entry[2] ?? entry[1]), el('span', {}, `${t('chapter', {n: entry[1]})} · ${book.title}`))),
    reader.playButton(book, () => { open(); player.play(book, entry[0], word); }));
}

async function add() {
  const file = await platform.pick();
  if (!file) return;
  notice(t('adding'));
  try {
    const {chapters, language, ...about} = await readEpub(file);
    const text = JSON.stringify(chapters), hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
    const id = 'local-' + [...new Uint8Array(hash).slice(0, 12)].map(byte => byte.toString(16).padStart(2, '0')).join('');
    await library.addImport({id, ...about, language: ['it', 'en'].includes(language) ? language : learning(),
      chapters: chapters.map(({number, title}) => [number, number, title])}, {chapters});
    go('book', id);
  } catch (error) {
    console.error(error);
    notice(t('addFailed'));
  }
}

// ----- one book -----------------------------------------------------------------------------------

function details(book) {
  const place = reader.place(book), total = library.seconds(book), first = book.chapters[0][0];
  return el('main.details', {},
    el('section.top', {}, cover(book).node(), el('div', {}, el('h1', {lang: book.language}, book.title), el('p', {}, book.author),
      el('p.kind', {}, t(book.voice ?? 'deviceVoice', {who: book.reader}), total > 0 && ` · ${length(total)}`),
      el('div.actions', {}, reader.playButton(book, () => { go('read', book.id, place?.chapter ?? first); player.play(book, place?.chapter ?? first, place?.word ?? 0); }),
        el('button.main', {onclick: () => go('read', book.id, place?.chapter ?? first)}, t(place ? 'resume' : 'read'))))),
    bind(el('div.offline'), box => offline(box, book)),
    el('h2', {}, t('chapters')),
    el('ol.chapters', {}, book.chapters.map(chapter => row(book, chapter, place))),
    book.credit && el('p.credit', {}, book.credit[['fr', 'en', 'it'].indexOf(lang)]),
    book.own && el('button.quiet', {onclick: async () => { player.halt(); await library.forget(book); go(''); }}, t('removeBook')));
}

/** One button: get everything, stop, or free the space. */
function offline(box, book) {
  const {tracks} = book, missing = library.missing(book), busy = missing.some(track => library.progress(track) != null);
  if (!tracks?.length) return;
  const left = size(library.bytes(missing)), all = tracks.reduce((sum, track) => sum + track.size, 0), free = t('free', {size: size(all)});
  if (!missing.length) put(box, 'all' + lang, icon('check'), el('span', {}, t('offline')),
    el('button.quiet', {onclick: () => confirm(t('freeAsk'), free, () => { player.halt(); library.free(book); })}, free));
  else if (busy) {
    put(box, 'busy' + lang, el('i.bar'), el('span'), el('button.quiet', {onclick: () => library.stopAll(book)}, t('stop')));
    box.firstChild.style.setProperty('--part', 1 - library.bytes(missing) / all);
    box.children[1].textContent = library.problem ? t(library.problem === 'space' ? 'noSpace' : 'offlineNow') : t('left', {size: left});
  } else put(box, 'get' + left + lang, el('button', {onclick: () => library.getAll(book)}, icon('get'), `${t('getAll')} · ${left}`));
}

function row(book, [number, label, title], place) {
  const tracks = (book.tracks ?? []).filter(track => track.chapters.includes(number));
  const seconds = tracks.reduce((sum, track) => sum + track.seconds / track.chapters.length, 0);
  return el('li', {}, el('a', {href: `#/read/${book.id}/${number}`, ariaCurrent: String(place?.chapter === number)}, el('i', {}, String(label)),
    el('span', {lang: book.language}, title), seconds > 0 && el('small', {}, length(seconds))),
    tracks.length > 0 && bind(el('button.state', {type: 'button', onclick: () => tracks.forEach(track => library.get(track, true))}), button => {
      const ready = tracks.every(library.have), busy = !ready && tracks.some(track => library.progress(track) != null);
      put(button, ready ? 'ready' : busy ? 'busy' : 'get', ready ? icon('check') : busy ? el('i.ring') : icon('get'));
      button.disabled = ready || busy;
      button.ariaLabel = t(ready ? 'offline' : busy ? 'loading' : 'getUpdate');
      if (busy) button.style.setProperty('--part', tracks.reduce((sum, track) => sum + (library.have(track) ? track.size : library.progress(track) ?? 0), 0)
        / tracks.reduce((sum, track) => sum + track.size, 0));
    }));
}

/** What is playing, on every screen but its own. */
function mini() {
  return bind(el('div.mini'), box => {
    const {book, state} = player.now, spot = player.spot();
    box.hidden = !book || state === 'idle' || !spot;
    if (box.hidden) return;
    const entry = book.chapters.find(([number]) => number === spot.chapter);
    put(box, `${book.id} ${spot.chapter} ${lang}`, el('button.open', {type: 'button', onclick: () => go('read', book.id, player.spot().chapter)}, cover(book).node(),
      el('span', {}, el('b', {lang: book.language}, entry?.[2]), el('small', {}, book.title))), reader.playButton(book, () => {}));
  });
}

// ----- settings -----------------------------------------------------------------------------------

/** The teacher's pages, in the colours of this app. */
const visit = teacher => platform.open(`${teacher}/?theme=${saved('theme', 'auto')}`);

function settings() {
  const {teacher, version} = platform.about(), again = change => value => { change(value); style(); redraw(); };
  const slider = (key, fallback, range, unit) => el('label', {}, t(key), el('output', {}, saved(range.key, fallback) + unit), el('input', {type: 'range', ...range, value: saved(range.key, fallback),
    oninput: event => { save(range.key, Number(event.target.value)); event.target.previousSibling.textContent = event.target.value + unit; style(); }}));
  return el('div.settings', {}, el('h2', {}, t('settings')),
    el('h3', {}, t('iSpeak')), choice(t('iSpeak'), Object.entries(NAMES), lang, speak),
    el('h3', {}, t('theme')), choice(t('theme'), ['auto', 'light', 'sepia', 'dark'].map(name => [name, t(name)]), saved('theme', 'auto'), again(value => save('theme', value))),
    slider('textSize', 20, {key: 'size', min: 15, max: 34, step: 1}, ''),
    slider('delay', 0, {key: 'delay', min: 0, max: 500, step: 20}, ' ms'),
    platform.android && el('section', {}, el('h3', {}, t('computer')), teacher
      ? el('div.actions', {}, el('button.main', {onclick: () => visit(teacher)}, t('openTeacher')),
        el('button.quiet', {onclick: async () => { platform.unpair(); await platform.remove('personal'); await library.load(); render(); redraw(); }}, t('unlink')))
      : el('p', {}, t('computerHow'))),
    !platform.android && /Android/.test(navigator.userAgent) && el('a.main', {href: '/phone.html'}, t('installApp')),
    el('details', {}, el('summary', {}, t('about')), el('p', {}, `Parliamo ${version}`),
      library.credits().map(line => el('p', {}, line[['fr', 'en', 'it'].indexOf(lang)]))));
}

function style() {
  const dark = dress();
  document.documentElement.style.setProperty('--size', saved('size', 20) + 'px');
  const color = getComputedStyle(document.body).backgroundColor, [r, g, b] = color.match(/\d+/g);
  document.querySelector('meta[name=theme-color]').content = color;
  platform.theme(dark, '#' + [r, g, b].map(value => Number(value).toString(16).padStart(2, '0')).join(''));
}
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', style);

/** A code scanned on the computer: linked only when the reader confirms that both screens agree. */
function pairing() {
  const offer = platform.offer();
  if (!offer) return;
  if (offer.invalid) { platform.pair(''); return notice(t('pairBad')); }
  const answer = async code => { platform.pair(code); closeSheet(); if (code) { await library.start(); render(); } };
  openSheet(() => el('div', {}, el('h2', {}, t('pairTitle')), el('p', {}, offer.origin.replace('https://', '')), el('p.code', {}, offer.code), el('p', {}, t('pairCheck')),
    el('div.actions', {}, el('button.main', {onclick: () => answer(offer.code)}, t('pairYes')), el('button.quiet', {onclick: () => answer('')}, t('cancel')))));
}

on('pair', pairing);
on('away', () => notice(t('away')));
player.watch(refresh);
library.watch(event => { if (event.type === 'library' || event.type === 'files') render(); else refresh(); });
style();
await library.start();
render();
pairing();
if (!platform.android) navigator.serviceWorker?.register('sw.js');
