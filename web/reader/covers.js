// Illustrated covers, drawn in code: one small night scene per book.
import {t} from './text.js';
import {el} from './ui.js';

const GOLD = '#ffd27a', CREAM = '#fff3d6';
const mirror = shape => shape + `<g transform="matrix(-1 0 0 1 300 0)">${shape}</g>`;
const rays = (n, from, to, x, y) => Array.from({length: n}, (_, i) => {
  const a = 2 * Math.PI * i / n;
  return `M${x + from * Math.sin(a)} ${y - from * Math.cos(a)}L${x + to * Math.sin(a)} ${y - to * Math.cos(a)}`;
}).join('');

/** id of the series and volume → [sky, horizon, glow, drawing]. The canvas is 300 × 420. */
const SCENES = {
  // A castle under a moon, and a curve plotted through the stars.
  'hpmor-1': ['#141a3c', '#3f4a94', '#8d9bff', `<circle cx="212" cy="112" r="40" fill="${CREAM}"/><circle cx="198" cy="103" r="37" fill="#1d2550"/>
    <g fill="none" stroke="${GOLD}" stroke-width="1.6"><path d="M34 214V62M34 214H150" opacity=".5"/><path d="M38 206C74 204 82 88 142 74" stroke-dasharray="1 6" stroke-linecap="round" stroke-width="3"/></g>
    <g fill="${CREAM}"><circle cx="52" cy="203" r="3.5"/><circle cx="76" cy="172" r="4"/><circle cx="94" cy="122" r="3.5"/><circle cx="142" cy="74" r="4.5"/></g>
    <path d="M0 420V318L38 306V262L50 236 62 262V288H84V226L102 184 120 226V276H142V198L164 146 186 198V270H206V246L220 216 234 246V296L300 312V420Z" fill="#0b0f28"/>
    <g fill="${GOLD}"><path d="M99 236h6v12h-6zM160 212h8v15h-8zM160 240h8v15h-8zM47 272h6v10h-6zM217 256h6v11h-6zM128 292h7v10h-7zM184 288h7v10h-7z"/></g>`],
  // Three armies and their banners.
  'hpmor-2': ['#2a1640', '#7c3f74', '#ff9e7a', `<path d="M0 420V330Q80 296 150 316T300 300V420Z" fill="#170b26"/>
    ${[[40, '#1f7a57', '<path d="M75 122c18 12 20 34 0 52-20-18-18-40 0-52Zm0 26c7 6 8 12 0 20-8-8-7-14 0-20Z" fill="#c9f2d5" fill-rule="evenodd"/>'],
    [115, '#1c1427', `<path d="${rays(8, 6, 31, 150, 148)}" stroke="#ff7a59" stroke-width="5" stroke-linecap="round"/><circle cx="150" cy="148" r="7" fill="#ff7a59"/>`],
    [190, '#d9962b', `<circle cx="225" cy="148" r="14" fill="${CREAM}"/><path d="${rays(12, 20, 30, 225, 148)}" stroke="${CREAM}" stroke-width="4" stroke-linecap="round"/>`]].map(([x, color, sign]) =>
    `<path d="M${x + 35} 84V336" stroke="#e8d5b0" stroke-width="4"/><circle cx="${x + 35}" cy="82" r="5" fill="${GOLD}"/><path d="M${x} 98H${x + 70}V228L${x + 35} 206 ${x} 228Z" fill="${color}"/>${sign}`).join('')}`],
  // A small light, and the shadows it keeps away.
  'hpmor-3': ['#0c1424', '#27405c', '#cfe9ff', `<path d="${rays(28, 34, 92, 196, 116)}" stroke="#eaf6ff" stroke-width="1.5" opacity=".6"/><circle cx="196" cy="116" r="26" fill="#eaf6ff" opacity=".25"/>
    <path d="m196 92 6 18 18 6-18 6-6 18-6-18-18-6 18-6Z" fill="#fff"/><path d="m166 188 28-66" stroke="#caa27a" stroke-width="4" stroke-linecap="round"/>
    <circle cx="142" cy="180" r="18" fill="#dfeefa"/><path d="M125 178c0-14 8-20 18-20s18 6 17 18c-8-2-12-6-15-10-4 6-12 10-20 12Z" fill="#0d1728"/>
    <path d="M132 200c8 4 18 2 24-4l14-14 8 8-22 32c4 40 10 74 20 104H104c12-44 14-90 28-126Z" fill="#dfeefa"/><path d="M136 200c6 3 12 3 18 0l-6 66Z" fill="#3b6ea0"/>
    ${mirror('<path d="M-12 420C-6 330 6 262 42 236c22 24 36 88 40 184Z" fill="#05080f"/><path d="M26 262c2-14 28-16 32 2 2 14-6 24-15 24s-18-10-17-26Z" fill="#101a2b"/>')}`],
  // The phoenix.
  'hpmor-4': ['#2b0f2e', '#a33b3b', '#ffb45e', `${mirror(`<path d="M150 222C118 190 60 170 22 92c8 74 40 134 128 160Z" fill="#ff6b3d"/><path d="M150 226C126 204 82 184 50 128c10 54 40 96 100 120Z" fill="#ff9a45"/>
    <path d="M150 230C134 214 104 202 78 164c12 38 34 62 72 78Z" fill="#ffc85c"/><path d="M146 270c-10 40-44 56-58 96 34-14 58-44 62-82Z" fill="#ff7f45"/>`)}
    <path d="M150 272c-10 46-6 80 0 112 6-32 10-66 0-112Z" fill="#ffd36b"/><path d="M160 146c14 10 10 34 8 52-3 32-6 56-18 84-14-30-24-60-20-92 2-16 4-20 2-26l-20 2c4-8 10-12 18-14 6-12 20-14 30-6Z" fill="#ffdf8f"/>
    <path d="M158 146c-2-14 2-28 14-38 0 14 0 24-4 32 6-8 14-12 24-14-4 12-12 22-24 28Z" fill="#ff7f45"/><circle cx="143" cy="156" r="2.6" fill="#40141f"/>`],
  // Time running out.
  'hpmor-5': ['#101d2c', '#2f6470', '#9fe8dc', `<g fill="none" stroke="#dff6f0" stroke-width="5" stroke-linecap="round"><path d="M96 98h108M96 334h108"/><path d="M106 100c0 64 38 82 38 116s-38 52-38 116M194 100c0 64-38 82-38 116s38 52 38 116" stroke-width="3.5"/></g>
    <path d="M118 150h64c-8 26-26 40-30 62h-4c-4-22-22-36-30-62Z" fill="${GOLD}"/><path d="M112 330c4-22 20-34 38-48 18 14 34 26 38 48Z" fill="${GOLD}"/><path d="M150 214v64" stroke="${GOLD}" stroke-width="3" stroke-dasharray="3 7" stroke-linecap="round"/>
    <g fill="${CREAM}"><path d="m136 132 2 5 5 2-5 2-2 5-2-5-5-2 5-2ZM166 122l2 5 5 2-5 2-2 5-2-5-5-2 5-2Z"/></g>`],
  // The stone.
  'hpmor-6': ['#220a1c', '#6d1f35', '#ff6d6d', `<path d="${rays(20, 100, 134, 150, 208)}" stroke="#ffb3a1" stroke-width="2" opacity=".5"/>
    <path d="m104 140h92l38 54-84 110-84-110Z" fill="#c81e3f"/><path d="m104 140 20 54H66ZM196 140l-20 54h58Z" fill="#ff5a66"/><path d="M104 140h92l-20 54h-52Z" fill="#ff8d88"/><path d="m124 194h52l-26 110Z" fill="#e93350"/><path d="m66 194h58l26 110Z" fill="#a3142f"/>
    <path d="m112 150 10 28-28 2Z" fill="#fff" opacity=".5"/>`],
  'little-prince': ['#1a2a5e', '#5b7fc4', '#ffe9a8', `<circle cx="150" cy="350" r="118" fill="#e9b872"/><circle cx="104" cy="318" r="15" fill="#d79f56"/><circle cx="196" cy="342" r="10" fill="#d79f56"/><circle cx="146" cy="372" r="19" fill="#d79f56"/>
    <path d="M176 234c-2-24 0-40 2-54M177 214c10-2 16-8 18-18-10 0-16 6-18 18Z" stroke="#3f8f5c" stroke-width="4" fill="#3f8f5c" stroke-linecap="round"/>
    <path d="M178 184c-16-2-20-16-14-30 4 4 8 6 14 6s10-2 14-6c6 14 2 28-14 30Z" fill="#e8455a"/><path d="M178 178c-8-4-10-14-6-24 6-6 10-6 14 0 4 10 0 20-8 24Z" fill="#ff7484"/>
    <path d="M150 236v-88a28 28 0 0 1 56 0v88" fill="#fff" fill-opacity=".13" stroke="#fff" stroke-opacity=".6" stroke-width="2"/>
    <path d="m78 96 7 17 18 1-14 12 5 18-16-10-15 10 4-18-14-12 18-1Z" fill="${GOLD}"/>`],
  'hitchhikers-guide-digital': ['#0a1f2e', '#0f7a78', '#8dfcd8', `<circle cx="150" cy="172" r="62" fill="#ff9d5c"/><path d="M92 150c34 10 80 8 116-6M90 186c40 12 84 10 120-2" stroke="#e87a3c" stroke-width="7" fill="none" stroke-linecap="round"/>
    <path d="M94 192C40 226 36 240 60 238c42-4 134-46 172-80 24-24 8-30-24-16" fill="none" stroke="${CREAM}" stroke-width="7" stroke-linecap="round"/>
    <path d="M232 268c-4-22 6-40 24-50 8 18 4 38-12 54l-3 14-6-6-8 2Z" fill="${CREAM}"/><circle cx="248" cy="242" r="5" fill="#0f7a78"/>`],
};
const OWN = `<path d="M150 150C120 128 84 126 56 136v150c28-10 64-8 94 14 30-22 66-24 94-14V136c-28-10-64-8-94 14Z" fill="${CREAM}"/><path d="M150 150v150" stroke="#8a7b66" stroke-width="3"/>
  <path d="M76 168c18-4 36-2 54 6M76 196c18-4 36-2 54 6M76 224c18-4 36-2 54 6M224 168c-18-4-36-2-54 6M224 196c-18-4-36-2-54 6M224 224c-18-4-36-2-54 6" stroke="#8a7b66" stroke-width="4" fill="none" stroke-linecap="round" opacity=".5"/>`;

