// The ears and the voice of the page: the microphone, and the sentences of the teacher one after the other.
import {file} from './api.js';

const context = new AudioContext();
const meter = new AnalyserNode(context, {fftSize: 512}), levels = new Float32Array(meter.fftSize);
meter.connect(context.destination);
/** Sound may only start after a click or a key. */
for (const type of ['pointerdown', 'keydown']) addEventListener(type, () => context.resume(), {capture: true});

/** How loud the teacher is at this moment, from 0 to 1. */
export function loudness() {
  meter.getFloatTimeDomainData(levels);
  return Math.min(1, Math.hypot(...levels) / Math.sqrt(levels.length) * 6);
}

// ----- speaking -----------------------------------------------------------------------------------

const PAUSE = .16;          // seconds between two sentences
let queue = Promise.resolve(), sounding = new Set(), free = 0, round = 0;

export function address(text, language, {slow, teacher = file.settings.teacher} = {}) {
  return '/voice?' + new URLSearchParams({say: text, in: language, by: teacher, rate: file.settings.speech_rate, quotes: file.settings.target, ...slow && {slow: 1}});
}

/** Say something after what is already waiting. Resolves when it has been said, or cut short (false). */
export function say(text, language, {onstart, ...options} = {}) {
  const mine = round, sound = fetch(address(text, language, options)).then(response => response.ok ? response.arrayBuffer() : Promise.reject(new Error('voice')))
    .then(data => context.decodeAudioData(data));
  sound.catch(() => {});
  return queue = queue.catch(() => {}).then(async () => {
    const buffer = await sound;
    if (mine !== round) return false;
    const source = new AudioBufferSourceNode(context, {buffer}), wait = Math.max(0, free - context.currentTime);
    source.connect(meter);
    sounding.add(source);
    source.start(context.currentTime + wait);
    free = context.currentTime + wait + buffer.duration + PAUSE;
    setTimeout(() => mine === round && onstart?.(), wait * 1000);
    await new Promise(done => { source.onended = done; });
    sounding.delete(source);
    return mine === round;
  });
}

/** Stop talking at once and forget what was waiting. */
export function hush() {
  round++;
  free = 0;
  queue = Promise.resolve();
  for (const source of sounding) source.stop();
}

// ----- listening ----------------------------------------------------------------------------------

const RATE = 16000, LONGEST = 28, BEFORE = .35, PATIENCE = 60;       // seconds, except the first
let microphone;

export const hearing = () => Boolean(microphone);

/** Open the microphone. It stays open from one sentence to the next, so that no first word is lost. */
async function open() {
  if (microphone) return microphone;
  if (!navigator.mediaDevices) throw Object.assign(new Error('secure'), {name: 'InsecureError'});
  const wanted = {echoCancellation: true, noiseSuppression: true, autoGainControl: true}, chosen = file.settings.mic_device;
  const stream = await navigator.mediaDevices.getUserMedia({audio: {...wanted, ...chosen && {deviceId: {ideal: chosen}}}});
  await context.audioWorklet.addModule('/capture.js');
  await context.resume();
  const source = new MediaStreamAudioSourceNode(context, {mediaStream: stream}), node = new AudioWorkletNode(context, 'capture', {numberOfOutputs: 0});
  source.connect(node);
  return microphone = {node, close() { stream.getTracks().forEach(track => track.stop()); source.disconnect(); microphone = null; }};
}

export function deafen() {
  microphone?.node.port.close();
  microphone?.close();
}

/**
 * Listen to one sentence. `events`: level(0–1) many times a second, draft(wav) after a short silence that may be the end,
 * resumed() if the voice comes back, end(wav) after the chosen pause, or end(null) if nothing was said. A wav is a promise.
 * Returns {finish, cancel}.
 */
export async function listen(events) {
  const {node} = await open(), pieces = [], seconds = 1024 / context.sampleRate;
  let noise = .004, voiced = 0, quiet = 0, waited = 0, drafted = false, over = false;
  const wav = () => encode(pieces);
  const stop = result => {
    if (over) return;
    over = true;
    node.port.onmessage = null;
    events.end(result);
  };
  node.port.onmessage = ({data}) => {
    const level = Math.hypot(...data) / Math.sqrt(data.length), loud = level > Math.max(.007, noise * 3);
    pieces.push(data);
    events.level?.(Math.min(1, level * 9));
    if (loud) {
      voiced += seconds;
      quiet = 0;
      if (drafted) { drafted = false; events.resumed?.(); }
    } else {
      quiet += seconds;
      noise = noise * .97 + Math.min(level, .02) * .03;
      if (voiced < .15) {                       // a click or a breath: still waiting for a voice
        if (quiet > BEFORE) { voiced = 0; pieces.splice(0, pieces.length - Math.ceil(BEFORE / seconds)); }
        if ((waited += seconds) > PATIENCE) stop(null);
        return;
      }
      if (quiet > .3 && !drafted) { drafted = true; events.draft?.(wav()); }
      if (quiet > file.settings.pause_ms / 1000) stop(wav());
    }
    if (pieces.length * seconds > LONGEST) stop(wav());
  };
  return {finish: () => stop(voiced ? wav() : null), cancel: () => stop(null)};
}

/** A WAV file at 16 kHz from pieces at the rate of the sound card, as base64. */
async function encode(pieces) {
  const buffer = new AudioBuffer({length: pieces.length * 1024, sampleRate: context.sampleRate});
  pieces.forEach((piece, i) => buffer.copyToChannel(piece, 0, i * 1024));
  const offline = new OfflineAudioContext(1, Math.ceil(buffer.duration * RATE), RATE), source = new AudioBufferSourceNode(offline, {buffer});
  source.connect(offline.destination);
  source.start();
  const samples = (await offline.startRendering()).getChannelData(0), wav = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const word = (at, text) => [...text].forEach((sign, i) => wav.setUint8(at + i, sign.charCodeAt()));
  word(0, 'RIFF'); word(8, 'WAVEfmt '); word(36, 'data');
  for (const [at, value] of [[4, wav.byteLength - 8], [16, 16], [24, RATE], [28, RATE * 2], [40, samples.length * 2]]) wav.setUint32(at, value, true);
  for (const [at, value] of [[20, 1], [22, 1], [32, 2], [34, 16]]) wav.setUint16(at, value, true);
  samples.forEach((sample, i) => wav.setInt16(44 + i * 2, Math.max(-1, Math.min(1, sample)) * 32767, true));
  return new Promise(done => {
    const reader = new FileReader();
    reader.onload = () => done(reader.result.split(',')[1]);
    reader.readAsDataURL(new Blob([wav]));
  });
}
