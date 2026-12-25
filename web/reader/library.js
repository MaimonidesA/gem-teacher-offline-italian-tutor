'use strict';
// On Android the bridge owns its private files. Browsers store each recording
// and its timing index in one transaction so an interrupted copy isn't playable.
const downloaded=new Map(),progress=new Map(),pending=[],outdated=new Set(),batches=new Map();
const revision=e=>e.sha256||e.audio+':'+e.trackHash;
const restoreCopy=id=>downloaded.set(id,outdated.has(id)?'ready':'absent');
const ready=id=>downloaded.get(id)==='ready';
const busy=id=>downloaded.get(id)==='downloading';
const hasCopy=b=>ready(b.id)||b.episodes.some(e=>ready(e.id));
const parts=b=>[b,...b.episodes];
const sizeOf=e=>e.size+(e.trackSize||0);
const bytes=n=>n<1e6?Math.ceil(n/1000)+' KB':n<1e9?(Math.ceil(n/100000)/10)+' MB':(n/1e9).toFixed(2)+' GB';
const sum=list=>list.reduce((v,e)=>v+sizeOf(e),0);
const guide='hitchhikers-guide-digital';
const recordingName=e=>tr(e.voice==='cast'?'castIt':e.voice?'recorded':'podcast');
let active=null,managing=null,transferFailed=false;

