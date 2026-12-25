'use strict';
let library,book,meta,chapterIndex=0,page=0,word=0,playing=false,episode=null,marks=[],time=0,pausedMedia=false;
let current=null,epoch=0,toast,positionSaved=0,selected=null;
let speed=saved('speed',1),dialogue=saved('dialogue',true),font=saved('font',21),night=saved('night',false);
let host=saved('host',''),syncing=false,changingVolume=false,scrubbing=false;
let duration=0;

const chapter=()=>book?.chapters[chapterIndex];
const section=()=>chapter()?.sections[page];
const posKey=()=> 'position:'+meta.id;
const show=(id,visible)=>$(id).hidden=!visible;
function notice(message){
  clearTimeout(toast);$('notice').textContent=message;show('notice',true);
  toast=setTimeout(()=>show('notice',false),5000);
}
function style(){
  document.documentElement.classList.toggle('dark',night);
  document.documentElement.style.setProperty('--size',font+'px');
}
function translate(){
  document.documentElement.lang=support;
  for(const el of document.querySelectorAll('[data-t]'))el.textContent=tr(el.dataset.t);
}
function modal(markup){
  $('options').innerHTML=markup;
  if(!$('sheet').open)$('sheet').showModal();
  $('sheet').scrollTop=0;
}
function closeSheet(){$('sheet').close();}
function remember(){
  if(!meta||!section())return;
  const point=book.audioOnly&&markAt(time);
  const position=point?{chapterNumber:point[2],page:point[3],word:point[4]}:
    {chapterNumber:chapter().original_number||chapter().number,page,word};
  save(posKey(),{...position,chapterIndex,episode:episode?.id,time,duration,title:chapter().title});
  save('recent:'+lang,meta.id);
}
function stop(){
  epoch++;player.stop();playing=false;pausedMedia=false;changingVolume=false;scrubbing=false;refreshPlayer();
}
function pause(){
  if(!playing)return;
  if(episode)pausedMedia=player.pause();
  else player.stop();
  playing=false;remember();refreshPlayer();
}
function setMode(mode){
  stop();episode=mode;time=duration=0;marks=[];show('track',!!episode);refreshTrack();refreshPlayer();
}
function refreshPlayer(){
  $('playlabel').textContent=tr(playing?'pause':'play');$('playicon').textContent=playing?'Ⅱ':'▶';
  $('source').textContent=episode?'◉ '+(episode.voice==='cast'?tr('roles'):recordingName(episode))+' ▾':(dialogue&&meta?.id!=='little-prince'&&!meta?.id.startsWith('local-epub-')?tr('roles'):tr('voice'))+' ▾';
  $('pace').textContent=speed+'×';
}
function shelf(){
  remember();stop();clearSelection();closeSheet();meta=null;book=null;episode=null;
  show('reading',false);show('shelf',true);translate();window.scrollTo(0,0);
  drawShelf();
}
function drawShelf(){
  for(const button of document.querySelectorAll('[data-lang]'))button.setAttribute('aria-pressed',String(button.dataset.lang===lang));
  const items=library.books.filter(b=>b.language===lang);
  const series=items.filter(b=>b.id.startsWith('hpmor-'));
  const missing=series.filter(b=>ready(b.id)).length<6;
  const localStart=canGetSeries()&&missing&&!series.some(b=>!ready(b.id)&&!b.pageHash&&!b.offlineOnly);
  const canImport=lang==='en'&&!!native?.importEnglish;
  const canGetPrince=lang==='it'&&!!native?.downloadPrince&&!items.some(b=>b.id==='little-prince');
  show('quickStart',localStart||canImport||canGetPrince);
  show('getPrince',canGetPrince);
  show('starter',localStart);
  show('quickHelp',localStart&&!items.length);
  show('importBook',canImport);
  if(localStart){
    $('quickSupport').innerHTML=supportOptions();
    $('seriesTitle').lang=lang;
    $('seriesTitle').textContent=lang==='en'?'Harry Potter and the Methods of Rationality':'Harry Potter e i metodi della razionalità';
    $('seriesLanguage').textContent=tr(lang==='en'?'englishBooks':'italianBooks');
    const size=lang==='en'?'1.7':'1.8';
    $('getSeries').textContent=tr('loadSeries').replace('{size}',support==='en'?size:size.replace('.',','));
  }
  show('quickStatus',!!phoneRequest);
  $('quickStatus').textContent=tr('waiting');
  setPhoneButtons();
  show('linkTip',!host);
  show('syncLine',!native||!!host);
  $('quickStart').classList.toggle('compact',items.length>0);
  const recent=items.find(b=>b.id===saved('recent:'+lang));
  $('resume').textContent='';
  if(recent&&hasCopy(recent)){
    const progress=saved('position:'+recent.id,{});
    $('resume').innerHTML='<button data-id="'+recent.id+'"><span><b>'+tr('resume')+' · '+tr('page')+' '+(1+(progress.page||0))+'</b>'+esc(progress.title||recent.title)+'</span><i>▶</i></button>';
  }
  $('books').innerHTML=items.map((b,i)=>{
    const progress=saved('position:'+b.id,null), vol=b.volume;
    const hue=['#20534e','#833d36','#284965','#594262','#74623c','#273e33','#853c32','#285164'][i%8];
    const art=b.id===guide?'<path d="M13 68l24-11 13-27c4-8 13-2 12 6l-4 14 21-4q12-2 10 10l-6 21q-2 7-12 8l-24-3-25 9zM37 57l10 25"/><path d="M19 11v20M9 21h20M82 15v12M76 21h12"/>':vol?'<ellipse cx="50" cy="50" rx="44" ry="15" transform="rotate('+(vol*27)+' 50 50)"/><circle cx="50" cy="50" r="31"/><path d="M50 10l5 33 25 7-25 5-5 34-6-34-25-5 25-7z"/><circle cx="72" cy="28" r="3"/>':
       '<circle cx="50" cy="54" r="24"/><ellipse cx="50" cy="54" rx="47" ry="9" transform="rotate(-22 50 54)"/><path d="M68 5l2 10 10 2-10 2-2 10-2-10-10-2 10-2z"/>';
    return '<div class="tile"><button class="volume" data-id="'+b.id+'"><span lang="'+lang+'" class="cover" style="--hue:'+hue+'"><small>'+(vol?'VOL. '+['I','II','III','IV','V','VI'][vol-1]:'✦')+'</small><em>'+esc(b.title)+(b.id===guide?'<span class="alias" lang="en">The Hitchhiker’s Guide to the Galaxy</span>':'')+'</em><svg aria-hidden="true" viewBox="0 0 100 100">'+art+'</svg></span><span class="by">'+esc(b.author)+'</span><span class="pos">'+(progress?tr('chapter')+' '+(progress.chapterNumber||progress.chapterIndex+1)+' · '+tr('page')+' '+(progress.page+1):b.chapter_count+' '+tr('chapters').toLowerCase())+'</span></button><button class="files" data-files="'+b.id+'">'+storedLabel(b)+'</button></div>';
  }).join('')||(localStart?'':'<p>'+tr('noBooks')+'</p>');
  $('sync').textContent=!native&&!window.isSecureContext?tr('connectedOnly'):tr('keep');
  $('status').textContent=syncing?tr('waiting'):tr('offline');
}
async function loadBook(id){
  const b=library.books.find(item=>item.id===id);
  if(!ready(id)){
    const list=b.episodes.filter(e=>ready(e.id));
    if(!list.length)throw Error('Missing book');
    return {audioOnly:true,chapters:list.map((e,i)=>({
      number:i+1,original_number:e.chapters[0],title:e.label.replace(/^Chapter(?= )/,tr('chapter')),sections:[{text:''}],episodes:[e]
    }))};
  }
  const value=native?await json('data/'+id+'.json'):await stored('book:'+id);
  for(const c of value.chapters)c.episodes=b.episodes.filter(e=>e.chapters.includes(c.original_number||c.number));
  return value;
}
function bestRecording(){
  if(!book.audioOnly&&saved('local:'+meta.id,false))return null;
  const list=chapter().episodes.filter(e=>ready(e.id)&&
    (book.audioOnly||e.firstPage==null||page>=e.firstPage&&page<=e.lastPage));
  return list.find(e=>e.voice==='cast')||list[0]||null;
}
async function cue(ep,g,restore){
  const info=await player.timing(ep.id);
  if(g!==epoch)return;
  marks=info.marks||[];episode=ep;
  if(!restore){
    const same=marks.find(m=>m[2]===chapter().original_number&&m[3]===page&&m[4]>=word);
    const first=marks.find(m=>m[2]===chapter().original_number);
    if(!same&&!book.audioOnly&&(page||word)){
      // The next part of a split podcast may cover this page.
      for(const other of chapter().episodes){
        if(other===ep||!ready(other.id))continue;
        const alternate=(await player.timing(other.id)).marks||[];
        if(g!==epoch)return;
        const point=alternate.find(m=>m[2]===chapter().original_number&&m[3]===page&&m[4]>=word);
        if(point){marks=alternate;episode=other;time=Math.max(0,point[0]-80);return;}
      }
      episode=null;marks=[];time=0;notice(tr('noTimes'));return;
    }
    const from=same||first;
    time=!book.audioOnly&&from?Math.max(0,from[0]-100):0;
  }
}
async function openBook(id,forced=null){
  stop();const g=epoch,choice=library.books.find(b=>b.id===id);
  if(!choice)return;
  if(!hasCopy(choice)||parts(choice).some(e=>busy(e.id)))return manage(choice);
  try{
    const value=await loadBook(id);
    if(g!==epoch)return;
    meta=choice;book=value;const pos=forced||saved(posKey(),{});
    const resume=book.chapters.findIndex(c=>book.audioOnly?c.episodes[0].id===pos.episode:c.original_number===pos.chapterNumber);
    chapterIndex=resume>=0?resume:Math.min(pos.chapterIndex||0,book.chapters.length-1);
    page=Math.max(0,Math.min(pos.page||0,chapter().sections.length-1));word=pos.word||0;
    const previous=chapter().episodes.find(ep=>ep.id===pos.episode&&ready(ep.id));
    const next=previous||bestRecording();
    time=previous?pos.time||0:0;duration=previous?pos.duration||0:0;marks=[];episode=null;
    if(next)await cue(next,g,!!previous);
    if(g!==epoch)return;
    const point=previous&&markAt(time);
    if(point&&!book.audioOnly&&chapter().original_number===point[2]&&chapter().sections[point[3]]){
      page=point[3];word=point[4];
    }
    closeSheet();show('shelf',false);show('reading',true);render();remember();
  }catch{notice(tr('error'));}
}
function render(){
  const c=chapter(),s=section();if(!s)return;
  clearSelection();current=null;
  updateLocation();
  $('chapter').textContent=c.title;$('chapter').lang=lang;
  $('pages').max=c.sections.length;$('pages').value=page+1;
  $('text').lang=lang;
  let index=0;
  $('text').innerHTML=s.text.split(/\n\s*\n/u).map(para=>'<p>'+esc(para).replace(/\S+/gu,t=>'<span data-w="'+index+++'">'+t+'</span>')+'</p>').join('');
  word=Math.min(Math.max(0,word),Math.max(index-1,0));
  $('prev').disabled=!page&&!chapterIndex;
  $('next').disabled=page===c.sections.length-1&&chapterIndex===book.chapters.length-1;
  show('pagebar',!book.audioOnly);
  document.querySelector('.hint').hidden=!!book.audioOnly;
  if(book.audioOnly)$('text').textContent=tr('audioOnly');
  show('podcasts',lang==='en'&&!book.audioOnly&&!!meta.episodes.length);show('track',!!episode);refreshTrack();refreshPlayer();
  window.scrollTo(0,0);
  if(word||playing)onWord(word);
}
function updateLocation(){
  const c=chapter();
  const tips=lang==='en'?englishTips:italianTips;
  const tip=!book.audioOnly&&meta.id.startsWith('hpmor-')&&tips[(c.original_number||c.number)-1];
  show('studyTip',!!tip);
  if(tip){
    if($('tipTerm').textContent!==tip[0])$('studyTip').open=false;
    $('tipLabel').textContent=tr(lang==='en'?'englishTip':'italianTip');
    $('tipTerm').lang=lang;
    $('tipTerm').textContent=tip[0];
    $('tipMeaning').textContent=tip[support==='fr'?1:2];
    $('tipMeaning').lang=support;
  }
  $('booktitle').textContent=meta.title+'  /  '+tr('chapter')+' '+(c.original_number||c.number);
  $('where').textContent=tr('page')+' '+(page+1)+' / '+c.sections.length;
}
function onWord(index){
  if(!meta||selected)return;
  const node=$('text').querySelector('[data-w="'+index+'"]');
  if(!node||node===current)return;
  word=index;current?.classList.remove('lit');current=node;current.classList.add('lit');
  const rect=node.getBoundingClientRect();
  if(rect.bottom>$('dock').getBoundingClientRect().top-18||rect.top<8)node.scrollIntoView({block:'center'});
  if(Date.now()-positionSaved>1000){positionSaved=Date.now();remember();}
}
async function navigate(ch,pg,andPlay=false){
  stop();chapterIndex=ch;page=pg;word=0;
  const g=epoch;
  const mark=!book.audioOnly&&episode&&marks.find(m=>m[2]===chapter().original_number&&m[3]===pg);
  if(mark){word=mark[4];time=Math.max(0,mark[0]-45);}
  else{
    time=duration=0;episode=null;marks=[];
    const next=bestRecording();
    if(next){
      closeSheet();render();
      await cue(next,g,false);
      if(g!==epoch)return;
    }
  }
  closeSheet();render();remember();if(andPlay)listen();
}
function move(step,auto=false){
  let pg=page+step,ch=chapterIndex;
  if(pg<0){if(!ch)return;pg=book.chapters[--ch].sections.length-1;}
  else if(pg>=chapter().sections.length){
    if(++ch>=book.chapters.length){notice(tr('done'));return;}
    pg=0;
  }
  navigate(ch,pg,auto);
}
function clock(ms){
  const n=Math.floor((ms||0)/1000);
  return Math.floor(n/60)+':'+String(n%60).padStart(2,'0');
}
function refreshTrack(){
  if(!episode||scrubbing)return;
  $('seek').disabled=!duration;
  if(Number($('seek').max)!==duration)$('seek').max=duration||1;
  $('seek').value=time;
  if($('elapsed').textContent!==clock(time))$('elapsed').textContent=clock(time);
  if($('duration').textContent!==clock(duration))$('duration').textContent=clock(duration);
}
function markAt(ms){
  let lo=0,hi=marks.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(marks[mid][0]<=ms)lo=mid+1;else hi=mid;}
  const mark=marks[lo-1];
  return mark&&ms<mark[1]?mark:null;
}
// One recording may span two books. Leave the audio playing while loading the other volume.
async function follow(original,pg,index){
  if(book.audioOnly)return;
  let ch=book.chapters.findIndex(c=>c.original_number===original);
  if(ch<0){
    if(changingVolume)return;
    const other=library.books.find(b=>b.id.startsWith('hpmor-en-')&&original>=b.first_chapter&&original<b.first_chapter+b.chapter_count);
    if(!other||!ready(other.id))return;
    changingVolume=true;
    const g=epoch;
    let value;
    try{value=await loadBook(other.id);}
    catch{if(g===epoch){pause();notice(tr('error'));}return;}
    finally{if(g===epoch)changingVolume=false;}
    if(g!==epoch)return;
    ch=value.chapters.findIndex(c=>c.original_number===original);
    if(ch<0)return;
    remember();book=value;meta=other;chapterIndex=-1;
    const now=markAt(time);
    if(now?.[2]===original){pg=now[3];index=now[4];}
  }
  if(!book.chapters[ch].sections[pg])return;
  if(ch!==chapterIndex||pg!==page){chapterIndex=ch;page=pg;word=index;render();remember();}
  onWord(index);
}
function onPosition(ms,length,active){
  if(!episode||!meta||!Number.isFinite(length)||scrubbing)return;
  time=ms;duration=length;pausedMedia=!active;
  if(playing!==active){playing=active;refreshPlayer();}
  refreshTrack();
  const mark=markAt(ms);
  if(mark)follow(mark[2],mark[3],mark[4]);
  else if(current){current.classList.remove('lit');current=null;}
  if(Date.now()-positionSaved>1000){positionSaved=Date.now();remember();}
}
function listen(){
  if(playing){pause();return;}
  clearSelection();playing=true;refreshPlayer();
  if(episode){
    if(pausedMedia)player.resume();
    else player.play(episode.id,time,speed).catch(()=>onError('error'));
    pausedMedia=false;
  }else player.talk(section(),word,dialogue&&!meta.id.startsWith('local-epub-'),speed);
}
function fromWord(index){
  stop();clearSelection();word=index;onWord(index);
  if(episode){
    const mark=marks.find(m=>m[2]===chapter().original_number&&m[3]===page&&m[4]===index);
    if(mark)time=Math.max(0,mark[0]-45);
    else{setMode(null);notice(tr('noTimes'));}
  }
  remember();listen();
}
function onError(reason){
  stop();
  if(reason==='missing'&&native){
    modal('<h2>'+tr('voices')+' · '+(lang==='it'?'Italiano':'English')+'</h2><p>'+tr('missing')+'</p><button class="fill" id="openVoices">'+tr('installVoice')+' ↗</button>');
    $('openVoices').onclick=()=>{
      closeSheet();
      if(native.installVoice)native.installVoice();
      else native.voiceSettings();
    };
  }else notice(tr(reason));
}
async function onEnd(){
  if(!meta||!playing)return;
  playing=false;pausedMedia=false;remember();refreshPlayer();
  if(!episode){
    if($('continuous').checked)return move(1,true);
    word=0;remember();return;
  }
  time=0;remember();refreshTrack();
  if(!$('continuous').checked)return;
  const all=episodes(),next=all[all.findIndex(e=>e.id===episode.id)+1],g=epoch;
  if(book.audioOnly)return move(1,true);
  if(episode.voice){
    const last=episode.lastPage;
    if(last!=null)page=last;
    return move(1,true);
  }
  if(next&&ready(next.id)&&epoch===g&&next.chapters[0]<=episode.chapters[episode.chapters.length-1]+1){
    return playEpisode(next,false);
  }
  notice(tr('chapterEnd'));
}
function episodes(){
  const items=new Map();
  for(const c of book.chapters)for(const e of c.episodes||[])items.set(e.id,e);
  return [...items.values()];
}
async function playEpisode(ep,here=true){
  closeSheet();save('local:'+meta.id,false);setMode(ep);
  const g=epoch;
  const info=await player.timing(ep.id);
  if(g!==epoch)return;
  marks=info.marks||[];
  const same=here&&marks.find(m=>m[2]===chapter().original_number&&m[3]===page&&m[4]>=word);
  const first=here&&marks.find(m=>m[2]===chapter().original_number);
  const from=same||first;
  time=from?Math.max(0,from[0]-180):0;
  if(!from){
    const start=marks[0];
    await follow(start?.[2]??ep.chapters[0],start?.[3]||0,start?.[4]||0);
    if(g!==epoch)return;
    current?.classList.remove('lit');current=null;
  }
  refreshTrack();
  if(!marks.length)notice(tr('noTimes'));
  remember();listen();
}
function sources(){
  pause();
  if(book.audioOnly)return contents();
  const eps=chapter().episodes;
  let html='<h2>'+tr('narrator')+'</h2><button class="entry" data-mode="single">'+tr('voice')+'</button>';
  if(meta.id!=='little-prince'&&!meta.id.startsWith('local-epub-'))html+='<button class="entry" data-mode="roles">'+tr('roles')+' · '+tr('voice')+'</button>';
  if(meta.episodes.length)html+='<h3>'+tr(lang==='en'?'cast':meta.id===guide?'castIt':'recorded')+'</h3>';
  if(!eps.length)html+='<p>'+tr('noTrack')+'</p>';
  if(meta.id===guide)html+='<p>'+tr('castHint')+'</p>';
  for(const ep of eps){
    html+='<div class="line"><div>'+esc(ep.label)+'<span>'+recordingName(ep)+' · '+bytes(sizeOf(ep))+'</span></div><button data-ep="'+ep.id+'"></button></div>';
  }
  modal(html+'<p id="sourceMessage" role="status"></p><p>'+esc(book.credit||'')+'</p>');
  showTransfers();
  for(const b of document.querySelectorAll('[data-mode]'))b.onclick=()=>{
    dialogue=b.dataset.mode==='roles';save('dialogue',dialogue);save('local:'+meta.id,true);
    setMode(null);closeSheet();remember();
  };
  for(const b of document.querySelectorAll('[data-ep]'))b.onclick=()=>{
    const ep=eps.find(e=>e.id===b.dataset.ep);
    if(ready(ep.id))playEpisode(ep);
    else download([ep]);
  };
}
function contents(){
  modal('<h2>'+tr('chapters')+'</h2>'+book.chapters.map((c,i)=>'<button class="entry '+(i===chapterIndex?'current':'')+'" data-ch="'+i+'">'+(c.original_number||c.number)+' · '+esc(c.title)+'</button>').join(''));
  for(const btn of document.querySelectorAll('[data-ch]'))btn.onclick=()=>navigate(Number(btn.dataset.ch),0);
}
function supportOptions(){
  const options=lang==='en'?[['fr','Français'],['it','Italiano']]:[['fr','Français'],['en','English']];
  return options.map(([id,n])=>'<option value="'+id+'" '+(id===support?'selected':'')+'>'+n+'</option>').join('');
}
function settings(){
  modal('<h2>'+tr('settings')+'</h2><label>'+tr('support')+'<select id="support">'+supportOptions()+'</select></label>'+
    '<label class="line">'+tr('textSize')+'<input id="font" type="range" min="16" max="34" value="'+font+'"></label><label><input id="night" type="checkbox" '+(night?'checked':'')+'> '+tr('night')+'</label>'+
    (native?'<p>'+tr(!host&&canGetSeries()?'computerTip':'teacherHint')+'</p><label>'+tr('host')+'<input type="url" id="host" placeholder="https://192.168.1.20:9443" value="'+esc(host)+'"></label><button class="outline" id="voices">'+tr('voices')+'</button> ':'')+
    '<button class="fill" id="apply">'+tr('save')+'</button><p id="validation" role="status"></p>');
  if(native)$('voices').onclick=()=>native.voiceSettings();
  $('apply').onclick=()=>{
    if(native){
      const value=$('host').value.trim();
      if(value&&!validHost(value)){$('validation').textContent=tr('noHost');return;}
      host=value?new URL(value).origin:'';save('host',host);native.setHost(host);
    }
    support=$('support').value;save('support:'+lang,support);
    night=$('night').checked;save('night',night);font=Number($('font').value);save('font',font);
    closeSheet();style();translate();if(meta){updateLocation();refreshPlayer();}else {shelf();if(native&&host)sync();}
  };
}
function validHost(value){
  try{
    const url=new URL(value);
    return url.protocol==='https:'&&!url.username&&!url.password&&/^(?:[a-z0-9.-]+\.local|(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+)$/i.test(url.hostname);
  }catch{return false;}
}
function teacher(query){
  pause();
  if(native&&!validHost(host)){settings();return;}
  const base=native?host:location.origin;
  const tail=query?'#'+new URLSearchParams({passage:query.slice(0,1200),context:section().text.slice(0,1000)}):'';
  const url=base+'/?learn='+lang+'&support='+support+tail;
  if(native)native.teacher(url);
  else if(!navigator.onLine)notice(tr('connection'));
  else window.open(url,'_blank','noopener,noreferrer');
}
function clearSelection(){
  selected=null;show('selection',false);
  if(!getSelection().isCollapsed)getSelection().removeAllRanges();
}
function selectionChanged(){
  const selection=getSelection();
  if(!selection||selection.isCollapsed||!selection.rangeCount){selected=null;show('selection',false);return;}
  const range=selection.getRangeAt(0);
  if(!$('text').contains(range.commonAncestorContainer))return;
  const start=[...$('text').querySelectorAll('[data-w]')].find(el=>range.intersectsNode(el));
  if(!start)return;
  pause();selected={index:Number(start.dataset.w),text:selection.toString().trim()};show('selection',!!selected.text);
}
function onBack(){
  if($('sheet').open){closeSheet();return true;}
  if(selected){clearSelection();return true;}
  if(meta){shelf();return true;}
  return false;
}
window.readerBack=onBack;
async function init(){
  style();translate();
  $('home').onclick=$('back').onclick=()=>shelf();
  $('quickSupport').onchange=e=>{
    support=chooseSupport(e.target.value);save('support:'+lang,support);
    translate();drawShelf();
  };
  $('getSeries').onclick=()=>startPhoneBooks(lang);
  $('getPrince').onclick=()=>startPhoneBooks('prince');
  $('importBook').onclick=()=>startPhoneBooks('import');
  $('gemma').onclick=()=>teacher();$('prefs').onclick=settings;$('update').onclick=sync;
  $('source').onclick=$('podcasts').onclick=sources;$('toc').onclick=contents;
  $('play').onclick=listen;$('prev').onclick=()=>move(-1);$('next').onclick=()=>move(1);
  $('continuous').checked=saved('continuous',true);$('continuous').onchange=e=>save('continuous',e.target.checked);
  $('pace').onclick=()=>{
    const rates=[.75,.85,.9,1,1.1,1.2,1.35,1.5];
    speed=rates[(rates.indexOf(speed)+1)%rates.length];save('speed',speed);refreshPlayer();
    if(episode)player.speed(speed);else if(playing){pause();listen();}
  };
  $('pages').onchange=e=>navigate(chapterIndex,Number(e.target.value)-1);
  $('seek').oninput=e=>{scrubbing=true;$('elapsed').textContent=clock(Number(e.target.value));};
  $('seek').onpointercancel=()=>{scrubbing=false;};
  $('seek').onchange=e=>{
    scrubbing=false;time=Number(e.target.value);player.seek(time);
    onPosition(time,duration,playing);if(!playing)pausedMedia=false;
    remember();
  };
  $('text').onclick=e=>{if(!getSelection().isCollapsed)return;const w=e.target.closest('[data-w]');if(w)fromWord(Number(w.dataset.w));};
  document.addEventListener('selectionchange',selectionChanged);
  $('selection').onpointerdown=e=>e.preventDefault();
  $('here').onclick=()=>{if(selected)fromWord(selected.index);};
  $('clear').onclick=clearSelection;
  $('copy').onclick=async()=>{try{await navigator.clipboard.writeText(selected.text);notice(tr('copied'));}catch{document.execCommand('copy');}};
  $('send').onclick=async()=>{if(!selected)return;try{if(native)native.share(selected.text);else if(navigator.share)await navigator.share({text:selected.text});else $('copy').click();}catch{}};
  $('ask').onclick=()=>{if(selected)teacher(selected.text);};
  window.addEventListener('pagehide',()=>{remember();stop();});
  document.addEventListener('visibilitychange',()=>{if(document.hidden)remember();});
  new ResizeObserver(()=>document.documentElement.style.setProperty('--dock',$('dock').offsetHeight+'px')).observe($('dock'));
  for(const button of document.querySelectorAll('[data-lang]'))button.onclick=()=>{
    lang=button.dataset.lang;support=chooseSupport();save('lang',lang);shelf();
  };
  $('shelf').onclick=e=>{
    const button=e.target.closest('[data-id],[data-files]');
    if(!button)return;
    if(button.dataset.id)openBook(button.dataset.id);
    else manage(library.books.find(b=>b.id===button.dataset.files));
  };
  if(!native&&'serviceWorker' in navigator){
    const installed=!!navigator.serviceWorker.controller;
    navigator.serviceWorker.addEventListener('controllerchange',()=>{if(installed&&!meta&&!active)location.reload();});
    navigator.serviceWorker.register('./sw.js').catch(()=>$('sync').textContent=tr('connectedOnly'));
  }
  if(!native)json('install.json').then(r=>show('install',r.android)).catch(()=>{});
  library=native?await json('data/catalog.json'):await stored('catalog').catch(()=>null);
  if(!library)library={books:[]};
  for(const b of library.books)if(!b.episodes)b.episodes=[];
  await loadInventory();
  const paired=native?.pairedHost?.();
  if(paired&&validHost(paired)){host=paired;save('host',host);}
  if(library.teacher&&!host)host=library.teacher;
  if(native?.downloadEnglish&&!library.books.length&&!library.teacher&&!saved('lang','')){
    lang=phoneLanguage==='en'&&native.downloadItalian?'it':'en';support=chooseSupport();
  }
  if(native)native.setHost(host);
  if(!library.books.some(b=>b.language===lang)&&library.books.length&&!canGetSeries()){lang=library.books[0].language;support=chooseSupport();}
  shelf();
  if(!native||host)sync();
  else if(!library.books.length&&!canGetSeries())settings();
}
init().catch(err=>{console.error(err);$('status').textContent=tr('error');});
