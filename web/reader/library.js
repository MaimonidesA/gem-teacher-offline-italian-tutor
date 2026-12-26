// The books, what is already on this device, and the downloads.
import {json, on, platform} from './platform.js';
import {save, saved} from './text.js';

const PUBLIC = 'library', PERSONAL = 'personal';
let shelves = [], files = {}, parts = {};
const wanted = new Map();               // sha → bytes so far, for every download asked for
const packs = new Map();                // the texts opened last
const watchers = new Set();
export let problem = null;              // why downloads wait: 'network', 'space' or nothing
export let app = {};                    // the newest published version of the app

/** Call `fn(event)` whenever the books or the downloads change. */
export const watch = fn => watchers.add(fn);
const tell = event => { for (const fn of watchers) fn(event); };

export async function load() {
  ({files, parts} = await platform.inventory());
  const list = name => name in files ? json(platform.file(name)).catch(() => null) : null;
  const [inside, newer, personal] = await Promise.all([json(platform.library), list(PUBLIC), list(PERSONAL)]);
  const main = newer?.updated > inside.updated ? newer : inside;
  app = main.app ?? {};
  shelves = [main.books.map(book => ({...book, base: main.base})), (personal?.books ?? []).map(book => ({...book, base: personal.base})),
    saved('imports', [])];
  for (const id of saved('wanted', [])) if (book(id)) getAll(book(id));
  return main.list;
}

/** Look for new books, here and on the paired computer. The page works meanwhile. */
export async function start() {
  const list = await load();
  if (list) platform.refresh(list, PUBLIC);
  const {teacher} = platform.about();
  if (platform.android && teacher) platform.refresh(teacher + '/library/library.json', PERSONAL);
}
on('library', async event => { if (event.changed) { await load(); tell(event); } });
on('files', async event => { await load(); tell(event); });

// ----- books --------------------------------------------------------------------------------------

/** Every book once. The same book on the computer is taken only if it has more recordings than the public one. */
function all() {
  const found = new Map();
  for (const book of shelves.flat()) if (!found.has(book.id) || (book.tracks ?? []).length > (found.get(book.id).tracks ?? []).length) found.set(book.id, book);
  return [...found.values()];
}
export const books = language => all().filter(book => book.language === language);
export const book = id => all().find(book => book.id === id);
export const nextVolume = book => books(book.language).find(other => book.series && other.series === book.series && other.volume === book.volume + 1);
const OFL = 'Literata © The Literata Project Authors, SIL Open Font License 1.1.';
export const credits = () => [...new Map(shelves.flat().filter(book => book.credit).map(book => [book.credit[0], book.credit])).values(), [OFL, OFL, OFL]];
export const seconds = book => (book.tracks ?? []).reduce((sum, track) => sum + track.seconds, 0);

/** The text of a book and its word times; downloaded the first time. */
export async function pack(book) {
  if (!packs.has(book.id)) {
    packs.set(book.id, (async () => {
      if (book.text) await fetched(book.text);
      const pack = await json(platform.file(book.text?.sha ?? book.id));
      pack.chapter = number => pack.chapters.find(chapter => chapter.number === number) ?? pack.chapters[0];
      return pack;
    })());
    packs.get(book.id).catch(() => packs.delete(book.id));
    if (packs.size > 3) packs.delete(packs.keys().next().value);
  }
  return packs.get(book.id);
}

/** Resolves once a file is on this device, or at least its first `bytes`. */
export function fetched(item, bytes = Infinity) {
  return new Promise((done, fail) => {
    if (have(item)) return done();
    const wait = event => {
      if (event.sha !== item.sha || event.state === 'loading' && !(event.bytes >= bytes)) return;
      watchers.delete(wait);
      event.state === 'ready' || event.state === 'loading' ? done() : fail(new Error(event.state));
    };
    watch(wait);
    get(item, true);
  });
}

/** Keep a book the reader brought: on the computer for every device at home, elsewhere on this device. */
export async function addImport(book, pack) {
  if (platform.add) await platform.add(book, pack);
  else {
    await platform.write(book.id, JSON.stringify(pack));
    save('imports', [...saved('imports', []).filter(other => other.id !== book.id), {...book, own: true}]);
  }
  packs.delete(book.id);
  await load();
}

// ----- downloads ----------------------------------------------------------------------------------

export const have = item => item.sha in files;
export const progress = item => wanted.get(item.sha);
export const missing = book => (book.tracks ?? []).filter(track => !have(track));
export const bytes = tracks => tracks.reduce((sum, track) => sum + track.size - (wanted.get(track.sha) ?? parts[track.sha] ?? 0), 0);

export function get(item, urgent = false) {
  if (have(item)) return;
  wanted.set(item.sha, parts[item.sha] ?? wanted.get(item.sha) ?? 0);
  const {base} = shelves.flat().find(book => book.text?.sha === item.sha || book.tracks?.includes(item)) ?? {};
  platform.get({...item, url: new URL(item.url, base ?? location.href).href}, urgent);
  tell({});
}

const remember = (id, yes) => save('wanted', [...saved('wanted', []).filter(other => other !== id), ...yes ? [id] : []]);

/** Everything in the book, even if the app is closed in between. */
export function getAll(book) {
  remember(book.id, missing(book).length > 0);
  for (const track of missing(book)) get(track);
}
export function stopAll(book) {
  remember(book.id, false);
  for (const track of missing(book)) if (wanted.delete(track.sha)) platform.cancel(track.sha);
  tell({});
}
export async function free(book) {
  stopAll(book);
  for (const {sha} of book.tracks ?? []) {
    delete files[sha];
    delete parts[sha];
    await platform.remove(sha);
  }
  tell({});
}
export async function forget(book) {
  await (platform.forget ? platform.forget(book.id) : platform.remove(book.id));
  save('imports', saved('imports', []).filter(other => other.id !== book.id));
  await load();
}
export function retry() {
  problem = null;
  platform.retry();
  if (!platform.android) for (const sha of wanted.keys()) {
    const item = shelves.flat().flatMap(book => [book.text, ...book.tracks ?? []]).find(item => item?.sha === sha);
    if (item) get(item);
  }
}

on('file', event => {
  problem = null;
  if (event.state === 'ready') {
    files[event.sha] = 1;
    wanted.delete(event.sha);
    for (const book of shelves.flat()) if (book.tracks?.some(track => track.sha === event.sha) && !missing(book).length) remember(book.id, false);
  } else if (event.state === 'loading') {
    wanted.set(event.sha, parts[event.sha] = event.bytes);
  } else if (event.state === 'stopped') {
    wanted.delete(event.sha);
  } else {
    problem = event.state;
  }
  tell(event);
});
