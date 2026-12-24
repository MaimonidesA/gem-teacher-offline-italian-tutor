'use strict';

// The support choice is saved on the learner profile for each course.
function supportCodes(target) {
  return target==='en' ? ['fr','it'] : ['fr','en'];
}

function supportOptions(target,selected) {
  const labels={fr:'Français',it:'Italiano',en:'English'};
  return supportCodes(target).map(code=>
    `<option value="${code}" ${code===selected?'selected':''}>${labels[code]}</option>`).join('');
}

function syncSupportPicker(settings) {
  const select=$('#support-language');
  if(select.dataset.target!==settings.target) {
    select.innerHTML=supportOptions(settings.target,settings.base);
    select.dataset.target=settings.target;
  }
  select.value=settings.base;
}

async function switchLearningTarget(event) {
  const target=event.target.value;
  if(state.busy||state.translating) return updateChrome();
  const draft=$('#chat-input')?.value;
  if(state.session&&draft!==undefined) sessionStorage.setItem(draftKey(),draft);
  state.busy=true;
  $('#support-language').disabled=$('#target-language').disabled=true;
  try {
    state.handsfree=false;
    window.StoryTime?.pause();
    await stopRecording(false);
    audioPlayer.stop();
    await api('/api/settings',{target});
    Object.assign(state,{view:'learn',unit:1,session:null,lastRequest:null,lastResult:null,review:null,search:''});
    await refresh();
    render();
    window.scrollTo({top:0,behavior:'instant'});
    toast(`Votre parcours en ${names[target]} est prêt.`);
  } catch(error) {
    toast(errorText(error));
    updateChrome();
  } finally {
    state.busy=false;
    $('#support-language').disabled=$('#target-language').disabled=false;
  }
}

function englishSample(topic,base) {
  const [sentence,fr,it]=topic.phrases[0],meaning=base==='it'?it:fr;
  const listen=base==='it'?'Ascolta':'Écouter';
  const line=(language,text)=>`<button lang="${language}" data-study-voice="${esc(text)}" aria-label="${listen} · ${esc(text)}">${esc(text)} ${icon('volume')}</button>`;
  return `<div class="english-example" data-verbatim>
    <strong>${esc(topic.title)}</strong>
    ${line('en',sentence)}
    ${line(base,meaning)}
  </div>`;
}

function readerURL({target,base}) {
  return '/reader/?'+new URLSearchParams({learn:target,support:base});
}

function readerLink(settings) {
  if(!['en','it'].includes(settings.target)) return installerLinks(settings.base);
  const label={fr:'Livres hors ligne',it:'Libri offline',en:'Offline books'}[settings.base];
  return `<div class="reader-actions" data-verbatim>
    <a class="reader-link" href="${esc(readerURL(settings))}">${icon('book')}${label}${icon('arrow')}</a>
    ${installerLinks(settings.base)}
  </div>`;
}

function installerLinks(language) {
  const words=PhoneQR.android[language];
  return `<div id="reader-install" data-verbatim hidden>
    <a class="apk-download" href="/reader/android.apk" download>${icon('download')}${words.download}</a>
    <button type="button" class="apk-qr" aria-haspopup="dialog" hidden>${words.qr}</button>
    <small><span>${words.nearby}</span> <a href="/reader/install/">${words.guide}</a></small>
  </div>`;
}

