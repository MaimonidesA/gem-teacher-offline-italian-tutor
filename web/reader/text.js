// Every word of the interface, in the three app languages: [français, English, italiano].
const TEXT = {
  // First visit
  welcome: ['Lis, écoute, comprends.', 'Read, listen, understand.', 'Leggi, ascolta, capisci.'],
  iSpeak: ['Langue de l’app', 'App language', 'Lingua dell’app'],
  iLearn: ['Je veux apprendre', 'I want to learn', 'Voglio imparare'],
  it: ['l’italien', 'Italian', 'l’italiano'],
  en: ['l’anglais', 'English', 'l’inglese'],
  start: ['Commencer', 'Start', 'Inizia'],
  // Library
  library: ['Bibliothèque', 'Library', 'Biblioteca'],
  resume: ['Reprendre', 'Continue', 'Riprendi'],
  otherBooks: ['Autres livres', 'Other books', 'Altri libri'],
  volume: ['Tome {n}', 'Volume {n}', 'Volume {n}'],
  addBook: ['Ajouter un livre EPUB', 'Add an EPUB book', 'Aggiungi un libro EPUB'],
  adding: ['Lecture du livre…', 'Reading the book…', 'Lettura del libro…'],
  addFailed: ['Ce fichier EPUB n’a pas pu être lu.', 'This EPUB file could not be read.', 'Non è stato possibile leggere questo EPUB.'],
  removeBook: ['Retirer ce livre', 'Remove this book', 'Rimuovi questo libro'],
  update: ['Une nouvelle version de l’app est disponible.', 'A new version of the app is available.', 'È disponibile una nuova versione dell’app.'],
  getUpdate: ['Télécharger', 'Download', 'Scarica'],
  // Book
  chapters: ['Chapitres', 'Chapters', 'Capitoli'],
  chapter: ['Chapitre {n}', 'Chapter {n}', 'Capitolo {n}'],
  listen: ['Écouter', 'Listen', 'Ascolta'],
  read: ['Lire', 'Read', 'Leggi'],
  getAll: ['Tout télécharger', 'Download all', 'Scarica tutto'],
  left: ['reste {size}', '{size} left', 'restano {size}'],
  stop: ['Arrêter', 'Stop', 'Ferma'],
  offline: ['Disponible hors connexion', 'Available offline', 'Disponibile offline'],
  free: ['Libérer {size}', 'Free up {size}', 'Libera {size}'],
  freeAsk: ['Supprimer les enregistrements de ce livre de cet appareil ? Tu pourras les retélécharger.', 'Remove this book’s recordings from this device? You can download them again.', 'Rimuovere le registrazioni di questo libro dal dispositivo? Potrai scaricarle di nuovo.'],
  cast: ['Livre audio à plusieurs voix · voix de synthèse', 'Full-cast audiobook · synthetic voices', 'Audiolibro a più voci · voci sintetiche'],
  podcast: ['Podcast officiel, joué par des comédiens', 'The official podcast, performed by a full cast', 'Il podcast ufficiale, recitato da un cast completo'],
  human: ['Lu par {who}', 'Read by {who}', 'Letto da {who}'],
  deviceVoice: ['Lu par la voix de cet appareil', 'Read by this device’s voice', 'Letto dalla voce di questo dispositivo'],
  // Reading
  play: ['Écouter', 'Play', 'Ascolta'],
  pause: ['Pause', 'Pause', 'Pausa'],
  back: ['Reculer de 15 secondes', 'Back 15 seconds', 'Indietro di 15 secondi'],
  ahead: ['Avancer de 15 secondes', 'Forward 15 seconds', 'Avanti di 15 secondi'],
  speed: ['Vitesse', 'Speed', 'Velocità'],
  follow: ['Suivre la voix', 'Follow the voice', 'Segui la voce'],
  next: ['Chapitre suivant', 'Next chapter', 'Capitolo successivo'],
  previous: ['Chapitre précédent', 'Previous chapter', 'Capitolo precedente'],
  nextVolume: ['Tome suivant', 'Next volume', 'Volume successivo'],
  finished: ['Fin du livre', 'The end', 'Fine del libro'],
  here: ['Écouter ici', 'Listen here', 'Ascolta qui'],
  translate: ['Traduire', 'Translate', 'Traduci'],
  askTeacher: ['Demander à Gemma', 'Ask Gemma', 'Chiedi a Gemma'],
  talkAbout: ['En parler avec Gemma', 'Talk about it with Gemma', 'Parlarne con Gemma'],
  tip: ['Expression du chapitre', 'Chapter expression', 'Espressione del capitolo'],
  noTime: ['Ce passage n’est pas dans l’enregistrement.', 'This passage is not in the recording.', 'Questo passaggio non è nella registrazione.'],
  sleep: ['Minuterie', 'Sleep timer', 'Timer'],
  sleepOff: ['Désactivée', 'Off', 'Disattivato'],
  sleepEnd: ['Fin du chapitre', 'End of chapter', 'Fine del capitolo'],
  // Problems
  loading: ['Chargement…', 'Loading…', 'Caricamento…'],
  offlineNow: ['Pas de connexion. Le téléchargement reprendra tout seul.', 'No connection. The download will resume by itself.', 'Nessuna connessione. Il download riprenderà da solo.'],
  noSpace: ['Il n’y a plus assez de place sur cet appareil.', 'There is not enough free space on this device.', 'Non c’è abbastanza spazio su questo dispositivo.'],
  needNet: ['Connecte-toi à Internet une première fois pour télécharger ce chapitre.', 'Go online once to download this chapter.', 'Collegati a Internet una volta per scaricare questo capitolo.'],
  noPlay: ['Cet enregistrement n’a pas pu être lu.', 'This recording could not be played.', 'Non è stato possibile riprodurre questa registrazione.'],
  noVoice: ['Cet appareil n’a pas encore de voix hors connexion pour cette langue.', 'This device has no offline voice for this language yet.', 'Questo dispositivo non ha ancora una voce offline per questa lingua.'],
  getVoice: ['Installer une voix', 'Install a voice', 'Installa una voce'],
  retry: ['Réessayer', 'Try again', 'Riprova'],
  // Settings
  settings: ['Réglages', 'Settings', 'Impostazioni'],
  textSize: ['Taille du texte', 'Text size', 'Dimensione del testo'],
  theme: ['Thème', 'Theme', 'Tema'],
  auto: ['Auto', 'Auto', 'Auto'],
  light: ['Clair', 'Light', 'Chiaro'],
  sepia: ['Sépia', 'Sepia', 'Seppia'],
  dark: ['Sombre', 'Dark', 'Scuro'],
  delay: ['Décalage de l’écouteur Bluetooth', 'Bluetooth headphone delay', 'Ritardo delle cuffie Bluetooth'],
  computer: ['Professeur sur ordinateur', 'Teacher on a computer', 'Insegnante sul computer'],
  computerHow: ['Facultatif : ouvre « Téléphone » dans Gem Teacher sur ton ordinateur et scanne le code pour parler avec Gemma et retrouver tes livres personnels.', 'Optional: open “Phone” in Gem Teacher on your computer and scan the code to talk with Gemma and get your personal books.', 'Facoltativo: apri «Telefono» in Gem Teacher sul computer e scansiona il codice per parlare con Gemma e ritrovare i tuoi libri personali.'],
  openTeacher: ['Ouvrir le professeur', 'Open the teacher', 'Apri l’insegnante'],
  away: ['Ton ordinateur ne répond pas. Il doit être allumé et sur le même Wi-Fi. Si son adresse a changé, scanne à nouveau le code.', 'Your computer is not responding. It must be on and on the same Wi-Fi. If its address has changed, scan the code again.', 'Il computer non risponde. Deve essere acceso e sullo stesso Wi-Fi. Se il suo indirizzo è cambiato, scansiona di nuovo il codice.'],
  unlink: ['Dissocier', 'Unlink', 'Scollega'],
  pairTitle: ['Associer cet ordinateur ?', 'Link this computer?', 'Collegare questo computer?'],
  pairCheck: ['Compare ce code avec celui affiché sur l’ordinateur. S’ils sont différents, annule.', 'Compare this code with the one on your computer. If they differ, cancel.', 'Confronta questo codice con quello sul computer. Se sono diversi, annulla.'],
  pairYes: ['Les codes sont identiques', 'The codes match', 'I codici coincidono'],
  pairBad: ['Ce lien n’est pas valide. Scanne à nouveau le code sur l’ordinateur.', 'This link is not valid. Scan the code on the computer again.', 'Questo link non è valido. Scansiona di nuovo il codice sul computer.'],
  cancel: ['Annuler', 'Cancel', 'Annulla'],
  about: ['Crédits et licences', 'Credits and licences', 'Crediti e licenze'],
  close: ['Fermer', 'Close', 'Chiudi'],
  installApp: ['Installer l’app Android', 'Install the Android app', 'Installa l’app Android'],
};

