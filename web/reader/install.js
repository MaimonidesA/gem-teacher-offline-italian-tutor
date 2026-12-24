'use strict';
const byId=id=>document.getElementById(id);
const copy={
  en:{
    ...Object.fromEntries(Array.from(document.querySelectorAll('[data-text]'),el=>[el.dataset.text,el.textContent])),
    address:'Teacher address',copied:'Copied',manual:'Tap the selected address and choose Copy.',
    language:'Language',checking:'Checking for your app…',
    missing:'There’s no APK on this computer yet. You can use the web reader below.',
    error:'Couldn’t reach Gem Teacher. Check your Wi-Fi and keep the computer awake.'
  },
  fr:{
    language:'Langue',title:'Livres hors ligne',
    intro:'Lisez et écoutez en italien ou en anglais, même quand votre ordinateur est éteint.',
    checking:'Recherche de votre application…',download:'Télécharger l’APK',retry:'Réessayer',
    missing:'Aucun APK sur cet ordinateur pour le moment. Utilisez le lecteur web ci-dessous.',
    error:'Gem Teacher est inaccessible. Vérifiez le Wi-Fi et gardez l’ordinateur allumé.',
    install:'Ouvrez l’APK dans Téléchargements et touchez Installer ou Mettre à jour.',
    connectApp:'Relier cet ordinateur',match:'Confirmez uniquement si le code affiché dans l’application correspond à celui de l’ordinateur.',
    local:'Télécharger depuis cet ordinateur en Wi-Fi',
    connect:'Gardez les deux appareils sur le même Wi-Fi. Pour les livres de l’ordinateur, revenez ici après l’installation.',
    save:'Choisissez un livre. Téléchargez le texte, l’audio ou les deux avant de vous déconnecter.',
    address:'Adresse du professeur',copy:'Copier',copied:'Adresse copiée',manual:'Touchez l’adresse sélectionnée et choisissez Copier.',
    certificate:'Installez le certificat de cet ordinateur sur Android.',
    pair:'Collez l’adresse HTTPS dans Aa → Adresse Wi-Fi de Gemma. Touchez Actualiser les livres.',
    alternative:'iPhone ou navigateur web',setup:'Configurez d’abord le HTTPS sur le téléphone',
    home:'Ouvrez le lecteur et choisissez Sur l’écran d’accueil dans votre navigateur.',open:'Ouvrir le lecteur'
  },
  it:{
    language:'Lingua',title:'Libri offline',
    intro:'Leggi e ascolta in italiano o in inglese, anche a computer spento.',
    checking:'Ricerca dell’app…',download:'Scarica l’APK',retry:'Riprova',
    missing:'Su questo computer non c’è ancora un APK. Puoi usare il lettore web qui sotto.',
    error:'Gem Teacher non è raggiungibile. Controlla il Wi-Fi e lascia il computer acceso.',
    install:'Apri l’APK nei Download e tocca Installa o Aggiorna.',
    connectApp:'Collega il computer',match:'Conferma solo se il codice nell’app corrisponde a quello sul computer.',
    local:'Scarica dal computer tramite Wi-Fi',
    connect:'Usa lo stesso Wi-Fi sui due dispositivi. Per i libri del computer, torna qui dopo l’installazione.',
    save:'Scegli un libro. Scarica il testo, l’audio o entrambi prima di disconnetterti.',
    address:'Indirizzo dell’insegnante',copy:'Copia',copied:'Indirizzo copiato',manual:'Tocca l’indirizzo selezionato e scegli Copia.',
    certificate:'Installa il certificato del computer su Android.',
    pair:'Incolla l’indirizzo HTTPS in Aa → Indirizzo Wi-Fi di Gemma. Tocca Aggiorna i libri.',
    alternative:'iPhone o browser web',setup:'Prima configura HTTPS sul telefono',
    home:'Apri il lettore e scegli Aggiungi alla schermata Home nel browser.',open:'Apri il lettore'
  }
};
let statusKey='checking',pairing=false,certificate='',teacherOrigin='';
const githubAPK='https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/raw/refs/heads/main/resources/reader/Parliamo-Reader.apk';
const picker=byId('language');
picker.value=(navigator.languages||[navigator.language]).map(tag=>tag.split('-')[0]).find(lang=>copy[lang])||'en';

