'use strict';
// The offline reader can be installed before setting up the teacher's microphone.
fetch('/reader/install.json').then(response=>response.json()).then(({android})=>{
  if(android!==true)return;
  const panel=document.querySelector('#phone-reader-install');
  const language=navigator.language.split('-')[0];
  panel.lang=PhoneQR.android[language]?language:'en';
  panel.querySelector('a').textContent=PhoneQR.android[panel.lang].title;
  panel.hidden=false;
}).catch(()=>{});
let phoneNetworkSnapshot='';
(async function refreshAddresses(){
  const output=document.querySelector('#phone-addresses');
  const secureQR=document.querySelector('#phone-secure-qr');
  try{
    const response=await fetch('/api/network');if(!response.ok)throw new Error('The local server is unavailable.');
    const network=await response.json(),snapshot=JSON.stringify(network);
    if(snapshot===phoneNetworkSnapshot)return;
    phoneNetworkSnapshot=snapshot;output.textContent='';secureQR.hidden=true;
    const reconnect=document.querySelector('#phone-reconnect-note');
    if(network.portable&&reconnect)reconnect.textContent='Next time, start Parliamo on the computer and open your secure bookmark. If the computer\'s Wi-Fi address changes, repeat the portable Phone setup with its new address, then update your bookmark. Your installed certificate remains valid.';
    if(!network.enabled)throw new Error(network.portable
      ? 'Wi-Fi sharing is disabled. On the computer, enable phone sharing with the portable launcher; follow the Phone setup section in INSTALL.md.'
      : 'Wi-Fi sharing is disabled. On the computer, stop Gem Teacher, then run ./start_teacher.sh --lan.');
    if(!network.urls.length){
      output.textContent='Sharing is enabled. Connect the computer to Wi-Fi; the address will appear automatically within a few seconds.';
      return;
    }
    for(const url of new Set([network.stable_url,...network.urls].filter(Boolean))){
      const link=document.createElement('a');link.className='button';link.href=url;link.textContent=url;output.append(link);
    }
    if(PhoneQR.addresses(network,true).length){
      PhoneQR.render(document.querySelector('#phone-secure-code'),network,{secure:true,language:'en'});secureQR.hidden=false;
    }
  }catch(error){phoneNetworkSnapshot='';secureQR.hidden=true;output.textContent=error.message;}
  finally{setTimeout(refreshAddresses,5000);}
})();