function updateInstallLinks(network) {
  const panel=$('#reader-install');
  if(!panel)return;
  panel.hidden=!state.androidAvailable;
  if(!state.androidAvailable)return;
  // The generic installer asks the learner to confirm a code from this computer.
  if(panel.dataset.setup!==String(state.androidNeedsSetup)){
    const setup=state.androidNeedsSetup;
    const words=PhoneQR.android[state.data.settings.base];
    const action=$('.apk-download',panel);
    action.href=setup?'/reader/install/':'/reader/android.apk';
    action.toggleAttribute('download',!setup);
    $('small span',panel).textContent=setup?words.pair:words.nearby;
    $('small a',panel).hidden=setup;
    panel.dataset.setup=String(setup);
  }
  const secure=location.protocol==='https:';
  const qr=$('.apk-qr',panel);
  qr.hidden=!PhoneQR.addresses(network,secure).length;
  qr.onclick=()=>{
    showModal('<div id="reader-install-code"></div>');
    drawInstallerQR(state.data.network);
  };
  if(!qr.hidden&&new URLSearchParams(location.search).get('phone')==='1'&&!$('#modal').open){
    const address=new URL(location.href);
    address.searchParams.delete('phone');
    history.replaceState(null,'',address);
    qr.click();
  }
  if($('#modal').open&&$('#reader-install-code'))drawInstallerQR(network);
}

function drawInstallerQR(network) {
  const panel=$('#reader-install-code');
  const language=state.data.settings.base;
  const snapshot=JSON.stringify([language,network]);
  if(panel.dataset.network===snapshot)return;
  panel.dataset.network=snapshot;
  PhoneQR.render(panel,network,{language,installer:true,secure:location.protocol==='https:'});
  if(state.androidNeedsSetup)api('/reader/pair.json').then(({code})=>{
    if(!panel.isConnected||panel.dataset.network!==snapshot||!/^[0-9A-F]{4}(-[0-9A-F]{4}){2}$/.test(code))return;
    const hint=document.createElement('p'),value=document.createElement('strong');
    hint.textContent=PhoneQR.android[language].compare+' ';
    value.textContent=code;value.className='pair-code';
    hint.append(value);panel.querySelector('.phone-qr-copy').append(hint);
  }).catch(()=>{});
}

// Check again after a local build without requesting any bytes from the APK.
async function checkInstaller() {
  const panel=$('#reader-install');
  if(!panel||Date.now()-Number(panel.dataset.checked||0)<60000)return;
  panel.dataset.checked=Date.now();
  try {
    const result=await api('/reader/install.json');
    if(!panel.isConnected)return;
    state.androidAvailable=result.android===true;
    state.androidNeedsSetup=result.paired===false;
    updateInstallLinks(state.data.network);
  } catch { /* An older teacher or brief disconnect keeps the book link usable. */ }
}

// English lesson phrases and notebook entries keep the two meanings separate.
// Older generated phrases stored the meaning in the support language of the turn.
function englishMeanings(item) {
  const it=item.base==='it'?item.translation:item.italian;
  const fr=item.base==='it'?'':item.translation;
  return {italian:it||'',translation:fr||''};
}

function notebookMeaning(item) {
  if(item.target!=='en') return item.translation;
  const {italian,translation}=englishMeanings(item);
  return state.data.settings.base==='it' ? italian||translation : translation||italian;
}

function otherMeaning(item) {
  if(item.target!=='en') return item.english;
  const {italian,translation}=englishMeanings(item);
  if(!italian||!translation) return '';
  return state.data.settings.base==='it' ? 'FR · '+translation : 'IT · '+italian;
}

// Keep the selected text out of HTTP request URLs and navigation history.
// Visiting the link never submits a question to the model.
async function prepareReaderReturn() {
  const query=new URLSearchParams(location.search);
  const target=query.get('learn'), base=query.get('support');
  if(!['it','en'].includes(target)) return null;
  const selected=new URLSearchParams(location.hash.slice(1));
  history.replaceState(null,'',location.pathname);
  const {settings}=await api('/api/state');
  const changes={};
  if(settings.target!==target) changes.target=target;
  if(supportCodes(target).includes(base)&&(changes.target||base!==settings.base)) changes.base=base;
  if(Object.keys(changes).length) await api('/api/settings',changes);
  const passage=selected.get('passage')?.trim();
  if(!passage) return null;
  return {passage:passage.slice(0,1400),context:(selected.get('context')||'').slice(0,1800)};
}