function render() {
  const words=copy[picker.value];
  document.documentElement.lang=picker.value;
  document.title='Parliamo · '+words.title;
  picker.setAttribute('aria-label',words.language);
  byId('host').setAttribute('aria-label',words.address);
  byId('copied').textContent='';
  const showPair=pairing&&!statusKey;
  const quick=showPair&&teacherOrigin&&certificate&&/^https:\/\/[0-9.]+(?::\d+)?$/.test(teacherOrigin);
  byId('connect-app').hidden=!quick;
  byId('connect-reader').removeAttribute('href');
  if(quick){
    const query='pair?host='+encodeURIComponent(teacherOrigin)+'&ca='+certificate;
    byId('connect-reader').href=/Android.*Chrome/i.test(navigator.userAgent)
      ?'intent://'+query+'#Intent;scheme=parliamo;package=org.parliamo.books;end'
      :'parliamo://'+query;
  }
  byId('certificate').hidden=byId('pairing').hidden=!showPair||!!quick;
  byId('local-apk').hidden=!showPair;
  byId('download').href=showPair?githubAPK:'/reader/android.apk';
  document.querySelectorAll('[data-text]').forEach(node=>node.textContent=words[node.dataset.text]);
  byId('status').textContent=words[statusKey]||'';
  byId('status').hidden=!statusKey;
  byId('retry').hidden=statusKey===''||statusKey==='checking';
  byId('ready').hidden=!!statusKey;
}

async function checkApp() {
  statusKey='checking';
  render();
  try {
    const response=await fetch('/reader/install.json',{cache:'no-store'});
    if(!response.ok)throw Error();
    const info=await response.json();
    statusKey=info.android===true?'':'missing';
    pairing=info.paired===false;
    if(pairing){
      try{
        const data=await (await fetch('/reader/pair.json')).json();
        if(/^[A-Za-z0-9_-]{400,4096}$/.test(data.ca))certificate=data.ca;
      }catch{/* Older servers still support manual setup. */}
    }
  } catch {
    statusKey='error';
  }
  render();
}

async function readerAddress() {
  // A phone can reach a different HTTPS port on the same teacher host.
  const desktop=['localhost','127.0.0.1'].includes(location.hostname);
  let origin=!desktop&&location.protocol==='https:'?location.origin:'';
  if(!origin){
    byId('setup').hidden=desktop;
    try {
      const response=await fetch('/api/network');
      if(!response.ok)return;
      const network=await response.json();
      if(!network.enabled)return;
      for(const value of [...(network.urls||[]),network.stable_url]){
        if(!value)continue;
        const url=new URL(value);
        if(url.protocol!=='https:'||url.username||url.password)continue;
        if(desktop){
          // A phone needs a LAN address. Loopback always points back at itself.
          if(!/^(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+$/.test(url.hostname))continue;
          if(!origin||url.hostname===network.phone_host)origin=url.origin;
        }else if(url.hostname===location.hostname){
          origin=url.origin;
          break;
        }
      }
    } catch { return; }
  }
  if(!origin)return;
  byId('host').value=origin;
  if(/^https:\/\/(10\.\d+|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+(:\d+)?$/.test(origin))teacherOrigin=origin;
  render();
  byId('connection').hidden=false;
  if(!desktop)byId('browser').href=origin+'/reader/';
}
byId('copy').onclick=async()=>{
  const input=byId('host');
  input.focus();
  input.select();
  let copied=false;
  try {
    await navigator.clipboard.writeText(input.value);
    copied=true;
  } catch {
    // Android browsers on the HTTP setup page may support selection only.
    try { copied=document.execCommand('copy'); } catch { /* Leave the address selected. */ }
  }
  byId('copied').textContent=copy[picker.value][copied?'copied':'manual'];
};
picker.onchange=render;
byId('retry').onclick=checkApp;
checkApp();
readerAddress();
