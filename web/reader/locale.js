'use strict';
const labels={
 bookLanguage:['Langue du livre','Book language','Lingua del libro'],
 englishTip:['Point d’anglais','English tip','Nota di inglese'],
 italianTip:['Point d’italien','Italian tip','Nota di italiano'],
 englishBooks:['Roman en anglais · 6 tomes','English novel · 6 volumes','Romanzo in inglese · 6 volumi'],
 italianBooks:['Roman en italien · 6 tomes','Italian novel · 6 volumes','Romanzo in italiano · 6 volumi'],
 phoneReading:['Téléchargez le texte une fois, puis écoutez-le hors ligne avec la voix du téléphone.','Download the text once, then listen offline with your phone’s voice.','Scarica il testo una volta e ascoltalo offline con la voce del telefono.'],
 loadSeries:['Télécharger les 6 tomes · {size} Mo','Get all 6 volumes · {size} MB','Scarica i 6 volumi · {size} MB'],
 getPrince:['Télécharger Il piccolo principe · 93 ko','Get Il piccolo principe · 93 KB','Scarica Il piccolo principe · 93 kB'],
 localBook:['+ Importer un EPUB en anglais','+ Import an English EPUB','+ Importa un EPUB in inglese'],
 computerTip:['Pour les explications de Gemma, gardez l’ordinateur allumé sur le même Wi-Fi. Scannez son QR et touchez « Relier cet ordinateur ».','For explanations from Gemma, keep your computer on and connected to the same Wi-Fi. Scan its QR code and tap “Connect this computer”.','Per le spiegazioni di Gemma, tieni il computer acceso sulla stessa rete Wi-Fi. Scansiona il codice QR e tocca «Collega il computer».'],
 importError:['Import impossible. Vérifiez que le fichier est un EPUB sans DRM.','Import failed. Choose an EPUB without DRM.','Importazione non riuscita. Scegli un EPUB senza DRM.'],
 seriesError:['Téléchargement impossible. Vérifiez votre connexion internet et réessayez.','Download failed. Check your internet connection and try again.','Download non riuscito. Controlla la connessione internet e riprova.'],
 localEnglish:['Sur le téléphone · Lecture avec la voix anglaise','On this phone · English device voice','Sul telefono · Voce inglese del dispositivo'],
 localItalian:['Sur le téléphone · Lecture avec la voix italienne','On this phone · Italian device voice','Sul telefono · Voce italiana del dispositivo'],
 install:['Installer sur Android ↗','Install on Android ↗','Installa su Android ↗'],
 keep:['Choisissez un livre à télécharger en Wi-Fi.','Choose a book to download over Wi-Fi.','Scegli un libro da scaricare tramite Wi-Fi.'],
 teacherHint:['Pour télécharger vos livres, utilisez le même Wi-Fi que votre ordinateur et son adresse HTTPS.','Use your computer’s Wi-Fi and HTTPS address to download books.','Per scaricare i libri usa la stessa rete Wi-Fi del computer e il suo indirizzo HTTPS.'],
 upgrade:['Actualiser','Update','Aggiorna'],
 manage:['Gérer','Manage','Gestisci'],
 text:['Texte','Text','Testo'],
 audio:['Audio','Audio','Audio'],
 both:['Texte et audio','Text and audio','Testo e audio'],
 remove:['Supprimer','Delete','Elimina'],
 confirm:['Supprimer de cet appareil ? Vos signets et les fichiers sur l’ordinateur seront conservés.','Delete from this device? Your bookmarks and the files on your computer will stay.','Eliminare dal dispositivo? I segnalibri e i file sul computer resteranno.'],
 shared:['Les enregistrements partagés seront aussi supprimés pour le volume voisin.','Shared recordings will also be removed from the adjacent volume.','Le registrazioni condivise verranno rimosse anche dal volume adiacente.'],
 cancel:['Annuler','Cancel','Annulla'],
 open:['Ouvrir','Open','Apri'],
 ready:['Disponible hors ligne','Available offline','Disponibile offline'],
 available:['Sur l’ordinateur','On computer','Sul computer'],
 localOnly:['Aucun enregistrement ici. Téléchargez le texte et utilisez les voix du téléphone.','No recording here. Download the text to use phone voices.','Nessuna registrazione. Scarica il testo per usare le voci del telefono.'],
 audioOnly:['Audio seul. Téléchargez le texte pour suivre la lecture.','Audio only. Download the text to read along.','Solo audio. Scarica il testo per seguire la lettura.'],
 phoneOnly:['Connectez-vous au Wi-Fi de Gemma pour télécharger. Les livres enregistrés restent disponibles.','Connect to Gemma’s Wi-Fi to download. Saved books are available offline.','Collegati al Wi-Fi di Gemma per scaricare. I libri salvati sono disponibili offline.'],
 castIt:['Voix des personnages','Character voices','Voci dei personaggi'],
 castHint:['Les voix changent dans les dialogues. Essayez le chapitre 1, page 18.','Voices change during dialogue. Try chapter 1, page 18.','Le voci cambiano nei dialoghi. Prova il capitolo 1, pagina 18.'],
 recorded:['Enregistrement','Recording','Registrazione'],
 partialAudio:['Certains passages seulement','Selected passages only','Solo alcuni passaggi'],
 stopTransfer:['Arrêter le téléchargement','Stop download','Ferma il download'],
 retry:['Réessayer','Retry','Riprova'],
 shelf:['Bibliothèque','Library','Biblioteca'],
 back:['‹ Livres','‹ Books','‹ Libri'],
 chapters:['Chapitres','Chapters','Capitoli'],
 chapter:['Chapitre','Chapter','Capitolo'],
 page:['Page','Page','Pagina'],
 auto:['En continu','Continuous','Continua'],
 play:['Écouter','Play','Ascolta'],
 pause:['Pause','Pause','Pausa'],
 prev:['‹ Préc.','‹ Previous','‹ Indietro'],
 next:['Suiv. ›','Next ›','Avanti ›'],
 resume:['Reprendre','Continue reading','Riprendi'],
 here:['Lire ici','Read here','Leggi da qui'],
 copy:['Copier','Copy','Copia'],
 send:['Partager','Share','Condividi'],
 copied:['Texte copié','Text copied','Testo copiato'],
 hint:['Touchez un mot pour reprendre. Pour traduire, sélectionnez une phrase puis choisissez « Partager » et votre application de traduction.','Tap a word to start there. To translate a phrase, select it, tap Share and choose your translation app.','Tocca una parola per iniziare da lì. Per tradurre una frase, selezionala, tocca Condividi e scegli la tua app di traduzione.'],
 offline:['Lecture hors ligne','Offline reader','Lettura offline'],
 waiting:['Chargement…','Loading…','Caricamento…'],
 saved:['Sur cet appareil','On this device','Su questo dispositivo'],
 sync:['Actualiser les livres','Refresh books','Aggiorna i libri'],
 settings:['Préférences','Preferences','Preferenze'],
 textSize:['Taille du texte','Text size','Dimensione del testo'],
 support:['Langue d’aide','Support language','Lingua di supporto'],
 night:['Mode nuit','Night mode','Modalità notte'],
 host:['Adresse Wi-Fi de Gemma','Gemma Wi-Fi address','Indirizzo Wi-Fi di Gemma'],
 save:['Enregistrer','Save','Salva'],
 noHost:['Indiquez le lien HTTPS local de Gemma.','Enter Gemma’s local HTTPS address.','Inserisci il link HTTPS locale di Gemma.'],
 voice:['Voix locale','Local voice','Voce locale'],
 roles:['Dialogues','Dialogue','Dialoghi'],
 narrator:['Narration','Narration','Narrazione'],
 podcast:['Podcast','Podcast','Podcast'],
 cast:['Podcast en anglais · distribution originale','English podcast · original cast','Podcast inglese · cast originale'],
 missing:['Installez une voix hors ligne sur votre téléphone pour cette langue.','Install an offline voice for this language on your phone.','Installa una voce offline per questa lingua sul telefono.'],
 installVoice:['Installer une voix','Install voice','Installa una voce'],
 voices:['Voix du téléphone','Phone voices','Voci del telefono'],
 download:['Télécharger','Download','Scarica'],
 running:['Gardez le lecteur ouvert pendant le transfert.','Keep the reader open during the transfer.','Tieni aperto il lettore durante il trasferimento.'],
 progress:['Épisodes sur cet appareil','Episodes on this device','Episodi sul dispositivo'],
 playSaved:['Écouter','Listen','Ascolta'],
 podcastHint:['Enregistrez les épisodes en Wi-Fi. Le texte et les voix locales restent disponibles sans le podcast.','Save episodes over Wi-Fi. Text and local voices work without the podcast.','Scarica le puntate in Wi-Fi. Testo e voci locali funzionano anche senza podcast.'],
 noTrack:['Pas de podcast pour ce chapitre. Utilisez la voix locale.','No recording for this chapter. Use the local voice.','Nessuna registrazione per questo capitolo. Usa la voce locale.'],
 noTimes:['Aucun repère ici. La voix locale peut lire ce passage.','No word timing here. The local voice can read this passage.','Nessun tempo sincronizzato qui. La voce locale può leggere questo passaggio.'],
 partial:['Extraits','Excerpts','Estratti'],
 error:['Indisponible. Vérifiez la connexion et l’espace libre.','Unavailable. Check your connection and free storage.','Non disponibile. Controlla la connessione e lo spazio libero.'],
 connection:['Les questions nécessitent une connexion à Gemma.','Questions need a connection to Gemma.','Per le domande serve una connessione a Gemma.'],
 noBooks:['Aucun livre installé. Connectez-vous à Gemma pour télécharger les textes.','No books installed. Connect to Gemma to download the texts.','Nessun libro installato. Connettiti a Gemma per scaricare i testi.'],
 add:['Sur le téléphone, utilisez « Ajouter à l’écran d’accueil » depuis le navigateur.','On your phone, choose Add to Home Screen in the browser.','Sul telefono scegli Aggiungi a schermata Home nel browser.'],
 connectedOnly:['Utilisez le lien HTTPS pour installer et lire hors ligne.','Use the HTTPS link to install and read offline.','Usa il link HTTPS per installare e leggere offline.'],
 speed:['Vitesse','Speed','Velocità'],
 chapterEnd:['Fin du chapitre','End of chapter','Fine del capitolo'],
 done:['Fin du livre','End of book','Fine del libro']
};
const params=new URLSearchParams(location.search);
const native=window.ParliamoNative;
const phoneLanguage=native?navigator.language.split('-')[0].toLowerCase():'';
const saved=(key,fallback)=>{try{return JSON.parse(localStorage.getItem('reader:'+key))??fallback;}catch{return fallback;}};
const save=(key,value)=>{try{localStorage.setItem('reader:'+key,JSON.stringify(value));}catch{/* Ephemeral browser */}};
let lang=params.get('learn')==='en'?'en':params.get('learn')==='it'?'it':saved('lang','it');
let support=chooseSupport(params.get('support'));
if(!native&&params.has('learn')){
  save('lang',lang);save('support:'+lang,support);
  history.replaceState(null,'',location.pathname);
}
function chooseSupport(value){
  const valid=lang==='it'?['fr','en']:['fr','it'];
  const preferred=saved('support:'+lang);
  if(valid.includes(value))return value;
  if(valid.includes(preferred))return preferred;
  return valid.includes(phoneLanguage)?phoneLanguage:'fr';
}
const tr=key=>labels[key][{fr:0,en:1,it:2}[support]];
const $=id=>document.getElementById(id);
const esc=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const json=async path=>{const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('Missing '+path);return r.json();};
let db;
function storage(){
  if(db)return db;
  db=new Promise((ok,fail)=>{
    const req=indexedDB.open('parliamo-reading',1);
    req.onupgradeneeded=()=>req.result.createObjectStore('library');
    req.onsuccess=()=>ok(req.result);req.onerror=()=>fail(req.error);
  });
  return db;
}
async function stored(key,value){
  const tx=(await storage()).transaction('library',value===undefined?'readonly':'readwrite');
  const lib=tx.objectStore('library');
  const request=value===undefined?lib.get(key):value===null?lib.delete(key):lib.put(value,key);
  return new Promise((ok,fail)=>{tx.oncomplete=()=>ok(request.result);tx.onabort=()=>fail(tx.error);});
}