/** The pages of the teacher bring their own words. */
export const addWords = more => Object.assign(TEXT, more);

export const NAMES = {fr: 'Français', en: 'English', it: 'Italiano'};
const ORDER = ['fr', 'en', 'it'];

const stored = (key, fallback) => {
  try {
    return JSON.parse(localStorage.getItem('reader:' + key)) ?? fallback;
  } catch {
    return fallback;
  }
};

/** Settings and places in books. They survive updates of the app. */
export const saved = stored;
export const save = (key, value) => localStorage.setItem('reader:' + key, JSON.stringify(value));

/** The app's language: French unless the reader chooses otherwise. */
export let lang = ORDER.includes(stored('ui')) ? stored('ui') : 'fr';
export function setLang(value) {
  lang = value;
  save('ui', value);
  document.documentElement.lang = value;
}

export function t(key, values) {
  const text = TEXT[key]?.[ORDER.indexOf(lang)] ?? key;
  return values ? text.replace(/\{(\w+)\}/g, (_, name) => values[name]) : text;
}

const number = (value, digits) => value.toLocaleString(lang, {maximumFractionDigits: digits});

export function size(bytes) {
  const [unit, scale] = bytes < 1e9 ? [lang === 'fr' ? 'Mo' : 'MB', 1e6] : [lang === 'fr' ? 'Go' : 'GB', 1e9];
  return number(Math.max(bytes / scale, .1), bytes < 1e7 || bytes >= 1e9 ? 1 : 0) + '\u00a0' + unit;
}

/** 4:07 for a position, 11 h 40 or 35 min for a length. */
export function clock(ms) {
  const s = Math.max(0, Math.floor(ms / 1000)), h = Math.floor(s / 3600);
  const tail = String(s % 60).padStart(2, '0');
  return h ? `${h}:${String(Math.floor(s / 60) % 60).padStart(2, '0')}:${tail}` : `${Math.floor(s / 60)}:${tail}`;
}

export function length(seconds) {
  const minutes = Math.max(1, Math.round(seconds / 60));
  return minutes < 60 ? `${minutes}\u00a0min` : `${Math.floor(minutes / 60)}\u00a0h\u00a0${String(minutes % 60).padStart(2, '0')}`;
}
