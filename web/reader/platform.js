// One app, three homes: the Android app, the browser of the teacher's computer, and any other
// browser on the home network. Everything that differs between them is in this file.

const listeners = {};
export const on = (type, fn) => (listeners[type] ??= []).push(fn);
const tell = event => { for (const fn of listeners[event.type] ?? []) fn(event); };
window.onNative = tell;

export async function json(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return response.json();
}

// ----- Android: files, sound and services belong to the app itself ------------------------------

const N = window.ParliamoNative;
const android = N && {
  android: true,
  library: 'library.json',
  file: name => 'files/' + name,
  about: () => JSON.parse(N.about()),
  inventory: async () => JSON.parse(N.inventory()),
  refresh: (url, name) => N.refresh(url, name),
  get: (item, urgent) => N.get(item.url, item.sha, item.size, urgent),
  cancel: sha => N.cancel(sha),
  retry: () => N.retry(),
  remove: name => N.remove(name),
  write: async (name, text) => { if (!N.write(name, text)) throw new Error('Storage is full'); },
  play: (queue, index, ms, rate, cover) => N.play(JSON.stringify(queue), index, Math.round(ms), rate, cover),
  pause: () => N.pause(),
  resume: () => N.resume(),
  stop: () => N.stop(),
  seek: ms => N.seek(Math.round(ms)),
  speed: rate => N.speed(rate),
  sleep: minutes => N.sleep(minutes),
  speak: (text, language, voice, pitch, rate) => N.speak(text, language, voice, pitch, rate),
  quiet: () => N.quiet(),
  offer: () => JSON.parse(N.offer() || 'null'),
  pair: code => N.pair(code),
  unpair: () => N.unpair(),
  pick: () => new Promise(done => { once('picked', event => done(event.ok ? 'files/picked' : null)); N.pick(); }),
  translate: text => N.translate(text),
  voices: () => N.voices(),
  open: url => N.open(url),
  theme: (dark, color) => N.theme(dark, color),
};

function once(type, fn) {
  const wrapped = event => {
    listeners[type].splice(listeners[type].indexOf(wrapped), 1);
    fn(event);
  };
  on(type, wrapped);
}

// ----- Browsers: the page is served by the teacher, which also has the books ---------------------

const atHome = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
const SERVER = '../library/';

/** On the teacher's own computer, its library is this device's storage. */
const computer = {
  inventory: () => json(SERVER + 'inventory.json'),
  get({sha}, urgent) { this.ask('get', {sha, urgent}).then(() => this.watch(), () => tell({type: 'file', sha, state: 'network'})); },
  cancel(sha) { return this.ask('cancel', {sha}); },
  remove(sha) { return this.ask('remove', {sha}); },
  forget(id) { return computer.ask('remove', {book_id: id}); },
  add(book, pack) { return this.ask('add', {book, pack}); },
  file: name => SERVER + 'files/' + name,
  async ask(action, body) {
    const response = await fetch(SERVER + action, {method: 'POST', body: JSON.stringify(body), headers: {'Content-Type': 'application/json'}});
    if (!response.ok) throw new Error(action);
  },
  /** Follow the downloads until none is left. */
  async watch() {
    if (this.watching) return;
    this.watching = true;
    for (let before = {}, busy = true; busy;) {
      const {files, waiting, problem} = await this.inventory().catch(() => ({files: {}, waiting: before}));
      for (const sha of Object.keys(before)) if (!(sha in waiting)) tell({type: 'file', sha, state: sha in files ? 'ready' : problem ?? 'stopped'});
      for (const [sha, bytes] of Object.entries(waiting)) tell({type: 'file', sha, state: 'loading', bytes});
      before = waiting;
      busy = Object.keys(waiting).length > 0;
      if (busy) await new Promise(done => setTimeout(done, 400));
    }
    this.watching = false;
  },
};

