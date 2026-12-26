// Small building blocks shared by every screen.
import {save, saved, t} from './text.js';

/** el('button.big', {onclick, title}, 'text', child…): an element with classes, attributes and children. */
export function el(tag, attributes = {}, ...children) {
  const [name, ...classes] = tag.split('.');
  const node = document.createElement(name || 'div');
  if (classes.length) node.className = classes.join(' ');
  for (const [key, value] of Object.entries(attributes)) {
    if (key in node) node[key] = value;
    else if (value != null) node.setAttribute(key, value);
  }
  node.append(...children.flat().filter(child => child != null && child !== false));
  return node;
}

const PATHS = {
  play: '<path d="M8 5.6v12.8c0 .9 1 1.4 1.7.9l9.3-6.4c.6-.4.6-1.4 0-1.8L9.7 4.7C9 4.2 8 4.7 8 5.6Z" fill="currentColor"/>',
  pause: '<path d="M8.5 5.5v13M15.5 5.5v13" stroke-width="3.4"/>',
  back: '<path d="M4.5 12a7.5 7.5 0 1 0 2.6-5.7M7.5 2.8 6.9 6.5l3.7.6"/><text x="12" y="15.2">15</text>',
  ahead: '<path d="M19.5 12a7.5 7.5 0 1 1-2.6-5.7M16.5 2.8l.6 3.7-3.7.6"/><text x="12" y="15.2">15</text>',
  up: '<path d="M14.5 5.5 8 12l6.5 6.5"/>',
  next: '<path d="M9.5 5.5 16 12l-6.5 6.5"/>',
  gear: '<path d="M4 7h9M17.5 7H20M4 17h2.5M11 17h9"/><circle cx="15.2" cy="7" r="2.3"/><circle cx="8.7" cy="17" r="2.3"/>',
  get: '<path d="M12 4v10.5M7.5 10.5 12 15l4.5-4.5M5 19.5h14"/>',
  check: '<path d="m5.5 12.5 4.3 4.3 8.7-9.3"/>',
  close: '<path d="m6.5 6.5 11 11M17.5 6.5l-11 11"/>',
  moon: '<path d="M19.5 14.3A8 8 0 0 1 9.7 4.5a8 8 0 1 0 9.8 9.8Z"/>',
  list: '<path d="M9 6.5h11M9 12h11M9 17.5h11M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  chat: '<path d="M20 11.5c0 4-3.6 7-8 7-1 0-2-.2-2.9-.5L4.5 19.5l1.3-3.7A6.7 6.7 0 0 1 4 11.5c0-4 3.6-7 8-7s8 3 8 7Z"/>',
  follow: '<path d="M12 4v16M6.5 14.5 12 20l5.5-5.5"/>',
};

export const addIcons = more => Object.assign(PATHS, more);

export function icon(name) {
  const box = document.createElement('template');
  box.innerHTML = `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${PATHS[name]}</svg>`;
  return box.content.firstChild;
}

export const iconButton = (name, label, onclick, tag = 'button.round') =>
  el(tag, {type: 'button', title: label, ariaLabel: label, onclick}, icon(name));

/** Light, sepia or dark: what the app that opens this page asks for, what the reader chose, or what the device prefers. */
export function dress() {
  const asked = new URLSearchParams(location.search).get('theme');
  if (asked) save('theme', asked);
  const theme = saved('theme', 'auto'), dark = theme === 'dark' || theme === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches;
  document.documentElement.dataset.theme = dark ? 'dark' : theme === 'sepia' ? 'sepia' : 'light';
  return dark;
}

/** One choice among a few, all visible. `choices` is [[value, label]…]. */
export function choice(label, choices, current, change) {
  return el('div.choice', {role: 'group', ariaLabel: label}, choices.map(([value, text]) =>
    el('button', {type: 'button', ariaPressed: String(value === current), onclick: () => change(value)}, text)));
}

/** A panel from the bottom of the screen. `draw` returns its content and is called again by redraw(). */
let sheet;
export function openSheet(draw) {
  closeSheet();
  sheet = el('dialog.sheet', {onclose: () => { if (sheet?.draw === draw) closeSheet(); }});
  sheet.draw = draw;
  sheet.onclick = event => { if (event.target === sheet) closeSheet(); };
  document.body.append(sheet);
  redraw();
  sheet.showModal();
}

export function redraw() {
  if (sheet) sheet.replaceChildren(el('div.panel', {}, iconButton('close', t('close'), closeSheet, 'button.round.shut'), sheet.draw()));
}

export function closeSheet() {
  const old = sheet;
  sheet = null;
  old?.remove();
  return Boolean(old);
}

/** A question before something that cannot be undone. */
export function confirm(question, answer, act) {
  openSheet(() => el('div', {}, el('p', {}, question), el('div.actions', {},
    el('button.main', {onclick: () => { closeSheet(); act(); }}, answer), el('button.quiet', {onclick: closeSheet}, t('cancel')))));
}

/** A short message above the player, with one optional action. */
let timer;
export function notice(text, action, act) {
  document.querySelector('.notice')?.remove();
  clearTimeout(timer);
  const box = el('div.notice', {role: 'status'}, el('span', {}, text),
    action && el('button', {type: 'button', onclick: () => { box.remove(); act(); }}, action));
  document.body.append(box);
  timer = setTimeout(() => box.remove(), action ? 9000 : 4000);
}

/** Parts of the page that follow the downloads and the player: `update(node)` runs at every refresh(). */
let live = [], due = false;
export function bind(node, update) {
  live.push(() => update(node));
  update(node);
  return node;
}
export const forget = () => { live = []; };
export function refresh() {
  if (due) return;
  due = true;
  requestAnimationFrame(() => {
    due = false;
    for (const update of live) update();
  });
}

/** Replace an element's content only when `key` changes, so that taps in progress are not lost. */
export function put(node, key, ...children) {
  if (node.dataset.key === String(key)) return;
  node.dataset.key = key;
  node.replaceChildren(...children.flat().filter(child => child != null && child !== false));
}