function openPassageDialog(selection) {
  const {target,base}=state.data.settings;
  const copy={
    fr:['Votre passage','Écouter','Traduire','Expliquer','Votre question sur ce passage','Demander','Enregistrer une question','Sofia réfléchit…','Retour au livre'],
    it:['Il tuo brano','Ascolta','Traduci','Spiega','La tua domanda sul brano','Chiedi','Registra una domanda','Sofia sta pensando…','Torna al libro'],
    en:['Your passage','Listen','Translate','Explain','Ask about this passage','Ask','Record a question','Sofia is thinking…','Return to the book']
  }[base];
  showModal(`<section class="reader-help">
    <h2>${copy[0]}</h2>
    <blockquote data-verbatim lang="${target}">${esc(selection.passage)}</blockquote>
    <div class="reader-buttons">
      <button class="button secondary small" id="reader-listen">${icon('volume')}${copy[1]}</button>
      <button class="button secondary small" data-help-passage="translate">${copy[2]} · ${base.toUpperCase()}</button>
      <button class="button secondary small" data-help-passage="explain">${copy[3]}</button>
    </div>
    <form id="reader-question">
      <label for="reader-text">${copy[4]}</label>
      <textarea class="input" id="reader-text" rows="2" maxlength="700"></textarea>
      <div class="reader-buttons">
        <button type="button" class="mic-button" id="mic-button" aria-label="${copy[6]}">${icon('mic')}</button>
        <button class="button" type="submit">${icon('send')}${copy[5]}</button>
        <div id="voice-indicator" role="status"></div>
      </div>
    </form>
    <div id="reader-response" aria-live="polite" data-verbatim></div>
    <a class="reader-link" href="${esc(readerURL({target,base}))}">${icon('book')}${copy[8]}</a>
  </section>`);
  const root=$('.reader-help'), field=$('#reader-text'), result=$('#reader-response');
  const speak=async segment=>{
    await stopRecording(false);
    audioPlayer.stop();
    for(const part of segment.voices||[segment])audioPlayer.enqueue(part);
  };
  $('#reader-listen').onclick=()=>speak({text:selection.passage,language:target});
  const submit=async(action,audio)=>{
    if(!root.isConnected||!$('#modal').open||state.busy) return;
    if(action==='ask'&&!audio&&!field.value.trim()) return field.focus();
    state.busy=true;
    $$('button',root).forEach(btn=>btn.disabled=true);
    result.textContent=copy[7].replace('Sofia',teacherInfo().name);
    try {
      await stopRecording(false);
      audioPlayer.stop();
      const question=action==='ask'&&!audio ? field.value.trim() : '';
      const response=await api('/api/reader-help',{target,base,...selection,action,question,audio});
      if(!root.isConnected||!$('#modal').open) return;
      if(audio) field.value=response.question;
      result.innerHTML=response.segments.map((seg,i)=>
        `<p lang="${seg.language}"><button class="text-button" data-voice="${i}">${icon('volume')}${seg.language.toUpperCase()}</button> ${esc(seg.text)}</p>`).join('');
      $$('[data-voice]',result).forEach(btn=>btn.onclick=()=>speak(response.segments[btn.dataset.voice]));
    } catch(error) {
      result.textContent=errorText(error);
    } finally {
      state.busy=false;
      $$('button',root).forEach(btn=>btn.disabled=false);
    }
  };
  $$('[data-help-passage]',root).forEach(btn=>btn.onclick=()=>submit(btn.dataset.helpPassage));
  $('#reader-question').onsubmit=event=>{event.preventDefault();submit('ask');};
  // Keep the modal recorder independent from session replies and hands-free mode.
  $('#mic-button',root).onclick=event=>{
    event.stopPropagation();
    if(state.recorder) return stopRecording(true);
    return startRecording(false,audio=>submit('ask',audio));
  };
  $('#modal').addEventListener('close',()=>{
    stopRecording(false);
    audioPlayer.stop();
    root.remove();
  },{once:true});
}
