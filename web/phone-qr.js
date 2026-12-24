/* Local phone links and QR rendering. No network requests or external services. */
'use strict';
window.PhoneQR=(()=>{
  const copy={
    fr:{title:'Ouvrir sur mon téléphone',scan:'Scannez avec l’appareil photo du téléphone, puis suivez la configuration du certificat.',
      secureTitle:'Après avoir installé le certificat',secureScan:'Scannez pour ouvrir le professeur en HTTPS, puis autorisez le microphone.',
      nearby:'Même Wi-Fi. Gardez cet ordinateur allumé et éveillé.',address:'Adresse de l’ordinateur',
      waiting:'Connectez cet ordinateur au Wi-Fi : son adresse apparaîtra ici.',fallback:'Ouvrez cette adresse sur le téléphone.',
      local:'QR créé sur cet ordinateur, sans internet.'},
    it:{title:'Apri sul telefono',scan:'Inquadra il codice con la fotocamera e segui le istruzioni per installare il certificato.',
      secureTitle:'Dopo aver installato il certificato',secureScan:'Inquadra il codice per aprire il corso in HTTPS e consenti l’accesso al microfono.',
      nearby:'Usa la stessa rete Wi-Fi. Lascia il computer acceso e attivo.',address:'Indirizzo del computer',
      waiting:'Collega il computer al Wi-Fi per visualizzare il suo indirizzo.',fallback:'Apri questo indirizzo sul telefono.',
      local:'Codice QR creato su questo computer senza Internet.'},
    en:{title:'Open on my phone',scan:'Scan with your phone camera, then follow the certificate setup.',
      secureTitle:'After installing the certificate',secureScan:'Scan to open the teacher over HTTPS, then allow microphone access.',
      nearby:'Use the same Wi-Fi. Keep this computer on and awake.',address:'Computer address',
      waiting:'Connect this computer to Wi-Fi; its address will appear here.',fallback:'Open this address on your phone.',
      local:'QR created on this computer, without internet.'}
  };
  const android={
    fr:{download:'Télécharger pour Android',qr:'QR téléphone',guide:'Guide d’installation',
      pair:'Scannez le QR pour relier l’application à cet ordinateur.',compare:'Après installation, touchez « Relier cet ordinateur » et vérifiez ce code sur le téléphone.',
      title:'Installer les livres sur Android',scan:'Connectez le téléphone au même Wi-Fi, puis scannez ce code avec son appareil photo.',
      nearby:'Après le téléchargement, ouvrez le fichier APK et touchez Installer.'},
    it:{download:'Scarica per Android',qr:'QR per il telefono',guide:'Guida all’installazione',
      pair:'Scansiona il QR per collegare l’app al computer.',compare:'Dopo l’installazione tocca «Collega il computer» e verifica il codice sul telefono.',
      title:'Installa i libri su Android',scan:'Collega il telefono alla stessa rete Wi-Fi e inquadra il codice con la fotocamera.',
      nearby:'Dopo il download, apri il file APK e tocca Installa.'},
    en:{download:'Download for Android',qr:'Phone QR',guide:'Installation guide',
      pair:'Scan the QR to connect your reader to this computer.',compare:'After installation tap “Connect this computer” and match this code on the phone.',
      title:'Install the books on Android',scan:'Connect your phone to the same Wi-Fi and scan this code with its camera.',
      nearby:'After downloading, open the APK file and tap Install.'}
  };
  function addresses(network,secure=false){
    if(!network?.enabled)return [];
    const values=secure?network.urls:network.setup_urls;
    return [...new Set((Array.isArray(values)?values:[]).filter(value=>{
      try{
        const url=new URL(value),parts=url.hostname.split('.').map(Number);
        const privateIP=parts.length===4&&parts.every(n=>Number.isInteger(n)&&n>=0&&n<=255)&&
          (parts[0]===10||parts[0]===172&&parts[1]>=16&&parts[1]<=31||parts[0]===192&&parts[1]===168);
        return privateIP&&url.protocol===(secure?'https:':'http:')&&url.pathname===(secure?'/':'/phone.html')&&
          !url.username&&!url.password&&!url.search&&!url.hash;
      }catch{return false;}
    }))];
  }
  function render(container,network,{secure=false,language='fr',installer=false}={}){
    const words=copy[language]||copy.fr;
    const labels=installer?(android[language]||android.fr):words;
    // Keep only the validated private host and port, including portable port mappings.
    const urls=addresses(network,secure).map(url=>installer?new URL('/reader/install/',url).href:url);
    const secureSetup=secure&&!installer;
    container.replaceChildren();container.dataset.verbatim='';container.classList.add('phone-qr');
    const picture=document.createElement('div');picture.className='phone-qr-picture';
    const text=document.createElement('div');text.className='phone-qr-copy';
    const title=document.createElement('h3');title.textContent=secureSetup?words.secureTitle:labels.title;text.append(title);
    const description=document.createElement('p');description.textContent=urls.length?(secureSetup?words.secureScan:labels.scan):words.waiting;text.append(description);
    const nearby=document.createElement('p');nearby.textContent=labels.nearby;text.append(nearby);
    container.append(text);
    if(!urls.length)return;
    const preferred=[network.phone_host,location.hostname].find(host=>urls.some(value=>new URL(value).hostname===host));
    let selected=urls.find(value=>new URL(value).hostname===preferred)||urls[0];
    const link=document.createElement('a');link.className='phone-link';link.target='_blank';link.rel='noreferrer';text.append(link);
    const local=document.createElement('small');text.append(local);
    function draw(){
      link.href=selected;link.textContent=selected;picture.replaceChildren();
      try{
        const qr=qrcodegen.QrCode.encodeText(selected,qrcodegen.QrCode.Ecc.MEDIUM),size=qr.size+8;
        const canvas=document.createElement('canvas');canvas.width=canvas.height=size*6;canvas.style.width=size*(installer?6:4)+'px';
        canvas.setAttribute('role','img');canvas.setAttribute('aria-label',title.textContent+': '+selected);
        const context=canvas.getContext('2d');context.fillStyle='#fff';context.fillRect(0,0,canvas.width,canvas.height);context.fillStyle='#000';
        for(let y=0;y<qr.size;y++)for(let x=0;x<qr.size;x++)if(qr.getModule(x,y))context.fillRect((x+4)*6,(y+4)*6,6,6);
        picture.append(canvas);container.prepend(picture);local.textContent=words.local;
      }catch{picture.remove();local.textContent=words.fallback;}
    }
    if(urls.length>1){
      const label=document.createElement('label');label.className='phone-qr-address';label.append(words.address);
      const select=document.createElement('select');select.className='input';
      for(const value of urls){const option=document.createElement('option');option.value=value;option.textContent=new URL(value).host;select.append(option);}
      select.value=selected;select.addEventListener('change',()=>{selected=select.value;draw();});label.append(select);text.insertBefore(label,link);
    }
    draw();
  }
  return {addresses,render,android};
})();
