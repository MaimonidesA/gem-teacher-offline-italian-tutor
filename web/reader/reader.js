// A chapter on the page: its text, the word being read, and the controls.
import * as library from './library.js';
import {platform} from './platform.js';
import * as player from './player.js';
import {clock, lang, save, saved, t} from './text.js';
import {tips} from './tips.js';
import {bind, choice, closeSheet, el, icon, iconButton, openSheet, put, refresh} from './ui.js';

const {now} = player;
const COLORS = ['#ffb224', '#ff7a59', '#4c9aff', '#35b57c', '#b07cff', '#ef6aa8', '#2bb8c4', '#a08a5c'];
const LETTER = /[\p{L}\p{N}]/u;
let view = null;                        // the chapter on the page

export const place = book => saved('place:' + book.id) ??
  (saved('position:' + book.id) ? {chapter: saved('position:' + book.id).chapterNumber ?? 1, word: 0, at: 0} : null);

export function screen(book, number, go) {
  view = null;
  const page = el('main.page', {}, el('p.wait', {}, t('loading')));
  library.pack(book).then(pack => page.isConnected && page.replaceChildren(...chapter(book, pack, number, go)), () =>
    page.replaceChildren(el('div.empty', {}, el('p', {}, t('needNet')),
      el('button.main', {onclick: () => { library.retry(); page.replaceWith(screen(book, number, go)); }}, t('retry')))));
  return [page, dock(book, number)];
}

function chapter(book, pack, number, go) {
  const {text, title} = pack.chapter(number), at = pack.chapters.findIndex(c => c.number === number);
  const nodes = text.split('\n\n').map(p => el(LETTER.test(p) ? 'p' : 'p.break', {}, p));
  let total = 0;
  const firsts = nodes.map(node => (total += node.textContent.match(/\S+/g).length) - node.textContent.match(/\S+/g).length);
  const glow = el('i.glow', {hidden: true}), article = el('article.text', {lang: book.language, onclick: tapped}, glow, ...nodes);
  view = {book, pack, number, go, nodes, firsts, total, glow, article, words: new Map(), follow: !hears(book) || hears(book, number), word: -1, voices: pack.chapter(number).voices ?? []};

  const near = place(book);
  requestAnimationFrame(() => {
    refresh();
    if (hears(book, number)) {
      if (player.spot().word < 0) scrollTo(0, 0);
      return frame();
    }
    if (near?.chapter !== number) return void scrollTo(0, 0);
    if (near.word) show(near.word, true); else scrollTo(0, 0);
  });
  const next = pack.chapters[at + 1], volume = !next && library.nextVolume(book), {teacher} = platform.about();
  return [
    el('header.title', {}, el('small', {}, t('chapter', {n: pack.chapters[at].label ?? number})), el('h1', {lang: book.language}, title), tip(book, pack.chapters[at].label ?? number)),
    article,
    teacher && lang !== book.language && el('button.discuss', {onclick: () => discuss(teacher, book, title)}, icon('chat'), t('talkAbout')),
    el('nav.turn', {}, at > 0 && el('button', {onclick: () => go('read', book.id, pack.chapters[at - 1].number)}, icon('up'), t('previous')),
      next ? el('button.main', {onclick: () => go('read', book.id, next.number)}, t('next'), icon('next'))
        : volume ? el('button.main', {onclick: () => go('book', volume.id)}, t('nextVolume'), icon('next')) : el('p', {}, t('finished'))),
  ];
}

/** Talk with the teacher about the end of the chapter, as much of it as the teacher can keep in mind. */
function discuss(teacher, book, title) {
  let from = view.nodes.length, length = 0;
  while (from > 0 && (length += view.nodes[from - 1].textContent.length) < 2800) from--;
  const page = view.nodes.slice(from).map(node => node.textContent).join('\n');
  if (now.state === 'playing') player.toggle();
  platform.open(`${teacher}/?theme=${saved('theme', 'auto')}#/book/${[book.language, `${book.title} · ${title}`, page].map(encodeURIComponent).join('/')}`);
}

/** One expression worth knowing from the chapter. */
function tip(book, number) {
  const [term, french, other] = book.series === 'hpmor' && tips[book.language]?.[number - 1] || [];
  return term && lang !== book.language && el('details.tip', {},
    el('summary', {}, t('tip'), ' · ', el('b', {lang: book.language}, term)), el('p', {}, lang === 'fr' ? french : other));
}

// ----- the word being read ------------------------------------------------------------------------

const words = i => view.words.get(i) ?? view.words.set(i, [...view.nodes[i].textContent.matchAll(/\S+/g)]).get(i);

function box(word) {
  const i = view.firsts.findLastIndex(first => first <= word), found = words(i)[word - view.firsts[i]], range = document.createRange();
  if (!found) return null;
  const letters = found[0].match(/[\p{L}\p{N}](?:.*[\p{L}\p{N}])?/u) ?? {index: 0, 0: found[0]};
  range.setStart(view.nodes[i].firstChild, found.index + letters.index);
  range.setEnd(view.nodes[i].firstChild, found.index + letters.index + letters[0].length);
  return range.getClientRects()[0];
}

