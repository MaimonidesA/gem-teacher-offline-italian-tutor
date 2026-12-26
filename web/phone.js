// Parliamo on a phone. The computer shows a code to scan; the phone, which arrives here by that code, installs the app and links it.
import './icons.js';
import './words.js';
import {explain, get, post} from './api.js';
import {NAMES, addWords, lang, saved, setLang, t} from '/reader/text.js';
import {choice, dress, el, icon} from '/reader/ui.js';

addWords({
  phoneTitle: ['Parliamo sur ton téléphone', 'Parliamo on your phone', 'Parliamo sul telefono'],
  phoneAbout: ['Lis et écoute où tu veux, même sans connexion. À la maison, parle aussi avec ton professeur.', 'Read and listen anywhere, even offline. At home, talk with your teacher too.', 'Leggi e ascolta dove vuoi, anche offline. A casa parli anche con la tua insegnante.'],
  allow: ['Autoriser les téléphones de mon Wi-Fi', 'Allow the phones on my Wi-Fi', 'Consenti i telefoni del mio Wi-Fi'],
  allowHow: ['Tout reste chez toi : le téléphone parle directement à cet ordinateur. Ceux qui utilisent ton Wi-Fi verront aussi les profils.', 'Everything stays at home: the phone talks directly to this computer. Other people on your Wi-Fi will see the profiles too.', 'Tutto resta a casa: il telefono parla direttamente con questo computer. Anche chi usa il tuo Wi-Fi vedrà i profili.'],
  allowPortable: ['Sur cet ordinateur, lance {file} dans le dossier de Parliamo. Le code apparaîtra ici.', 'On this computer, run {file} in the Parliamo folder. The code will appear here.', 'Su questo computer avvia {file} nella cartella di Parliamo. Il codice apparirà qui.'],
  forbid: ['Ne plus autoriser les téléphones', 'Stop allowing phones', 'Non consentire più i telefoni'],
  noWifi: ['Connecte cet ordinateur au Wi-Fi : le code apparaîtra ici.', 'Connect this computer to the Wi-Fi: the code will appear here.', 'Collega questo computer al Wi-Fi: il codice apparirà qui.'],
  scan: ['Scanne ce code avec l’appareil photo du téléphone', 'Scan this code with your phone’s camera', 'Inquadra questo codice con la fotocamera del telefono'],
  sameWifi: ['Le téléphone doit être sur le même Wi-Fi que cet ordinateur. Tu peux aussi y taper cette adresse :', 'The phone must be on the same Wi-Fi as this computer. You can also type this address there:', 'Il telefono deve usare lo stesso Wi-Fi di questo computer. Puoi anche digitare questo indirizzo:'],
  codeHere: ['Code de cet ordinateur, à comparer dans l’app', 'This computer’s code, to compare in the app', 'Codice di questo computer, da confrontare nell’app'],
  friends: ['Partager l’app avec des amis', 'Share the app with friends', 'Condividi l’app con gli amici'],
  friendsHow: ['Les livres et l’audio marchent sans ordinateur. Envoie ce lien ou fais scanner ce code (Android) :', 'The books and their audio work without a computer. Send this link or let them scan this code (Android):', 'I libri e l’audio funzionano senza computer. Manda questo link o fai inquadrare il codice (Android):'],
  install: ['Installe l’app', 'Install the app', 'Installa l’app'],
  installHow: ['Ouvre le fichier téléchargé et touche « Installer ». Si Android le demande, autorise ton navigateur à installer des applications.', 'Open the downloaded file and tap “Install”. If Android asks, allow your browser to install apps.', 'Apri il file scaricato e tocca «Installa». Se Android lo chiede, consenti al browser di installare app.'],
  download: ['Télécharger l’app', 'Download the app', 'Scarica l’app'],
  link: ['Relie-la à ton ordinateur', 'Link it to your computer', 'Collegala al computer'],
  linkHow: ['Vérifie que l’app montre bien le code {code}. Tes livres et ton professeur t’y attendent.', 'Check that the app shows the code {code}. Your books and your teacher are waiting there.', 'Controlla che l’app mostri il codice {code}. I tuoi libri e la tua insegnante ti aspettano lì.'],
  linkNow: ['Relier l’app', 'Link the app', 'Collega l’app'],
  browser: ['Sans l’app, dans le navigateur', 'Without the app, in the browser', 'Senza app, nel browser'],
  trust: ['Installe le certificat de ton ordinateur : le microphone en a besoin.', 'Install your computer’s certificate: the microphone needs it.', 'Installa il certificato del computer: serve al microfono.'],
  trustApple: ['Ouvre Réglages > Profil téléchargé, installe-le, puis active-le dans Général > Informations > Réglages de confiance des certificats.', 'Open Settings > Profile Downloaded and install it, then turn it on in General > About > Certificate Trust Settings.', 'Apri Impostazioni > Profilo scaricato e installalo, poi attivalo in Generali > Info > Impostazioni attendibilità certificati.'],
  trustAndroid: ['Dans les paramètres, cherche « Installer un certificat », choisis « Certificat CA », puis le fichier téléchargé.', 'In the settings, search for “Install a certificate”, choose “CA certificate”, then the downloaded file.', 'Nelle impostazioni cerca «Installa un certificato», scegli «Certificato CA», poi il file scaricato.'],
  certificate: ['Télécharger le certificat', 'Download the certificate', 'Scarica il certificato'],
  openPage: ['Ouvre ton professeur et ajoute la page à l’écran d’accueil.', 'Open your teacher and add the page to your home screen.', 'Apri la tua insegnante e aggiungi la pagina alla schermata Home.'],
  openNow: ['Ouvrir Parliamo', 'Open Parliamo', 'Apri Parliamo'],
  back: ['Retour au professeur', 'Back to the teacher', 'Torna all’insegnante'],
});