/** Elsewhere, the browser keeps its own copies for reading away from home: for good if the connection is secure, else until it closes. */
const visitor = {
  downloads: [],
  near: {},
  cache: async () => globalThis.caches?.open('parliamo'),
  file: name => visitor.near[name]?.url ?? SERVER + 'files/' + name,
  async inventory() {
    const files = Object.fromEntries(Object.entries(this.near).map(([name, {size}]) => [name, size])), cache = await this.cache();
    for (const request of await cache?.keys() ?? []) {
      const name = request.url.split('/').pop();
      files[name] = Number((await cache.match(request)).headers.get('Content-Length'));
    }
    return {files, parts: {}};
  },
  get(item, urgent) {
    this.downloads = this.downloads.filter(other => other.sha !== item.sha);
    this.downloads[urgent ? 'unshift' : 'push'](item);
    if (!this.busy) this.work();
  },
  async work() {
    this.busy = true;
    while (this.downloads.length) {
      const item = this.downloads.shift();
      this.current = new AbortController();
      this.current.sha = item.sha;
      let state = 'ready';
      try {
        const response = await fetch(this.file(item.sha), {signal: this.current.signal});
        if (!response.ok) throw new Error(response.status);
        const parts = [], reader = response.body.getReader();
        for (let bytes = 0, chunk; !(chunk = await reader.read()).done;) {
          parts.push(chunk.value);
          bytes += chunk.value.length;
          tell({type: 'file', sha: item.sha, state: 'loading', bytes});
        }
        const blob = new Blob(parts);
        await this.write(item.sha, blob);
      } catch (error) {
        state = error.name === 'AbortError' ? 'stopped' : error.name === 'QuotaExceededError' ? 'space' : 'network';
      }
      tell({type: 'file', sha: item.sha, state});
      if (state === 'network' || state === 'space') this.downloads.length = 0;
    }
    this.busy = false;
  },
  cancel(sha) {
    this.downloads = sha ? this.downloads.filter(item => item.sha !== sha) : [];
    if (!sha || this.current?.sha === sha) this.current?.abort();
  },
  async remove(name) {
    URL.revokeObjectURL(this.near[name]?.url);
    delete this.near[name];
    await (await this.cache())?.delete(this.file(name));
  },
  async write(name, content) {
    const blob = new Blob([content]), cache = await this.cache();
    if (cache) await cache.put(this.file(name), new Response(blob, {headers: {'Content-Length': blob.size}}));
    else this.near[name] = {url: URL.createObjectURL(blob), size: blob.size};
  },
};

/** The first byte and the time of the frame at a given moment, as Mp3.java does on Android. */
function mp3Frames(data) {
  const KBPS = [[0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],
    [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160]];
  const starts = [];
  let seconds = 0;
  const frame = i => {
    if (data[i] !== 255 || (data[i + 1] & 0xE6) !== 0xE2) return 0;
    const version = data[i + 1] >> 3 & 3, rate = data[i + 2] >> 4, sampling = data[i + 2] >> 2 & 3;
    if (version === 1 || !rate || rate === 15 || sampling === 3) return 0;
    const hertz = [44100, 48000, 32000][sampling] / (version === 3 ? 1 : version === 2 ? 2 : 4);
    const samples = version === 3 ? 1152 : 576;
    seconds = samples / hertz;
    return Math.floor(samples / 8 * 1000 * KBPS[version === 3 ? 0 : 1][rate] / hertz) + (data[i + 2] >> 1 & 1);
  };
  const tagged = i => /Xing|Info|VBRI/.test(String.fromCharCode(...data.subarray(i, i + 48)));
  let at = data[0] === 73 && data[1] === 68 && data[2] === 51
    ? 10 + ((data[6] & 127) << 21 | (data[7] & 127) << 14 | (data[8] & 127) << 7 | data[9] & 127) : 0;
  while (at + 4 < data.length) {
    const size = frame(at);
    if (!size || at + size + 4 < data.length && !frame(at + size)) { at++; continue; }
    if (starts.length || !tagged(at)) starts.push(at);
    at += size;
  }
  return {
    length: starts.length * seconds * 1000,
    at(ms) {
      const n = Math.max(0, Math.min(starts.length - 1, Math.floor(ms / 1000 / seconds) - 2));
      return [starts[n], n * seconds * 1000];
    },
  };
}