function show(word, still) {
  const spot = box(word), home = view.article.getBoundingClientRect();
  if (!spot) return;
  const {glow} = view, top = spot.top - home.top, voice = speaker(word);
  glow.style.transitionDuration = still || glow.hidden || Math.abs(top - view.top) > 4 ? '0s' : '';
  glow.style.setProperty('--voice', voice?.color ?? COLORS[0]);
  Object.assign(glow.style, {width: spot.width + 10 + 'px', height: spot.height + 'px', transform: `translate(${spot.left - home.left - 5}px, ${top}px)`});
  glow.hidden = false;
  Object.assign(view, {word, top});
  if (view.follow && (still || spot.top < 90 || spot.top > innerHeight * .56))
    scrollTo({top: scrollY + spot.top - innerHeight * .28, behavior: still || Math.abs(spot.top) > 3 * innerHeight ? 'instant' : 'smooth'});
}

/** Who says a word: only named characters, each with a colour. */
function speaker(word) {
  const voice = view.voices.findLast(([first]) => first <= word)?.[1], cast = Object.keys(view.pack.cast ?? {});
  return cast.includes(voice) ? {name: view.pack.cast[voice], color: COLORS[(cast.indexOf(voice) + 1) % COLORS.length]} : null;
}

let running = false;
function frame() {
  running = false;
  if (!view?.article.isConnected || now.book?.id !== view.book.id) return;
  const spot = player.spot();
  if (spot && spot.chapter !== view.number) {
    view.glow.hidden = true;
    if (view.follow && now.state === 'playing') view.go('read', view.book.id, spot.chapter, true);
  } else if (spot?.word >= 0 && spot.word !== view.word) {
    show(spot.word);
    refresh();
  }
  if (spot && now.state === 'playing') {
    remember(spot.chapter, Math.max(0, spot.word));
    running = true;
    requestAnimationFrame(frame);
  }
}
player.watch(() => { refresh(); if (!running) frame(); });

let told = 0;
function remember(chapter, word) {
  if (Date.now() - told < 2000) return;
  told = Date.now();
  save('place:' + (view?.book ?? now.book).id, {chapter, word, at: told});     // no view while the page turns
}

/** Someone who scrolls is looking for something: stop following the voice. */
for (const type of ['wheel', 'touchmove']) addEventListener(type, event => {
  if (!view?.follow || now.state !== 'playing' || event.target.closest?.('.dock, dialog')) return;
  view.follow = false;
  refresh();
}, {passive: true});
addEventListener('scroll', () => {
  if (!view?.article.isConnected || now.state === 'playing') return;
  const first = view.nodes.findIndex(node => node.getBoundingClientRect().bottom > 100);
  if (first >= 0) remember(view.number, view.firsts[first]);
}, {passive: true});
addEventListener('resize', () => { if (view?.word >= 0 && !view.glow.hidden) show(view.word, true); });

// ----- tapping and selecting ----------------------------------------------------------------------

function wordAt(node, offset) {
  const i = view.nodes.indexOf(node.parentNode);
  if (i < 0) return -1;
  const at = words(i).findIndex(word => word.index + word[0].length >= offset);
  return at < 0 ? -1 : view.firsts[i] + at;
}

function tapped({clientX, clientY}) {
  if (!getSelection().isCollapsed) return;
  const caret = document.caretPositionFromPoint?.(clientX, clientY), range = caret ? null : document.caretRangeFromPoint?.(clientX, clientY);
  const word = wordAt(caret?.offsetNode ?? range?.startContainer ?? document, caret?.offset ?? range?.startOffset);
  const spot = word >= 0 && box(word);
  if (spot && clientX > spot.left - 14 && clientX < spot.right + 14) listen(word);
}

function listen(word) {
  view.follow = true;
  player.play(view.book, view.number, word);
}

document.addEventListener('selectionchange', () => {
  const selection = getSelection(), text = selection.toString().trim(), old = document.querySelector('.selection');
  if (!text || !view?.article.contains(selection.anchorNode)) return old?.remove();
  if (old) return;
  const act = (label, fn) => el('button', {type: 'button', onpointerdown: event => event.preventDefault(), onclick: () => { fn(whole(), getSelection().toString().trim()); getSelection().empty(); }}, label);
  const {teacher} = platform.about();
  document.body.append(el('div.selection', {role: 'toolbar'},
    act(t('here'), range => listen(Math.max(0, wordAt(range.startContainer, range.startOffset + 1)))),
    act(t('translate'), (range, text) => platform.translate(text)),
    teacher && act(t('askTeacher'), (range, text) => ask(teacher, text, range))));
});