function scene(book) {
  const id = book.series ? `${book.series}-${book.volume}` : book.id;
  let seed = [...id].reduce((sum, c) => sum * 31 + c.charCodeAt(0) >>> 0, 7);
  const random = () => (seed = seed * 1664525 + 1013904223 >>> 0) / 2 ** 32;
  const hue = Math.floor(random() * 360);
  const [sky, horizon, glow, drawing] = SCENES[id] ?? [`hsl(${hue} 45% 18%)`, `hsl(${hue + 30} 40% 42%)`, `hsl(${hue + 50} 90% 75%)`, OWN];
  const stars = Array.from({length: 60}, () => `<circle cx="${Math.floor(random() * 300)}" cy="${Math.floor(random() * 300)}" r="${(.4 + random() ** 3 * 1.6).toFixed(1)}" opacity="${(.3 + random() * .7).toFixed(1)}"/>`).join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 420" width="600" height="840"><defs><linearGradient id="s" x2="0" y2="1"><stop stop-color="${sky}"/><stop offset="1" stop-color="${horizon}"/></linearGradient>
    <radialGradient id="g" cy=".46" r=".52"><stop stop-color="${glow}" stop-opacity=".5"/><stop offset="1" stop-color="${glow}" stop-opacity="0"/></radialGradient></defs>
    <path d="M0 0h300v420H0z" fill="url(#s)"/><g fill="#fff">${stars}</g><path d="M0 0h300v420H0z" fill="url(#g)"/>${drawing}</svg>`;
}

const drawn = new Map();

/** `node()` is the cover on the page; `image()` a square PNG for the lock screen. */
export function cover(book) {
  if (!drawn.has(book.id)) drawn.set(book.id, 'data:image/svg+xml,' + encodeURIComponent(scene(book).replace(/\s+/g, ' ')));
  const src = drawn.get(book.id);
  return {
    node: () => el('span.cover', {}, el('img', {src, alt: '', draggable: false}),
      el('span.cover-text', {}, book.volume && el('small', {}, t('volume', {n: book.volume})), el('b', {lang: book.language}, book.title))),
    async image() {
      const picture = Object.assign(new Image(), {src});
      await picture.decode();
      const canvas = Object.assign(document.createElement('canvas'), {width: 384, height: 384});
      canvas.getContext('2d').drawImage(picture, 0, 60, 600, 600, 0, 0, 384, 384);
      return canvas.toDataURL('image/png');
    },
  };
}
