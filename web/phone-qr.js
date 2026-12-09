/* Local phone links and QR rendering. No network requests or external services. */
'use strict';
window.PhoneQR=(()=>{
  const copy={
    fr:{title:'Ouvrir sur mon téléphone',scan:'Scannez avec l’appareil photo du téléphone, puis suivez la configuration du certificat.',
      secureTitle:'Après avoir installé le certificat',secureScan:'Scannez pour ouvrir le professeur en HTTPS, puis autorisez le microphone.',
      nearby:'Même Wi-Fi. Gardez cet ordinateur allumé et éveillé.',address:'Adresse de l’ordinateur',
      waiting:'Connectez cet ordinateur au Wi-Fi : son adresse apparaîtra ici.',fallback:'Ouvrez cette adresse sur le téléphone.',
      local:'QR créé sur cet ordinateur, sans internet.'},
    en:{title:'Open on my phone',scan:'Scan with your phone camera, then follow the certificate setup.',
      secureTitle:'After installing the certificate',secureScan:'Scan to open the teacher over HTTPS, then allow microphone access.',
      nearby:'Use the same Wi-Fi. Keep this computer on and awake.',address:'Computer address',
      waiting:'Connect this computer to Wi-Fi; its address will appear here.',fallback:'Open this address on your phone.',
      local:'QR created on this computer, without internet.'}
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
  function render(container,network,{secure=false,language='fr'}={}){
    const words=copy[language]||copy.fr,urls=addresses(network,secure);
    container.replaceChildren();container.dataset.verbatim='';container.classList.add('phone-qr');
    const picture=document.createElement('div');picture.className='phone-qr-picture';
    const text=document.createElement('div');text.className='phone-qr-copy';
    const title=document.createElement('h3');title.textContent=secure?words.secureTitle:words.title;text.append(title);
    const description=document.createElement('p');description.textContent=urls.length?(secure?words.secureScan:words.scan):words.waiting;text.append(description);
    const nearby=document.createElement('p');nearby.textContent=words.nearby;text.append(nearby);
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
        const canvas=document.createElement('canvas');canvas.width=canvas.height=size*6;canvas.style.width=size*4+'px';
        canvas.setAttribute('role','img');canvas.setAttribute('aria-label',(secure?words.secureTitle:words.title)+': '+selected);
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
  return {addresses,render};
})();
