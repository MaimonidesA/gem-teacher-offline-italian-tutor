// The teacher's face. It blinks, looks up while thinking, and its mouth follows the voice.
import {el} from '/reader/ui.js';
import {loudness} from './voice.js';

const HAIR = {
  sofia: {color: '#3b2430', light: '#5a3646', dress: '#2f8f83', back: '<circle cx="120" cy="40" r="25"/><path d="M66 118C58 62 88 38 120 38s62 24 54 80c-2 12-8 22-12 26H78c-4-4-10-14-12-26Z"/>',
    front: '<path d="M72 106c-3-40 20-60 50-60 28 0 50 18 46 60-6-20-16-32-34-38-14 12-40 16-62 38Z"/>', more: '<circle cx="73" cy="130" r="4.5" fill="#ffc857"/><circle cx="167" cy="130" r="4.5" fill="#ffc857"/>'},
  serena: {color: '#a8472e', light: '#c96642', dress: '#ff7a59', back: '<path d="M56 190c-14-34 0-54-2-82C52 62 84 34 120 34s70 26 66 74c-3 30 12 48-2 82-10 10-26 6-34 0H90c-8 6-24 10-34 0Z"/>',
    front: '<path d="M70 112c-6-44 20-66 52-66 32 0 52 24 48 66-6-14-10-26-22-38-20 14-54 8-62 6-8 8-12 18-16 32Z"/>', more: '<g fill="#d98a6a"><circle cx="93" cy="126" r="1.5"/><circle cx="99" cy="129" r="1.5"/><circle cx="104" cy="125" r="1.5"/><circle cx="147" cy="126" r="1.5"/><circle cx="141" cy="129" r="1.5"/><circle cx="136" cy="125" r="1.5"/></g>'},
};

export function portrait(name) {
  const {color, light, dress, back, front, more} = HAIR[name], box = el('div.portrait');
  box.innerHTML = `<svg viewBox="0 0 240 240" aria-hidden="true"><defs><clipPath id="round"><circle cx="120" cy="120" r="116"/></clipPath>
    <linearGradient id="dusk" x1="0" y1="0" x2=".6" y2="1"><stop stop-color="#ffd98a"/><stop offset=".55" stop-color="#ff9d6e"/><stop offset="1" stop-color="#6a4c93"/></linearGradient></defs>
    <g clip-path="url(#round)"><rect width="240" height="240" fill="url(#dusk)"/>
    <g class="head"><g fill="${color}">${back}</g><path d="M34 246c2-46 44-58 86-58s84 12 86 58Z" fill="${dress}"/>
    <path d="M101 150h38v36c0 16-38 16-38 0Z" fill="#e3a483"/><path d="M74 106c0-36 20-54 46-54s46 18 46 54c0 40-22 64-46 64s-46-24-46-64Z" fill="#f6c3a2"/>
    <circle cx="90" cy="130" r="9" fill="#f29c84" opacity=".5"/><circle cx="150" cy="130" r="9" fill="#f29c84" opacity=".5"/>
    <g class="brows" fill="none" stroke="${color}" stroke-width="3.6" stroke-linecap="round"><path d="M91 94q9-6 18-1M131 93q9-5 18 1"/></g>
    <g class="eyes" fill="#2a2036"><ellipse cx="101" cy="109" rx="5" ry="6.6"/><ellipse cx="139" cy="109" rx="5" ry="6.6"/></g>
    <path d="M119 116q-5 9 3 11" fill="none" stroke="#d98a6a" stroke-width="2.8" stroke-linecap="round"/>
    <path class="mouth" fill="#8d2f3f" stroke="#c2505a" stroke-width="3" stroke-linejoin="round"/>
    <g fill="${light}">${front}</g>${more}</g></g></svg>`;
  const mouth = box.querySelector('.mouth');
  let open = 0;
  const draw = () => {
    open += ((box.dataset.state === 'speaking' ? loudness() : 0) - open) * .45;
    mouth.setAttribute('d', `M104 141q16 ${(9 + open * 20).toFixed(1)} 32 0q-16 ${(7 - open * 5).toFixed(1)}-32 0Z`);
    if (box.isConnected || !box.dataset.seen) requestAnimationFrame(draw);
    if (box.isConnected) box.dataset.seen = 'yes';
  };
  draw();
  return box;
}
