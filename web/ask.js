// Help with words chosen in a book: their translation at once, then explanations and questions, written or spoken.
// The reader opens /ask.html?learn=it&support=fr#passage=…&context=…
import './icons.js';
import './words.js';
import {explain, file, load, post, stream} from './api.js';
import * as voice from './voice.js';
import {setLang, t} from '/reader/text.js';
import {dress, el, icon, iconButton, notice} from '/reader/ui.js';

const {learn, support} = Object.fromEntries(new URLSearchParams(location.search)), given = new URLSearchParams(location.hash.slice(1));
const selected = given.get('passage') ?? '', page = given.get('context') || selected;
const talk = [];                // {role, text}: this conversation, as the teacher needs it
let turn, ear;

dress();
setLang(support);

const say = (text, language) => voice.say(text, language).catch(explain);
const help = (sign, label, onclick) => el('button', {type: 'button', onclick}, icon(sign), t(label));
const log = el('div.log'), input = el('input', {placeholder: t('question'), ariaLabel: t('question'), maxLength: 600, autocomplete: 'off'});
const mic = el('button.mic', {type: 'button', title: t('speakNow'), ariaLabel: t('speakNow'), onclick: press}, icon('mic'));
document.body.append(el('main.ask-page', {}, self === top && el('a.round.shut', {href: '/reader/', title: t('close'), ariaLabel: t('close')}, icon('close')),
  el('blockquote', {lang: learn}, el('p', {className: selected.length < 60 ? 'large' : ''}, selected), iconButton('sound', t('hear'), () => { voice.hush(); say(selected, learn); })),
  log, el('form.speak', {onsubmit: write}, el('div.helps', {}, help('bulb', 'explain', () => ask('explain')), selected.length < 300 && help('star', 'keep', keep)),
    el('div.row', {}, input, isSecureContext && mic))));

/** Put a question: 'translate', 'explain', the learner's words, or a recording. */
async function ask(text, audio) {
  turn?.abort();
  const mine = turn = new AbortController(), question = audio || !['translate', 'explain'].includes(text), answer = el('p.aside');
  const asked = question && el('div.mine', {className: audio ? 'mine waiting' : 'mine'}, el('p.words', {}, text));
  const box = el('div.theirs', {}, !question && el('small', {}, t(text === 'translate' ? 'translation' : 'explanation')), answer);
  voice.hush();
  log.append(...asked ? [asked, box] : [box]);
  answer.classList.add('waiting');
  mic.dataset.state = 'thinking';
  box.scrollIntoView({block: 'end', behavior: 'smooth'});
  try {
    const told = [];
    for await (const event of stream('passage', {learn, support, page, selected, talk: [...talk, {role: 'user', text}], audio}, mine.signal)) {
      if (event.heard) { text = asked.firstChild.textContent = event.heard; asked.classList.remove('waiting'); }
      if (!event.say) continue;
      answer.classList.remove('waiting');
      told.push(event.say);
      answer.append(el('span.sentence', {role: 'button', tabIndex: 0, onclick: () => { voice.hush(); say(event.say, support); }}, event.say), ' ');
      box.scrollIntoView({block: 'end', behavior: 'smooth'});
      if (audio) say(event.say, support);                   // who asks aloud is not looking at the screen
    }
    talk.push({role: 'user', text}, {role: 'assistant', text: told.join(' ')});
  } catch (error) {
    if (answer.classList.contains('waiting')) { box.remove(); asked && asked.remove(); }
    if (error.name !== 'AbortError') { explain(error); if (question && !audio) input.value = text; }
  }
  if (turn === mine) mic.dataset.state = 'idle';
}

function write(event) {
  event.preventDefault();
  const text = input.value.trim();
  if (!text) return input.focus();
  input.value = '';
  ask(text);
}

/** The microphone: the question ends with the learner's silence, or with a second press. */
async function press() {
  if (ear) return ear.finish();
  turn?.abort();
  voice.hush();
  mic.dataset.state = 'listening';
  try {
    ear = await voice.listen({
      level: value => mic.style.setProperty('--level', value),
      async end(wav) {
        ear = null;
        mic.dataset.state = 'idle';
        mic.style.removeProperty('--level');
        voice.deafen();
        if (wav) ask('', await wav);
      },
    });
  } catch {
    mic.dataset.state = 'idle';
    explain({message: 'noMicrophone'});
  }
}

/** The chosen words go to the notebook, with their translation. */
async function keep({currentTarget: button}) {
  button.disabled = true;
  try {
    const meaning = talk[1]?.text ?? (await post('translate', {text: selected, from: learn, to: support})).text;
    await post('bookmark', {text: selected, target: learn, [support]: meaning});
    notice(t('kept'));
  } catch (error) {
    explain(error);
    button.disabled = false;
  }
}

try {
  await load();
  Object.assign(file.settings, {base: support, target: learn});       // the languages of this book, on this page only
  await ask('translate');
} catch (error) {
  explain(error);
}