async function changes(entries,signal){
  const tx=(await storage()).transaction('library','readwrite'),lib=tx.objectStore('library');
  if(signal?.aborted)return;
  for(const [k,v] of entries)v===null?lib.delete(k):lib.put(v,k);
  const cancel=()=>{try{tx.abort();}catch{/* Already committed. */}};
  signal?.addEventListener('abort',cancel);
  try{await new Promise((ok,fail)=>{tx.oncomplete=ok;tx.onabort=()=>fail(tx.error);});}
  finally{signal?.removeEventListener('abort',cancel);}
}
async function loadInventory(){
  if(native){
    const status=native.statuses?JSON.parse(native.statuses()):null;
    const queued=new Set(pending.map(e=>e.id));
    for(const b of library.books)for(const e of parts(b))if(!queued.has(e.id))downloaded.set(e.id,status?status[e.id]:native.status(e.id));
  }else{
    const tx=(await storage()).transaction('library'),objects=tx.objectStore('library');
    const req=objects.getAllKeys(),versions=objects.getAll(IDBKeyRange.bound('revision:','revision;'));
    await new Promise((ok,fail)=>{tx.oncomplete=ok;tx.onabort=()=>fail(tx.error);});
    const keys=new Set(req.result),revisions=new Map(versions.result);
    outdated.clear();
    for(const b of library.books)for(const e of parts(b)){
      const saved=keys.has((e===b?'book:':'ready:')+e.id);
      if(saved&&revision(e)!==revisions.get(e.id)&&!e.offlineOnly)outdated.add(e.id);
      if(!busy(e.id))downloaded.set(e.id,saved?'ready':'absent');
    }
  }
}
async function verified(path,size,hash,signal){
  const response=await fetch(path,{cache:'no-store',signal});
  if(!response.ok)throw Error('Missing file');
  const data=await response.blob();
  if(data.size!==size)throw Error('Truncated file');
  if(crypto.subtle){
    const digest=await crypto.subtle.digest('SHA-256',await data.arrayBuffer());
    if([...new Uint8Array(digest)].map(n=>n.toString(16).padStart(2,'0')).join('')!==hash)throw Error('Changed file');
  }
  return data;
}
async function browserSave(e,signal){
  const id=e.id,version=['revision:'+id,[id,revision(e)]];
  if(e.audio){
    const track=await verified('tracks/'+id+'.json',e.trackSize,e.trackHash,signal);
    const timing=JSON.parse(await track.text());
    if(timing.id!==id||!Array.isArray(timing.marks))throw Error('Wrong timing');
    const blob=await verified('audio/'+id+'.mp3',e.size,e.audio,signal);
    await changes([version,['timing:'+id,timing],['mp3:'+id,blob],['ready:'+id,true]],signal);
  }else{
    const text=await verified('data/'+id+'.json',e.size,e.sha256,signal);
    const data=JSON.parse(await text.text());
    if(data.id!==id||!data.chapters?.length)throw Error('Wrong book');
    await changes([version,['book:'+id,data]],signal);
  }
}
function nextDownload(){
  if(active||!pending.length)return;
  const e=pending.shift(),id=e.id;
  const controller=active={id,abort:new AbortController()};
  if(native){native.save(id);return;}
  browserSave(e,controller.abort.signal).then(()=>{
    if(active===controller)onDownload({id,state:'ready'});
    else loadInventory().then(showTransfers);
  }).catch(()=>{if(active===controller)onDownload({id,state:'error'});});
}
function download(list){
  if(native&&!validHost(host)){settings();return;}
  transferFailed=false;
  const batch=list.filter(e=>(!ready(e.id)||outdated.has(e.id))&&!busy(e.id)&&!e.offlineOnly);
  for(const e of batch){
    batches.set(e.id,batch);
    downloaded.set(e.id,'downloading');pending.push(e);
  }
  nextDownload();showTransfers();
}
function cancelTransfers(list){
  const ids=new Set(list.map(e=>e.id));
  for(let i=pending.length-1;i>=0;i--)if(ids.has(pending[i].id)){
    batches.delete(pending[i].id);restoreCopy(pending[i].id);pending.splice(i,1);
  }
  if(active&&ids.has(active.id)){
    const job=active;active=null;job.abort.abort();
    if(native)native.remove(job.id);
    batches.delete(job.id);restoreCopy(job.id);progress.delete(job.id);
  }
  nextDownload();showTransfers();
}
function onDownload({id,state,percent}){
  if(state==='ready')outdated.delete(id);
  if(state==='error')restoreCopy(id);else downloaded.set(id,state);
  if(state==='downloading')progress.set(id,percent||0);
  else{
    batches.delete(id);progress.delete(id);
    if(active?.id===id)active=null;
    if(state==='error'){
      transferFailed=true;
      for(const entry of pending.splice(0)){batches.delete(entry.id);restoreCopy(entry.id);}
      if(!$('sheet').open)notice(tr('error'));
    }
    nextDownload();
  }
  showTransfers();
}
async function removeCopies(list){
  const files=list.filter(e=>ready(e.id));
  try{
    if(native)for(const e of files)native.remove(e.id);
    else{
      await changes(files.flatMap(e=>(e.audio?['timing:','mp3:','ready:','revision:']:['book:','revision:']).map(k=>[k+e.id,null])));
      for(const e of files){downloaded.delete(e.id);outdated.delete(e.id);}
    }
    transferFailed=false;
  }catch{transferFailed=true;}
  manage(managing);
}
function storedLabel(b){
  const count=b.episodes.filter(e=>ready(e.id)).length;
  if(parts(b).some(e=>busy(e.id)))return '↓ '+tr('waiting');
  const audio=count?tr('audio')+(count<b.episodes.length?' '+count+'/'+b.episodes.length:''):'';
  return hasCopy(b)?'✓ '+[ready(b.id)?tr('text'):'',audio].filter(Boolean).join(' · ')+' · '+tr('manage'):'↓ '+tr('download');
}
function showTransfers(){
  if(!library)return;
  $('update').disabled=syncing||!!active;
  setPhoneButtons();
  for(const btn of document.querySelectorAll('[data-files]')){
    const b=library.books.find(b=>b.id===btn.dataset.files);
    if(b)btn.textContent=storedLabel(b);
  }
  for(const btn of document.querySelectorAll('[data-ep]')){
    const id=btn.dataset.ep;
    btn.disabled=busy(id);
    btn.textContent=busy(id)?(progress.get(id)||0)+'%':tr(ready(id)?'playSaved':'download');
  }
  if($('sourceMessage'))$('sourceMessage').textContent=transferFailed?tr('error'):'';
  if(!managing||!$('manager'))return;
  const b=managing,list=parts(b),audio=b.episodes;
  const saved=list.filter(e=>ready(e.id)),missing=list.filter(e=>(!ready(e.id)||outdated.has(e.id))&&!e.offlineOnly&&!b.offlineOnly);
  const running=list.some(e=>busy(e.id));
  for(const [key,items] of [['text',[b]],['audio',audio],['both',list]]){
    const have=items.filter(e=>saved.includes(e)),need=items.filter(e=>missing.includes(e));
    const visible=key!=='both'||!running&&(have.includes(b)&&have.length>1||need.includes(b)&&need.length>1);
    show('row-'+key,visible&&!!items.length);
    const add=$('add-'+key),del=$('del-'+key);
    add.hidden=!need.length||key==='both'&&(!need.includes(b)||need.length<2);
    del.hidden=!have.length||key==='both'&&(!have.includes(b)||have.length<2);
    add.disabled=del.disabled=running;
    add.textContent=tr(need.some(e=>outdated.has(e.id))?'upgrade':'download');
    add.onclick=()=>download(need);
    del.onclick=()=>confirmRemoval(b,have);
    $('size-'+key).textContent=key==='both'?bytes(sum(need.includes(b)?need:have)):
      (have.length===items.length?'✓ ':have.length?have.length+' / '+items.length+' · ':'')+bytes(sum(items));
  }
  show('openCopy',hasCopy(b)&&!running);
  show('stopTransfer',running);
  show('meter',running);
  const batch=batches.get(list.find(e=>busy(e.id))?.id)||list;
  const pct=batch.reduce((v,e)=>v+sizeOf(e)*(ready(e.id)?100:progress.get(e.id)||0),0)/sum(batch);
  $('meter').value=pct;
  $('transferStatus').textContent=transferFailed?tr('error'):running?
    Math.floor(pct)+'% · '+batch.filter(e=>ready(e.id)).length+' / '+batch.length+' · '+tr('running'):
    saved.length?tr('saved')+' · '+bytes(sum(saved)):tr('keep');
}
function confirmRemoval(b,list){
  const shared=list.some(e=>e.audio&&library.books.some(o=>o.id!==b.id&&o.episodes.some(x=>x.id===e.id)));
  modal('<h2>'+tr('remove')+' · '+bytes(sum(list))+'</h2><p>'+esc(b.title)+'</p><p>'+tr('confirm')+'</p>'+
    (shared?'<p>'+tr('shared')+'</p>':'')+'<button class="fill" id="cancel">'+tr('cancel')+'</button> <button class="delete" id="confirm">'+tr('remove')+'</button>');
  $('cancel').onclick=()=>manage(b);
  $('confirm').onclick=()=>removeCopies(list);
}
function manage(b){
  managing=b;
  const eps=b.episodes;
  const partial=eps.length&&(eps.some(e=>e.partial)||new Set(eps.flatMap(e=>e.chapters)).size<b.chapter_count);
  const local=b.language==='it'?'localItalian':'localEnglish';
  const note=!eps.length?tr(b.local?local:'localOnly'):b.id===guide?tr('castIt')+' · '+tr('castHint'):b.language==='en'?tr('cast'):'';
  modal('<h2>'+esc(b.title)+'</h2><div id="manager">'+
    (note||partial?'<p>'+[note,partial?tr('partialAudio'):''].filter(Boolean).join(' · ')+'</p>':'')+
    ['text','audio','both'].map(key=>'<div class="line" id="row-'+key+'"><div>'+tr(key)+'<span id="size-'+key+'"></span></div><button id="add-'+key+'">'+tr('download')+'</button><button class="delete" id="del-'+key+'">'+tr('remove')+'</button></div>').join('')+
    '<progress id="meter" max="100"></progress><p id="transferStatus" role="status"></p><button id="stopTransfer">'+tr('stopTransfer')+'</button><button class="fill" id="openCopy">'+tr('open')+' ›</button></div>');
  $('stopTransfer').onclick=()=>cancelTransfers(parts(b));
  $('openCopy').onclick=()=>openBook(b.id);
  showTransfers();
}
async function applyCatalog(manifest){
  const old=library?.books||[];
  if(!native){
    for(const b of old){
      const update=manifest.books.find(n=>n.id===b.id);
      if(!update&&hasCopy(b))manifest.books.push({...b,offlineOnly:true});
      else if(update)for(const ep of b.episodes){
        if(ready(ep.id)&&!update.episodes.some(x=>x.id===ep.id))update.episodes.push({...ep,offlineOnly:true});
      }
    }
    await stored('catalog',manifest);
  }
  library=manifest;
  await loadInventory();
  if(!meta){
    if(library.books.length&&!library.books.some(b=>b.language===lang)&&!canGetSeries()){
      lang=library.books[0].language;support=chooseSupport();translate();
    }
    const id=$('manager')&&$('sheet').open&&managing?.id;
    drawShelf();
    const b=library.books.find(b=>b.id===id);
    if(b)manage(b);
  }
}
function finishSync(ok){
  syncing=false;$('update').disabled=false;
  $('status').textContent=tr('offline');
  if(!ok)$('sync').textContent=tr('phoneOnly');
}
async function onCatalog(msg){
  try{
    if(msg.state!=='ready')throw Error('Offline');
    await applyCatalog(await json('data/catalog.json'));finishSync(true);
  }catch{finishSync(false);}
}
function sync(){
  if(syncing||active)return;
  if(native&&!validHost(host)){settings();return;}
  syncing=true;$('status').textContent=tr('waiting');$('update').disabled=true;
  if(native)native.refresh();
  else return onCatalog({state:'ready'});
}

