// The page's only way to the teacher on this computer.
import {t} from '/reader/text.js';
import {notice} from '/reader/ui.js';

/** Everything the learner's file holds, as last read from the server. */
export const file = {};
let profile = localStorage.getItem('parliamo-profile') || 'default';

export class Problem extends Error {}

const SAME = {noVoice: 'noVoiceHere', voice: 'noVoiceHere', notFound: 'badRequest', refused: 'badRequest'};

/** Show a problem in the learner's language. */
export function explain(error) {
  console.error(error);
  notice(t(SAME[error.message] ?? error.message, {model: file.settings?.model}));
}

const headers = () => ({'Content-Type': 'application/json', 'X-Parliamo-Profile': profile});

async function answer(path, options) {
  const response = await fetch(path, {...options, headers: headers()}).catch(error => {
    throw error.name === 'AbortError' ? error : new Problem('noServer');
  });
  if (!response.ok) throw new Problem((await response.json().catch(() => ({}))).error ?? 'noAnswer');
  return response;
}

export const get = async path => (await answer('/api/' + path)).json();
export const post = async (path, body = {}) => (await answer('/api/' + path, {method: 'POST', body: JSON.stringify(body)})).json();

/** An answer that arrives line by line. */
export async function* stream(path, body, signal) {
  const response = await answer('/api/' + path, {method: 'POST', body: JSON.stringify(body), signal});
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  for (let rest = '', part; !(part = await reader.read()).done;) {
    const lines = (rest + part.value).split('\n');
    rest = lines.pop();
    for (const line of lines) {
      const event = JSON.parse(line);
      if (event.error) throw new Problem(event.error);
      yield event;
    }
  }
}

export async function load() {
  try {
    Object.assign(file, await get('state'));
  } catch (error) {
    if (error.message !== 'noProfile') throw error;
    await choose('default');        // this profile belonged to another installation
  }
}

export async function choose(id) {
  profile = id;
  localStorage.setItem('parliamo-profile', id);
  await load();
}

export const change = async settings => { file.settings = await post('settings', settings); };

export async function save(name) {
  const blob = new Blob([JSON.stringify(await get('export'), null, 1)], {type: 'application/json'});
  const link = Object.assign(document.createElement('a'), {href: URL.createObjectURL(blob), download: name});
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
