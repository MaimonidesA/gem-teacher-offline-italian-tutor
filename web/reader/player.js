// What is being read aloud: the recording or the device's own voice, and the word it has reached.
import * as library from './library.js';
import {on, platform} from './platform.js';
import {cover} from './covers.js';
import {saved, save, t} from './text.js';
import {notice} from './ui.js';

const LEAD = 20;                        // the eye likes to be this much (ms) ahead of the ear
const lines = new WeakMap();

/** state: idle, loading, playing or paused. `track` is null when the device's voice reads. */
export const now = {state: 'idle', book: null, pack: null, track: null, of: 0, ended: false, rate: saved('rate', 1)};
let clock = {at: 0, stamp: 0};          // the last position the player told, and when
let waiting = null;                     // the place to start at once its recording has arrived
let speech = null;                      // {chapter, pieces, index, word}
let run = 0;                            // counts the starts, so that late news of an earlier one is ignored

const watchers = new Set();
export const watch = fn => watchers.add(fn);
const change = state => {
  now.state = state;
  for (const fn of watchers) fn(now);
};

// ----- time ↔ word --------------------------------------------------------------------------------

/** [[ms, chapter, word]…] for every spoken word of a recording; word −1 while a chapter is announced. */
function timeline(pack, track) {
  if (!lines.has(track)) {
    const all = [];
    for (const [chapter, starts] of Object.entries(pack.times[track.id] ?? {}))
      starts.forEach((start, word) => { if (start >= 0) all.push([start * 10, Number(chapter), word]); });
    all.sort((a, b) => a[0] - b[0]);
    // What is said between two chapters announces the second one.
    for (let i = all.length - 1; i > 0; i--)
      if (all[i][1] !== all[i - 1][1]) all.splice(i, 0, [Math.min(all[i - 1][0] + 1200, all[i][0]), all[i][1], -1]);
    lines.set(track, all);
  }
  return lines.get(track);
}

/** The recording and the moment for a word, or for the next one that is spoken. */
function locate(book, pack, chapter, word) {
  let best = null;
  for (const track of book.tracks.filter(track => track.chapters.includes(chapter))) {
    timeline(pack, track).forEach(([ms, c, w], i, all) => {
      if (c === chapter && w >= word && (!best || w < best.word))
        best = {track, word: w, ms: word > 0 ? ms - 60 : i ? Math.max(all[i - 1][0], ms - 6000) : 0};
    });
  }
  return best && {...best, ms: Math.max(0, best.ms)};
}

export function position() {
  const run = now.state === 'playing' ? (performance.now() - clock.stamp) * now.rate : 0;
  return Math.min(now.of || Infinity, clock.at + run);
}

/** The chapter and word being heard; word −1 while a chapter is announced. */
export function spot() {
  if (speech) return {chapter: speech.chapter, word: speech.word};
  if (!now.track) return waiting && {chapter: waiting.chapter, word: waiting.word};
  return heard(position() + LEAD - saved('delay', 0) * now.rate);
}

/** What is said at a moment of this recording. */
function heard(ms) {
  const all = timeline(now.pack, now.track);
  let low = 0, high = all.length;
  while (low < high) {
    const middle = low + high >> 1;
    if (all[middle][0] <= ms) low = middle + 1; else high = middle;
  }
  return low ? {chapter: all[low - 1][1], word: all[low - 1][2]} : {chapter: now.track.chapters[0], word: -1};
}

// ----- playing ------------------------------------------------------------------------------------

/** The Android app plays a recording while it is still arriving: it needs the index in front, and a little more than the first words. */
const enough = (track, ms) => platform.android ? track.size * ((track.url.endsWith('.m4a') ? .05 : 0) + (ms / 1000 + 10) / track.seconds) + 150000 : Infinity;

/** Read from a word of a chapter. A recording that is not here yet is downloaded meanwhile. */
export async function play(book, chapter, word = 0) {
  halt();
  Object.assign(now, {book, track: null, of: 0});
  waiting = {chapter, word};
  change('loading');
  const mine = waiting;
  try {
    now.pack = await library.pack(book);
    if (waiting !== mine) return;
    if (!book.tracks?.some(track => track.chapters.includes(chapter))) return speak(chapter, word);
    const place = locate(book, now.pack, chapter, word);
    if (!place) {
      waiting = null;
      change('idle');
      return notice(t('noTime'));
    }
    Object.assign(mine, place);
    for (const track of ahead(place.track, 2)) library.get(track);
    await library.fetched(place.track, enough(place.track, place.ms));
    if (waiting === mine) await begin(place.track, place.ms);
  } catch (error) {
    if (waiting !== mine) return;
    waiting = null;
    change('idle');
    if (error.message !== 'stopped')
      notice(error.message === 'space' ? t('noSpace') : t('needNet'), t('retry'), () => { library.retry(); play(book, chapter, word); });
  }
}

const ahead = (track, count) => now.book.tracks.slice(now.book.tracks.indexOf(track) + 1).slice(0, count);
const name = track => `${run}/${now.book.id}/${track.id}`;