// A first-time Android reader can start without a teacher or local network.
let phoneRequest='';
function setPhoneButtons(){
  for(const id of ['getSeries','getPrince','importBook'])$(id).disabled=!!phoneRequest||!!active;
}
function canGetSeries(){
  return !!(lang==='it'?native?.downloadItalian:native?.downloadEnglish);
}
function startPhoneBooks(action){
  if(phoneRequest||active)return;
  phoneRequest=action;
  setPhoneButtons();
  $('quickStatus').textContent=tr('waiting');show('quickStatus',true);
  $('quickStatus').scrollIntoView({block:'nearest'});
  if(action==='import')native.importEnglish();
  else if(action==='prince')native.downloadPrince();
  else if(action==='it')native.downloadItalian();
  else native.downloadEnglish();
}
async function onPhoneBooks(msg){
  if(msg.state==='started')return;
  const action=phoneRequest;
  if(msg.state!=='removed'){
    phoneRequest='';
    setPhoneButtons();
    show('quickStatus',false);
  }
  if(msg.state==='cancelled')return;
  if(msg.state==='error'){
    $('quickStatus').textContent=tr(action==='import'?'importError':'seriesError');
    show('quickStatus',true);return;
  }
  if(msg.state==='removed')closeSheet();
  try{
    await applyCatalog(await json('data/catalog.json'));
    // A transfer can complete while the learner is reading the other edition.
    const here=library.books.some(b=>b.id===msg.id&&b.language===lang);
    if(msg.state==='ready'&&here&&!meta&&!$('sheet').open&&ready(msg.id)){
      save('lang',lang);
      await openBook(msg.id);
    }
  }catch{notice(tr('error'));}
}