const sound = Object.assign(new Audio(), {preservesPitch: true});
const web = {
  library: SERVER + 'library.json',
  about: () => ({language: navigator.language.slice(0, 2), teacher: location.origin, version: ''}),
  refresh() {},
  retry() {},
  async play(queue, index, ms, rate, cover) {
    speechSynthesis?.cancel();
    Object.assign(this, {queue, index, rate, cover});
    const item = queue[index], turn = this.turn = {};
    try {
      if (this.loaded !== item.file) {
        const url = web.file(item.file);
        const response = await (globalThis.caches && !atHome ? caches.match(url) : null) ?? await fetch(url);
        this.blob = await response.blob();
        this.loaded = item.file;
        this.frames = item.exact ? mp3Frames(new Uint8Array(await this.blob.arrayBuffer())) : null;
      }
      if (turn !== this.turn) return;
      const [offset, base] = this.frames?.at(ms) ?? [0, 0];
      this.base = base;
      URL.revokeObjectURL(sound.src);
      sound.src = URL.createObjectURL(this.blob.slice(offset, this.blob.size, item.exact ? 'audio/mpeg' : 'audio/mp4'));
      if (!item.exact && ms) sound.currentTime = ms / 1000;
      sound.defaultPlaybackRate = sound.playbackRate = rate;
      await sound.play();
      this.describe(item);
    } catch (error) {
      if (turn === this.turn && error.name !== 'AbortError') this.report(error.name === 'NotAllowedError' ? 'paused' : 'error');
    }
  },
  describe(item) {
    if (!navigator.mediaSession) return;
    navigator.mediaSession.metadata = new MediaMetadata({title: item.title, artist: item.book,
      artwork: this.cover ? [{src: this.cover, sizes: '512x512', type: 'image/png'}] : []});
    const actions = {play: () => this.resume(), pause: () => this.pause(), seekbackward: () => this.seek(this.at() - 15000),
      seekforward: () => this.seek(this.at() + 15000), nexttrack: () => this.skip(1), previoustrack: () => this.skip(-1)};
    for (const [name, action] of Object.entries(actions)) navigator.mediaSession.setActionHandler(name, action);
  },
  at: () => web.base + sound.currentTime * 1000,
  report(state) {
    const item = web.queue?.[web.index];
    if (item) tell({type: 'audio', id: item.id, state, at: web.at(), of: web.frames?.length ?? (sound.duration || 0) * 1000, rate: web.rate});
  },
  skip(step) { if (web.queue[web.index + step]) web.play(web.queue, web.index + step, 0, web.rate, web.cover); },
  pause: () => sound.pause(),
  resume: () => sound.play(),
  stop() { this.turn = {}; sound.pause(); this.queue = null; },
  seek(ms) {
    ms = Math.max(0, ms);
    if (this.frames && !sound.paused) return this.play(this.queue, this.index, ms, this.rate, this.cover);
    sound.currentTime = Math.max(0, ms - this.base) / 1000;
    this.report(sound.paused ? 'paused' : 'playing');
  },
  speed(rate) { this.rate = sound.playbackRate = rate; },
  sleep(minutes) {
    clearTimeout(this.timer);
    this.lastOnly = minutes === 0;
    if (minutes > 0) this.timer = setTimeout(() => this.pause(), minutes * 60000);
  },
  speak(text, language, voice, pitch, rate) {
    const voices = speechSynthesis.getVoices().filter(v => v.lang.startsWith(language));
    if (!voices.length) return tell({type: 'speech', state: 'missing'});
    const words = Object.assign(new SpeechSynthesisUtterance(text), {lang: language, pitch, rate, voice: voices[voice % voices.length]});
    words.onboundary = event => tell({type: 'speech', state: 'word', offset: event.charIndex});
    words.onend = () => { if (this.words === words) tell({type: 'speech', state: 'ended'}); };
    this.words = words;
    speechSynthesis.cancel();
    speechSynthesis.speak(words);
  },
  quiet() { this.words = null; speechSynthesis?.cancel(); },
  offer: () => null,
  pick: () => new Promise(done => {
    const input = Object.assign(document.createElement('input'), {type: 'file', accept: '.epub,application/epub+zip'});
    input.onchange = () => done(input.files[0]);
    input.oncancel = () => done(null);
    input.click();
  }),
  translate: text => window.open('https://translate.google.com/?text=' + encodeURIComponent(text), '_blank', 'noopener'),
  voices() {},
  open: url => url.startsWith(location.origin) ? location.assign(url) : window.open(url, '_blank', 'noopener'),
  theme() {},
};
sound.onplay = sound.onplaying = () => web.report('playing');
sound.ontimeupdate = () => { if (!sound.paused) web.report('playing'); };
sound.onpause = () => { if (!sound.ended) web.report('paused'); };
sound.onerror = () => { if (web.queue) web.report('error'); };
sound.onended = () => {
  web.report('ended');
  if (!web.lastOnly) web.skip(1);
  web.lastOnly = false;
};

export const platform = android ?? Object.assign(web, atHome ? computer : visitor);