async function begin(track, ms) {
  const {book, pack} = now, image = await cover(book).image();
  waiting = null;
  Object.assign(now, {track, ended: false});
  clock = {at: ms, stamp: performance.now()};
  platform.play(book.tracks.map(track => ({id: name(track), file: track.sha, size: track.size, seconds: track.seconds, exact: book.voice === 'podcast', book: book.title,
    title: pack.chapter(track.chapters[0]).title})), book.tracks.indexOf(track), ms, now.rate, image);
}

on('audio', event => {
  const track = now.book?.tracks?.find(track => name(track) === event.id);
  if (!track || speech) return;
  if (event.state === 'error') {
    if (library.have(track)) {
      now.track = null;
      change('idle');
      return notice(t('noPlay'), t('retry'), () => play(now.book, track.chapters[0]));
    }
    const at = track === now.track ? spot() : {chapter: track.chapters[0], word: 0};       // the reader is ahead of the download
    return play(now.book, at.chapter, Math.max(0, at.word));
  }
  if (waiting) return;
  if (event.state === 'ended' && !alarm.minutes) alarm.until = 0;
  if (track !== now.track) for (const next of ahead(track, 2)) library.get(next);
  const guess = position(), same = track === now.track && now.state === 'playing' && event.state === 'playing';
  Object.assign(now, {track, of: event.of, ended: event.state === 'ended'});
  // Events arrive a little unevenly: ease towards them instead of jumping.
  clock = {at: same && Math.abs(event.at - guess) < 150 ? guess + (event.at - guess) * .2 : event.at, stamp: performance.now()};
  const state = event.state === 'playing' ? 'playing' : 'paused';
  if (!same || state !== now.state) change(state);
});

export function toggle() {
  if (now.state === 'playing') {
    clock = {at: position(), stamp: performance.now()};
    if (speech) { platform.quiet(); change('paused'); } else platform.pause();
  } else if (speech) say();
  else if (now.ended) play(now.book, (ahead(now.track, 1)[0] ?? now.track).chapters[0]);
  else if (now.track) platform.resume();
}

/** Stop and forget the place in the player; the place in the book is saved elsewhere. */
export function halt() {
  if (now.track) platform.stop();
  if (speech) platform.quiet();
  speech = waiting = now.track = null;
  run++;
  change('idle');
}

export function seek(ms) {
  if (!now.track) return;
  clock = {at: Math.max(0, Math.min(ms, now.of)), stamp: performance.now()};
  if (!library.have(now.track)) {
    const {chapter, word} = heard(ms);
    play(now.book, chapter, Math.max(0, word));
  } else if (now.ended) begin(now.track, clock.at); else platform.seek(clock.at);
}

export function jump(seconds) {
  if (!speech) return seek(position() + seconds * 1000);
  speech.index = Math.max(0, Math.min(speech.pieces.length - 1, speech.index + Math.sign(seconds)));
  say();
}

export function setRate(rate) {
  clock = {at: position(), stamp: performance.now()};
  now.rate = rate;
  save('rate', rate);
  if (speech && now.state === 'playing') say(); else platform.speed(rate);
}

let alarm = {minutes: -1, until: 0};

/** Stop after some minutes, or with 0 at the end of this recording. Negative: keep reading. */
export function sleep(minutes) {
  alarm = {minutes, until: minutes > 0 ? Date.now() + minutes * 60000 : minutes ? 0 : Infinity};
  platform.sleep(minutes);
}

/** The timer that is running, or −1. */
export const sleeping = () => alarm.until > Date.now() ? alarm.minutes : -1;

// ----- the device's own voice, for books without a recording --------------------------------------

/** Sentences with their first word, and another voice for what is said between quotation marks. */
function pieces(text) {
  const all = [];
  let word = 0, quoted = false;
  for (const part of text.match(/[^.!?…«»“”\n]*(?:[.!?…]+[»”’)]*|[«»“”]|\n+|$)\s*/g)) {
    if (/[\p{L}\p{N}]/u.test(part)) all.push({text: part, word, voice: quoted ? 1 : 0});
    word += (part.match(/\S+(?=\s)/g) ?? []).length;
    if (/[«“]\s*$/.test(part)) quoted = true;
    if (/[»”]|\n/.test(part)) quoted = false;
  }
  return all;
}

function speak(chapter, word) {
  const all = pieces(now.pack.chapter(chapter).text);
  waiting = null;
  speech = {chapter, pieces: all, index: Math.max(0, all.findLastIndex(piece => piece.word <= word)), word};
  say();
}

function say() {
  const {text, word, voice} = speech.pieces[speech.index];
  speech.word = word;
  platform.speak(text, now.book.language, voice, voice ? 1.08 : 1, now.rate);
  change('playing');
}

on('speech', event => {
  if (!speech) return;
  if (event.state === 'word') {
    const piece = speech.pieces[speech.index];
    speech.word = piece.word + (piece.text.slice(0, event.offset).match(/\S+(?=\s)/g) ?? []).length;
  } else if (event.state === 'ended') {
    if (++speech.index < speech.pieces.length) return say();
    const {chapters} = now.pack, next = chapters[chapters.findIndex(c => c.number === speech.chapter) + 1];
    if (next) speak(next.number, 0); else halt();
  } else if (event.state === 'paused') {
    change('paused');
  } else {
    halt();
    notice(t(event.state === 'missing' ? 'noVoice' : 'noPlay'), t('getVoice'), () => platform.voices());
  }
});