/** Extend the selection to whole words. */
function whole() {
  const range = getSelection().getRangeAt(0), {startContainer: first, endContainer: last} = range, letter = (node, at) => /[\p{L}\p{N}]/u.test(node.data?.[at] ?? '');
  while (letter(first, range.startOffset) && letter(first, range.startOffset - 1)) range.setStart(first, range.startOffset - 1);
  while (letter(last, range.endOffset - 1) && letter(last, range.endOffset)) range.setEnd(last, range.endOffset + 1);
  return range;
}

/** The teacher explains the chosen words, with the paragraphs around them in view. */
function ask(teacher, passage, range) {
  const at = view.nodes.indexOf(range.startContainer.parentNode.closest('p')), context = view.nodes.slice(Math.max(0, at - 3), at + 3).map(node => node.textContent).join('\n');
  const address = `${teacher}/ask.html?learn=${view.book.language}&support=${lang}&theme=${saved('theme', 'auto')}#${new URLSearchParams({passage: passage.slice(0, 1200), context: context.slice(0, 3500)})}`;
  if (now.state === 'playing') player.toggle();
  if (platform.android) platform.open(address); else openSheet(() => el('iframe.asking', {src: address, title: t('askTeacher')}));
}

// ----- controls -----------------------------------------------------------------------------------

/** What is heard, if it is this book and, when given, this chapter. */
const hears = (book, chapter) => now.book?.id === book.id && now.state !== 'idle' && (!chapter || player.spot()?.chapter === chapter);

export function playButton(book, start, chapter) {
  const mine = () => hears(book, chapter);
  return bind(el('button.play', {type: 'button', onclick: () => mine() && ['playing', 'paused'].includes(now.state) ? player.toggle() : start()}), button => {
    const state = mine() ? now.state : 'idle', part = state === 'loading' && arriving();
    put(button, state === 'playing' ? 'pause' : state === 'loading' ? 'loading' : 'play',
      state === 'loading' ? el('i.ring') : icon(state === 'playing' ? 'pause' : 'play'));
    button.ariaLabel = t(state === 'playing' ? 'pause' : 'play');
    button.style.setProperty('--part', part || 0);
  });
}

/** How much of the recording being fetched has arrived, from 0 to 1. */
function arriving() {
  const track = now.book?.tracks?.find(track => library.progress(track) != null);
  return track ? library.progress(track) / track.size : 0;
}

function dock(book, number) {
  const mine = () => hears(book, number);
  const start = () => {                 // the text may still be on its way
    const near = place(book);
    if (view) view.follow = true;
    player.play(book, number, near?.chapter === number ? near.word : 0);
  };
  let held = false;
  const seek = el('input.seek', {type: 'range', min: 0, max: 1000, value: 0, ariaLabel: t('listen'), oninput: () => { held = true; line(); },
    onchange: () => { held = false; if (view) view.follow = true; player.seek(seek.value / 1000 * now.of); }});
  const from = el('span'), to = el('span'), who = el('span.who');
  const line = () => {
    const at = held ? seek.value / 1000 * now.of : player.position();
    if (!held) seek.value = now.of ? at / now.of * 1000 : 0;
    seek.style.setProperty('--at', seek.value / 10 + '%');
    from.textContent = clock(at);
    to.textContent = '−' + clock(now.of - at);
  };
  return el('div.dock', {},
    bind(el('button.follow', {type: 'button', onclick: () => { view.follow = true; view.word = -1; frame(); refresh(); }}, icon('follow'), t('follow')),
      button => { button.hidden = !(view && !view.follow && hears(book) && now.state === 'playing'); }),
    bind(el('div.time', {}, from, seek, to), row => { row.hidden = !(mine() && now.track && now.of); if (!row.hidden) line(); }),
    el('div.buttons', {},
      bind(el('button.chip', {type: 'button', title: t('speed'), onclick: speeds}), chip => { chip.textContent = now.rate.toLocaleString(lang) + '×'; }),
      iconButton('back', t('back'), () => player.jump(-15)), playButton(book, start, number), iconButton('ahead', t('ahead'), () => player.jump(15)),
      bind(iconButton('moon', t('sleep'), timer), button => { button.ariaPressed = String(player.sleeping() >= 0); })),
    bind(who, () => {
      const voice = view && mine() && view.word >= 0 && !view.glow.hidden ? speaker(view.word) : null;
      who.textContent = voice?.name ?? '';
      who.style.setProperty('--voice', voice?.color ?? 'transparent');
    }));
}

function speeds() {
  openSheet(() => el('div', {}, el('h2', {}, t('speed')), choice(t('speed'), [.7, .8, .9, 1, 1.1, 1.25, 1.5].map(rate => [rate, rate.toLocaleString(lang) + '×']), now.rate,
    rate => { player.setRate(rate); closeSheet(); refresh(); })));
}

function timer() {
  const row = values => choice(t('sleep'), values, player.sleeping(), minutes => { player.sleep(minutes); closeSheet(); refresh(); });
  openSheet(() => el('div', {}, el('h2', {}, t('sleep')), row([[-1, t('sleepOff')], [0, t('sleepEnd')]]), row([10, 20, 30, 45, 60].map(n => [n, n + '\u00a0min']))));
}