const PUBLIC = 'https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/releases/latest/download/Parliamo-Reader.apk';
const mobile = /Android|iPhone|iPad/.exec(navigator.userAgent)?.[0], local = ['localhost', '127.0.0.1'].includes(location.hostname);
let network, pair, drawn;

dress();
if (!saved('ui') && navigator.language.slice(0, 2) in NAMES) setLang(navigator.language.slice(0, 2));

/** A code for the camera of a phone. */
function code(text) {
  const qr = qrcodegen.QrCode.encodeText(text, qrcodegen.QrCode.Ecc.LOW), box = document.createElement('template');
  let path = '';
  for (let y = 0; y < qr.size; y++) for (let x = 0; x < qr.size; x++) if (qr.getModule(x, y)) path += `M${x} ${y}h1v1h-1z`;
  box.innerHTML = `<svg class="qr" viewBox="-3 -3 ${qr.size + 6} ${qr.size + 6}" role="img"><path d="${path}"/></svg>`;
  return box.content.firstChild;
}

const link = address => el('a.link', {href: address}, address.replace(/^https?:\/\//, ''));
const step = (n, title, ...children) => el('section.step', {}, el('i', {}, String(n)), el('div', {}, el('h2', {}, t(title)), ...children));

function onComputer() {
  const {enabled, portable, hosts = [], http} = network, address = `http://${hosts[0]}:${http}/phone.html`;
  return [
    !enabled && portable && el('section.panel-card', {}, el('p', {}, t('allowPortable', {file: /Win/.test(navigator.platform) ? 'start_phone.cmd' : 'start_phone.sh'}))),
    !enabled && !portable && el('section.panel-card', {}, el('button.main', {disabled: !local, onclick: event => share(true, event.currentTarget)}, icon('phone'), t('allow')), el('p.soft', {}, t('allowHow'))),
    enabled && !hosts.length && el('section.panel-card', {}, el('p', {}, t('noWifi'))),
    enabled && hosts.length > 0 && el('section.panel-card.scan', {}, code(address), el('div', {}, el('h2', {}, t('scan')), el('p.soft', {}, t('sameWifi')),
      hosts.map(host => link(`http://${host}:${http}/phone.html`)), el('p.soft', {}, t('codeHere')), el('b.code', {}, pair.code))),
    el('details.panel-card', {}, el('summary', {}, t('friends')), el('div.scan', {}, code(PUBLIC), el('div', {}, el('p.soft', {}, t('friendsHow')), link(PUBLIC)))),
    enabled && !portable && local && el('button.quiet', {onclick: event => share(false, event.currentTarget)}, t('forbid')),
  ];
}

function onPhone() {
  const android = mobile === 'Android', secure = `https://${location.hostname}:${network.https}`;
  const query = `pair?host=${encodeURIComponent(secure)}&ca=${pair.ca}`;
  const browser = [step(1, 'trust', el('p.soft', {}, t(android ? 'trustAndroid' : 'trustApple')), el('a.main', {href: '/phone-ca.crt'}, icon('get'), t('certificate'))),
    step(2, 'openPage', el('a.main', {href: secure + '/'}, t('openNow')))];
  return !android ? browser : [
    step(1, 'install', el('a.main', {href: '/reader/android.apk'}, icon('get'), t('download')), el('p.soft', {}, t('installHow'))),
    pair.ca && step(2, 'link', el('a.main', {href: /Chrome/.test(navigator.userAgent) ? `intent://${query}#Intent;scheme=parliamo;end` : 'parliamo://' + query}, icon('phone'), t('linkNow')),
      el('p.soft', {}, t('linkHow', pair))),
    pair.ca && el('details.panel-card', {}, el('summary', {}, t('browser')), browser)];
}

function draw() {
  document.documentElement.lang = lang;
  document.title = t('phoneTitle');
  document.body.replaceChildren(el('main.phone-page', {}, el('header.head', {}, el('a.logo', {href: '/'}, el('img', {src: '/reader/icon.svg', alt: ''}), 'Parliamo'),
    choice(t('language'), Object.keys(NAMES).map(code => [code, code.toUpperCase()]), lang, code => { setLang(code); draw(); })),
  el('h1', {}, t('phoneTitle')), el('p.soft', {}, t('phoneAbout')), ...(mobile && !local ? onPhone() : onComputer()).filter(Boolean),
  !mobile && el('a.quiet', {href: '/'}, t('back'))));
}

/** Let phones in, or not. The teacher starts again, which takes a second. */
async function share(on, button) {
  button.disabled = true;
  await post('phones', {on}).catch(explain);
  for (let tries = 40; network.enabled !== on && tries--;) {
    await new Promise(done => setTimeout(done, 250));
    await look();
  }
}

/** Follow the network: the address of this computer can change while the page is open. */
async function look() {
  try {
    const found = await get('network'), known = found.enabled ? await (await fetch('/reader/pair.json')).json() : {};
    if (drawn === JSON.stringify(found)) return;
    [network, pair, drawn] = [found, known, JSON.stringify(found)];
    draw();
  } catch (error) {
    if (!drawn) explain(error);
  }
}

await look();
setInterval(look, 1500);
