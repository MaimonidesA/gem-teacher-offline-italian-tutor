/* Isolated HTTPS phone regression: real routes/SQLite, synthetic teacher/audio. */
const assert=require('assert/strict'),fs=require('fs'),os=require('os'),path=require('path'),{spawn,spawnSync}=require('child_process');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fixture=String.raw`
import json,os,signal,ssl,threading
from teacher import engine,speech
from teacher.server import AppServer
engine.model_info=lambda *a,**k:{'capabilities':[]}
engine.inventory=lambda:[]
speech.transcribe=lambda *a,**k:'Una frase letta dal mio libro.'
engine.query=lambda *a,**k:{'models':[]}
server=AppServer(('127.0.0.1',0),scheme='https')
context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(os.environ['PHONE_TEST_CERT'],os.environ['PHONE_TEST_KEY'])
server.tls_context=context
def stop(*args): threading.Thread(target=server.shutdown,daemon=True).start()
signal.signal(signal.SIGTERM,stop)
print('https://127.0.0.1:'+str(server.server_port),flush=True)
try: server.serve_forever()
finally: server.server_close()
`;
function wav(seconds){const b=Buffer.alloc(44+32000*seconds);b.write('RIFF');b.writeUInt32LE(b.length-8,4);b.write('WAVEfmt ',8);b.writeUInt32LE(16,16);b.writeUInt16LE(1,20);b.writeUInt16LE(1,22);b.writeUInt32LE(16000,24);b.writeUInt32LE(32000,28);b.writeUInt16LE(2,32);b.writeUInt16LE(16,34);b.write('data',36);b.writeUInt32LE(b.length-44,40);for(let i=0;i<16000*seconds;i++)b.writeInt16LE(Math.round(6000*Math.sin(i*Math.PI*880/16000)),44+i*2);return b;}
(async()=>{
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'parliamo-phone-stories-'));let server,browser,logs='',heldHelp,holdHelp=false;
 try{
 const key=path.join(temp,'key.pem'),cert=path.join(temp,'cert.pem'),mic=path.join(temp,'mic.wav');fs.writeFileSync(mic,wav(3));
 const certificate=spawnSync('openssl',['req','-x509','-newkey','rsa:2048','-nodes','-keyout',key,'-out',cert,'-days','1','-subj','/CN=localhost','-addext','subjectAltName=IP:127.0.0.1'],{encoding:'utf8'});assert.equal(certificate.status,0,certificate.stderr);
 server=spawn('python3',['-c',fixture],{cwd:path.resolve(__dirname,'..'),env:{...process.env,PARLIAMO_DATA:temp,PHONE_TEST_KEY:key,PHONE_TEST_CERT:cert}});
 const base=await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(Error(logs||'Server startup timed out')),10000);server.stdout.on('data',chunk=>{logs+=chunk;const url=logs.match(/https:\/\/127\.0\.0\.1:\d+/);if(url){clearTimeout(timeout);resolve(url[0]);}});server.stderr.on('data',chunk=>logs+=chunk);server.once('exit',code=>{clearTimeout(timeout);reject(Error('Fixture exited '+code+': '+logs));});});
 browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+mic]});
 const context=await browser.newContext({ignoreHTTPSErrors:true,permissions:['microphone'],viewport:{width:390,height:844},isMobile:true,hasTouch:true});
 const page=await context.newPage();page.setDefaultTimeout(10000);const errors=[],external=[],metrics={},helpCalls=[],speechCalls=[],layouts=[];
 page.on('pageerror',error=>errors.push(error.stack||error.message));
 await page.addInitScript(()=>{const Native=window.Audio;window.__narrators=[];window.Audio=function(...args){const p=new Native(...args);if(String(args[0]).startsWith('/story-audio/'))window.__narrators.push(p);return p;};window.Audio.prototype=Native.prototype;const get=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);window.__streams=[];navigator.mediaDevices.getUserMedia=async(...args)=>{const stream=await get(...args);window.__streams.push(stream);return stream;};});
 await page.route('**/*',route=>{if(new URL(route.request().url()).origin===base)return route.continue();external.push(route.request().url());return route.abort();});
 const narrator='/story-audio/'+'a'.repeat(64)+'.wav',teacher='/audio/'+'b'.repeat(64)+'.wav',audio=wav(60);
 const serveAudio=route=>route.fulfill({contentType:'audio/wav',body:audio});
 await page.route('**'+narrator,serveAudio);await page.route('**'+teacher,serveAudio);
 const digital='hitchhikers-guide-digital',narrationCalls=[];
 const guideAudio='/story-audio/'+'c'.repeat(64)+'.wav';
 // Use the real range handler so a narrator change can seek to the paused word.
 fs.mkdirSync(path.join(temp,'story','audio'),{recursive:true});
 fs.writeFileSync(path.join(temp,'story','audio',path.basename(guideAudio)),wav(2));
 await page.route('**/api/story/speech',route=>{
   const request=route.request().postDataJSON();narrationCalls.push(request);
   const series=request.book_id.startsWith('hpmor-');
   const guide=request.book_id===digital||series;
   const [first,second]=series?['Il','volume']:request.chapter>1?['Capitolo',request.chapter+'.']:request.section_id==='c1-s1'?['Ada','aspetta']:['Poi','Ada'];
   const words=guide?[{text:first,index:0,start:0,end:.5},{text:second,index:1,start:.5,end:2}]:[{text:'Quando',index:0,start:0,end:60}];
   const voice=request.book_id===digital&&request.voice==='auto'?'cast':['giorgio','cast'].includes(request.voice)?request.voice:'nicola';
   return route.fulfill({json:{url:guide?guideAudio:narrator,narration:guide?voice:'imported',timing:'aligned',
     timing_source:voice==='cast'?'kokoro-phonemes':undefined,duration:guide?2:60,words}});
 });
 await page.route('**/api/speech',route=>{speechCalls.push(route.request().postDataJSON());return route.fulfill({json:{url:teacher}});});
 const transcript='Una frase letta dal mio libro.', translations={en:'A sentence read from my book.',fr:'Une phrase lue dans mon livre.'};
 const answer=route=>{
   const {action,language,audio}=route.request().postDataJSON();
   const text=action==='translate'?translations[language]:'Le professeur explique le sens avec un exemple italien.';
   return route.fulfill({json:{text,language,heard:audio?transcript:'',feedback_kind:audio?'transcript':'text'}});
 };
 await page.route('**/api/story/help',route=>{helpCalls.push(route.request().postDataJSON());if(holdHelp){holdHelp=false;heldHelp=route;return;}return answer(route);});
 const submitDelayedQuestion=async text=>{
   await page.locator('#story-floating-question').fill(text);
   holdHelp=true;await page.locator('[data-story-form="floating-ask"] button').click();
   await page.waitForFunction(()=>document.querySelector('[data-story-form="floating-ask"] button').disabled);
   const deadline=Date.now()+10000;
   while(!heldHelp){
     if(Date.now()>deadline)throw Error('The delayed teacher request was never sent');
     await new Promise(resolve=>setTimeout(resolve,20));
   }
 };
 const begin=Date.now();await page.goto(base);await page.waitForFunction(()=>state.data);metrics.initialLoadMs=Date.now()-begin;
 assert(await page.evaluate(()=>isSecureContext&&!!navigator.mediaDevices?.getUserMedia));
 await page.evaluate(async()=>{await api('/api/settings',{auto_speak:true,auto_translate:true});await refresh();});
 const enter=Date.now();await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();metrics.littlePrinceOpenMs=Date.now()-enter;
 const checkLayout=async(book)=>{for(const [width,height]of [[320,740],[390,844],[844,390]]){await page.setViewportSize({width,height});const overflow=await page.evaluate(()=>({page:document.documentElement.scrollWidth>innerWidth,reader:document.querySelector('.story-reader').getBoundingClientRect().right>innerWidth}));assert.deepEqual(overflow,{page:false,reader:false},`${book} ${width}x${height}`);layouts.push({book,width,height});}await page.setViewportSize({width:390,height:844});};
 await checkLayout('little-prince');
 await page.locator('[data-story="floating-toggle"]').click();await page.waitForFunction(()=>window.__narrators.length&&!window.__narrators.at(-1).paused);await page.waitForFunction(()=>document.querySelector('.story-word.is-current'));
 const inView=()=>page.locator('.story-word.is-current').evaluate(el=>{
   const rect=el.getBoundingClientRect();
   return rect.top>=0&&rect.bottom<=document.querySelector('.story-floating-controls').getBoundingClientRect().top;
 });
 assert(await inView(),'Listen from the shelf should bring the highlighted word into view');
 await page.locator('[data-story="floating-ask"]').click();const paused=await page.evaluate(()=>window.__narrators.at(-1).currentTime);assert(await page.evaluate(()=>window.__narrators.at(-1).paused));
 await submitDelayedQuestion('Che cosa significa questa parola?');
 const resume=Date.now();await page.locator('[data-story="floating-toggle"]').click();await page.waitForFunction(()=>!window.__narrators.at(-1).paused);metrics.resumeWhileTeacherPendingMs=Date.now()-resume;assert(await page.evaluate(t=>window.__narrators.at(-1).currentTime>=t,paused));
 const speechBefore=speechCalls.length;await answer(heldHelp);heldHelp=null;await page.waitForFunction(()=>!document.querySelector('[data-story-form="floating-ask"] button').disabled);assert.equal(speechCalls.length,speechBefore);assert(await page.evaluate(()=>!window.__narrators.at(-1).paused));
 await page.locator('[data-story="floating-record"]').click();await page.waitForFunction(()=>document.querySelector('[data-story="floating-record"].story-recording:not(:disabled)'));await page.waitForTimeout(600);await page.locator('[data-story="floating-record"]').click();await page.waitForFunction(()=>audioPlayer.active);assert(helpCalls.at(-1).audio);assert.equal(helpCalls.at(-1).action,'explain');
 // The heard transcript can be translated and replayed in either language without changing support.
 const heard=page.locator('.story-floating-controls .story-heard');
 assert.equal(await heard.locator(':scope > p').textContent(),transcript);
 assert.deepEqual(await heard.locator('[data-story="transcript-translate"]').evaluateAll(buttons=>buttons.map(b=>b.dataset.language)),['fr','en']);
 for(const language of ['en','fr']){
   await heard.locator(`[data-story="transcript-translate"][data-language="${language}"]`).tap();
   await page.waitForFunction(({language,text})=>audioPlayer.phase==='playing'&&audioPlayer.segment?.language===language&&audioPlayer.segment?.text===text,{language,text:translations[language]});
   const call=helpCalls.at(-1);assert.equal(call.action,'translate');assert.equal(call.language,language);
   assert.equal(call.transcript,transcript);assert.equal(call.selected_text,undefined);assert.equal(call.question_id,undefined);
   assert.equal(await heard.locator('.story-feedback p').textContent(),translations[language]);assert.equal(await page.locator('[data-field="support"]').inputValue(),'fr');
   await page.evaluate(()=>audioPlayer.stop());const beforeReplay=helpCalls.length;
   await heard.locator('[data-story="feedback-play"]').tap();await page.waitForFunction(()=>audioPlayer.phase==='playing'&&!audioPlayer.element.paused);
   assert.equal(speechCalls.at(-1).language,language);assert.equal(speechCalls.at(-1).text,translations[language]);assert.equal(helpCalls.length,beforeReplay);
 }
 await page.locator('[data-story="floating-book"]').tap();await page.waitForFunction(()=>!window.__narrators.at(-1).paused);
 assert.equal(await page.evaluate(()=>audioPlayer.active),false);assert.equal(await page.evaluate(()=>window.__narrators.length),1);
 await page.locator('[data-story="floating-ask"]').tap();
 const switchStart=Date.now();await page.locator('[data-story="book"][data-book="hitchhikers-guide"]').click();await page.locator('.story-paper-reader').waitFor();metrics.hitchhikerOpenMs=Date.now()-switchStart;assert.equal(await page.locator('.story-chapter').count(),35);assert.equal(await page.locator('[data-story="play"],[data-story="floating-book"]:visible').count(),0);assert(await page.locator('[data-story="floating-toggle"]').isDisabled());assert(await page.evaluate(()=>window.__streams.every(s=>s.getTracks().every(t=>t.readyState==='ended'))));
 await checkLayout('hitchhikers-guide');
 // A slow teacher response must not dismiss the keyboard while notes are edited.
 await page.locator('[data-story="floating-ask"]').click();await submitDelayedQuestion('Spiegami questa idea.');
 await page.locator('#story-notes').fill('La mia nota sul libro.');await page.locator('#story-notes').focus();await page.evaluate(()=>document.querySelector('#story-notes').setSelectionRange(6,9));
 // A short viewport approximates the space left by a phone keyboard.
 await page.setViewportSize({width:390,height:400});await answer(heldHelp);heldHelp=null;await page.waitForFunction(()=>!document.querySelector('[data-story-form="floating-ask"] button').disabled);
 assert.equal(await page.evaluate(()=>document.activeElement.id),'story-notes','Teacher completion must preserve the active note editor');assert.deepEqual(await page.locator('#story-notes').evaluate(x=>[x.selectionStart,x.selectionEnd]),[6,9]);
 await page.locator('[data-story-form="notes"] button').click();await page.waitForFunction(()=>document.querySelector('[data-notes-status]').textContent.includes('enregistrées'));await page.setViewportSize({width:390,height:844});
 const saved=await page.evaluate(()=>api('/api/story/chapter?book_id=hitchhikers-guide&number=1'));assert.equal(saved.progress.notes,'La mia nota sul libro.');
 await page.locator('[data-story="record"]').click();await page.waitForFunction(()=>document.querySelector('[data-story="record"]').classList.contains('story-recording'));await page.waitForTimeout(600);await page.locator('[data-story="record"]').click();await page.locator('[data-result="read:c1-paper"]').waitFor();assert.equal(helpCalls.at(-1).action,'read');assert(helpCalls.at(-1).audio);
 await page.locator('[data-field="support"]').selectOption('en');
 const question=page.locator('.story-question').first();
 assert.deepEqual(await question.locator('[data-story="question-translation"]').evaluateAll(buttons=>buttons.map(b=>b.dataset.language)),['en','fr']);
 for(const language of ['en','fr']){
   await question.locator(`[data-story="question-translation"][data-language="${language}"]`).tap();
   await question.locator(`.story-feedback p[lang="${language}"]`).waitFor();
   assert.equal(helpCalls.at(-1).language,language);assert.equal(helpCalls.at(-1).question_id,await question.getAttribute('data-question-card'));
   assert.equal(await page.locator('[data-field="support"]').inputValue(),'en');
 }
 await page.locator('[data-story="chapter"][data-number="35"]').click();await page.waitForFunction(()=>document.querySelector('.story-reader-heading .story-eyebrow')?.textContent.includes('35'));const lastChapter=await page.locator('[data-story="chapter"][data-number="35"]').boundingBox();assert(lastChapter.x>=0&&lastChapter.x+lastChapter.width<=390,'Selected chapter should remain visible in the horizontal chapter strip');
 await page.locator('[data-story="notebook-chapter"]').click();await page.locator('.story-print-dialog').waitFor();assert.equal(await page.locator('.story-print-dialog').evaluate(x=>x.scrollWidth>x.clientWidth),false);await page.locator('[data-notebook-close]').click();
 // Discover a private digital edition after a reload and keep the two notebooks independent.
 const editions=path.join(temp,'story','editions'),editionFile=path.join(editions,digital+'.json');
 const pages=['Ada aspetta il treno alla stazione. '.repeat(16).trim(),'Poi Ada sale sul treno per Torino. '.repeat(16).trim()];
 const chapters=Array.from({length:35},(_,i)=>({number:i+1,text:i===0?pages.join('\n\n'):`Capitolo ${i+1}. Ada scrive una cartolina.`}));
 fs.mkdirSync(editions,{recursive:true});
 fs.writeFileSync(editionFile,JSON.stringify({book_id:digital,language:'it',chapters}));
 const reloadReader=async(count=2)=>{
   await page.reload();await page.waitForFunction(()=>state.data);
   await page.locator('.sidebar [data-view="story"]').click();
   await page.locator('.story-reader').waitFor();
   assert.equal(await page.locator('.story-books [data-story="book"]').count(),count,'One library entry per book');
 };
 const digitalCard=page.locator(`.story-books [data-book="${digital}"]`);
 const textInView=()=>page.waitForFunction(()=>{
   const first=document.querySelector('.story-word')?.getBoundingClientRect();
   return first&&first.top>=0&&first.bottom<document.querySelector('.story-floating-controls').getBoundingClientRect().top;
 });
 const onDigitalPage=async index=>{
   await page.waitForFunction(({book,text})=>document.querySelector('.story-book-cover')?.dataset.book===book&&document.querySelector('.story-passage')?.textContent===text,{book:digital,text:pages[index]});
   assert.equal(await page.locator('.story-floating-controls').count(),1);
   assert.equal(await page.locator('.story-page-navigation').count(),1);
   assert.equal(await page.locator('.story-editions [data-story="book"]').count(),1);
   assert.equal(await page.locator('.story-chapter').count(),35);
 };
 // The phone bookmarked the paper course when it was the only available edition.
 await page.route('**/api/story/offline?book_id='+digital,async route=>{
   const response=await route.fetch();
   return route.fulfill({response,json:{...await response.json(),narrator:'cast',voices:['nicola','giorgio','cast']}});
 });
 const characters=page.locator('[data-field="characters"]');
 const voice=page.locator('[data-field="voice"]');
 await page.evaluate(id=>localStorage.setItem('parliamo.story.voice.'+state.profileId+':'+id,'auto'),digital);
 await reloadReader();
 assert.equal(await page.locator('.story-book-cover').getAttribute('data-book'),digital,'A pre-import bookmark should open the new read-along');
 await onDigitalPage(0);
 await digitalCard.tap();await textInView();
 const play=page.locator('[data-story="floating-toggle"]');
 const autoContinue=page.locator('[data-field="auto-continue"]');
 const questions=page.locator('[data-story="end-questions"]');
 const nextRecording=page.locator('[data-story="end-continue"]');
 const waitForChoice=async()=>{
   await questions.waitFor();
   await page.waitForFunction(()=>audioPlayer.phase==='playing'&&
     audioPlayer.segment.text===document.querySelector('.story-page-break p')?.textContent);
   assert(await page.evaluate(()=>window.__narrators.at(-1).ended));
   assert.equal(speechCalls.at(-1).language,await page.locator('[data-field="support"]').inputValue());
   assert(await nextRecording.isVisible());
   assert.equal(await page.locator('.story-question:visible').count(),0);
 };
 const atSecondRecording=async()=>{
   await onDigitalPage(1);
   await page.waitForFunction(()=>window.__narrators.at(-1)?.paused===false&&document.querySelector('.story-word.is-current'));
   assert.equal(narrationCalls.at(-1).section_id,'c1-s2');
   assert.equal(await page.locator('.story-question:visible').count(),0);
 };
 assert.equal(await page.locator('.story-question:visible').count(),0);
 assert.equal(await page.locator('details.story-practice[open],details.story-talk[open],details.story-notes[open]').count(),0);
 assert.equal(await autoContinue.isChecked(),false,'Continuous playback should be opt-in');
 assert(await characters.isChecked(),'Saved automatic narration should now use character voices');
 assert.equal(await voice.count(),0,'Do not duplicate the character switch in a dropdown');
 assert(await play.isEnabled());
 const firstReading=narrationCalls.length;
 await play.tap();
 await page.waitForFunction(()=>window.__narrators.at(-1)?.currentTime>=.5&&document.querySelector('.story-word.is-current')?.textContent==='aspetta');
 assert.equal(narrationCalls[firstReading].book_id,digital);
 assert.deepEqual(narrationCalls.slice(firstReading).map(c=>[c.voice,c.section_id]),[['auto','c1-s1'],['auto','c1-s2']]);
 assert(await inView(),'The Guida highlight should follow the recording above the phone controls');
 await play.tap();
 await page.waitForFunction(()=>window.__narrators.at(-1).paused);
 // Changing pace must keep the original file and position, even on a phone.
 const pace=page.locator('[data-field="pace"]');
 const beforePace=narrationCalls.length;
 const pausedTime=await page.evaluate(()=>{
   window.__pausedGuide=window.__narrators.at(-1);
   return window.__pausedGuide.currentTime;
 });
 await pace.selectOption('0.9');
 assert(await page.evaluate(time=>window.__pausedGuide===window.__narrators.at(-1)&&
   window.__pausedGuide.paused&&window.__pausedGuide.currentTime===time&&
   Math.abs(window.__pausedGuide.playbackRate-.9)<.001,pausedTime));
 assert.equal(narrationCalls.length,beforePace);
 await characters.uncheck();
 assert.deepEqual(await voice.locator('option').allTextContents().then(labels=>labels.slice(0,2)),['Nicola','Giorgio']);
 await voice.selectOption('giorgio');
 assert.equal(narrationCalls.length,beforePace,'A paused voice change should wait for Resume');
 await play.tap();
 await page.waitForFunction(()=>window.__narrators.at(-1)!==window.__pausedGuide&&!window.__narrators.at(-1).paused);
 assert.equal(narrationCalls.at(-1).voice,'giorgio');
 assert(await page.evaluate(()=>window.__narrators.at(-1).currentTime>=.5),'The new narrator should resume at the paused word');
 await play.tap();
 await characters.check();
 await characters.uncheck();
 assert.equal(await voice.inputValue(),'giorgio','Turning characters off should restore the last single narrator');
 await page.setViewportSize({width:1366,height:850});
 await reloadReader();
 await characters.waitFor();
 assert(!await characters.isChecked(),'Preserve explicit opt-out after reopening Guida');
 assert.equal(await voice.inputValue(),'giorgio');
 const beforeSwitch=narrationCalls.length;
 await play.click();
 await page.waitForFunction(()=>window.__narrators.at(-1)?.currentTime>=.5);
 await characters.check();
 await page.waitForFunction(()=>window.__narrators.length>=2&&!window.__narrators.at(-1).paused);
 assert.deepEqual(narrationCalls.slice(beforeSwitch).filter(c=>c.section_id==='c1-s1').map(c=>c.voice),['giorgio','cast']);
 assert(await page.evaluate(()=>window.__narrators.at(-1).currentTime>=.5),'A live switch should retain the word');
 await play.click();
 await page.setViewportSize({width:390,height:844});
 await reloadReader();
 assert(await characters.isChecked(),'An explicit switch to character voices should also survive reopening');
 // Finishing a page should wait for a decision, then continue reading with one tap.
 const beforePageEnd=speechCalls.length,beforeGuidaCast=narrationCalls.length;
 await play.tap();
 await waitForChoice();
 assert.deepEqual(narrationCalls.slice(beforeGuidaCast).map(c=>[c.voice,c.section_id]),
   [['cast','c1-s1'],['cast','c1-s2']],'Guida dialogue should prepare just the next page while it plays');
 assert(!speechCalls.slice(beforePageEnd).some(part=>part.language==='it'));
 await nextRecording.tap();await atSecondRecording();await play.tap();
 await page.locator('[data-story="page-previous"]').tap();await onDigitalPage(0);
 await page.locator('.story-books [data-book="little-prince"]').tap();
 await page.waitForFunction(()=>document.querySelector('.story-book-cover')?.dataset.book==='little-prince'&&document.querySelector('.story-passage'));
 let releaseCheck;
 const inventoryGate=new Promise(resolve=>{releaseCheck=resolve;});
 await page.route('**/api/story/offline?book_id='+digital,async route=>{
   await inventoryGate;await route.continue();
 },{times:1});
 await digitalCard.tap();
 await onDigitalPage(0); // No waiting for the audio inventory before showing the page.
 releaseCheck();
 await page.locator('.story-offline').waitFor();
 await checkLayout(digital);
 const openNotes=async()=>{
   if(!await page.locator('#story-notes').isVisible())await page.locator('details.story-notes > summary').tap();
 };
 await openNotes();
 assert.equal(await page.locator('#story-notes').inputValue(),'');
 const digitalNote='Un appunto sulla lettura digitale.';
 await page.locator('#story-notes').fill(digitalNote);
 await page.locator('[data-story="page-next"]').tap();await onDigitalPage(1);
 await openNotes();
 assert.equal(await page.locator('#story-notes').inputValue(),digitalNote);
 await page.locator('#story-notes').fill(digitalNote+' Seconda pagina.');
 await page.locator('.story-editions [data-book="hitchhikers-guide"]').tap();await page.locator('.story-paper-reader').waitFor();
 // An intentional switch to paper after import must survive a reload.
 await reloadReader();
 assert(await page.locator('.story-paper-reader').isVisible());
 assert(await digitalCard.isVisible(),'The library should always offer the read-along when imported');
 assert(await play.isEnabled(),'The paper lesson should offer a shortcut to the digital text');
 const beforeShortcut=narrationCalls.length;
 await play.tap();await onDigitalPage(1);await textInView();
 assert.equal(narrationCalls.length,beforeShortcut,'Opening text should wait for a separate Listen tap');
 await page.locator('.story-editions [data-book="hitchhikers-guide"]').tap();await page.locator('.story-paper-reader').waitFor();
 assert.equal(await page.locator('.story-editions [data-story="book"]').count(),1);
 await page.locator('[data-story="chapter"][data-number="1"]').tap();await page.locator('[data-question-card="c1-paper-q1"]').waitFor();
 assert.equal(await page.locator('#story-notes').inputValue(),saved.progress.notes);
 const digitalProgress=await page.evaluate(async book=>(await api('/api/story/chapter?book_id='+book+'&number=1')).progress,digital);
 assert.equal(digitalProgress.section_id,'c1-s2');assert.equal(digitalProgress.notes,digitalNote+' Seconda pagina.');
 assert.deepEqual(digitalProgress.completed_sections,[]);
 await page.locator(`.story-editions [data-book="${digital}"]`).tap();await onDigitalPage(1);
 assert.equal(await page.locator('#story-notes').inputValue(),digitalProgress.notes);
 await page.locator('.story-editions [data-book="hitchhikers-guide"]').tap();await page.locator('.story-paper-reader').waitFor();
 assert.equal(await page.locator('#story-notes').inputValue(),saved.progress.notes);
 await digitalCard.tap();await onDigitalPage(1);await textInView();
 // A missing file should temporarily reopen the paper course and preserve the digital bookmark.
 await page.locator('.story-offline').waitFor();
 fs.renameSync(editionFile,editionFile+'.bak');
 await reloadReader();
 assert(await page.locator('.story-paper-reader').isVisible());
 assert.equal(await digitalCard.count(),0);
 assert(await play.isDisabled(),'No narration is available for a paper-only lesson');
 assert.equal(await page.locator('#story-notes').inputValue(),saved.progress.notes);
 fs.renameSync(editionFile+'.bak',editionFile);
 await reloadReader();await onDigitalPage(1);
 assert.equal(await page.locator('#story-notes').inputValue(),digitalProgress.notes);
 await page.locator('[data-story="page-previous"]').tap();await onDigitalPage(0);
 // A text selection holds automatic reading. Closing it restores the end choices.
 await autoContinue.check();
 await play.tap();await page.locator('.story-word.is-current').first().waitFor();
 await page.evaluate(()=>{
   const range=document.createRange(),selection=getSelection();
   range.selectNodeContents(document.querySelector('[data-word="2"]'));
   selection.removeAllRanges();selection.addRange(range);
 });
 await page.locator('.story-selection').waitFor();
 await page.waitForFunction(()=>window.__narrators.at(-1).ended);
 await onDigitalPage(0);
 assert(!await questions.isVisible());
 await page.locator('[data-story="selection-clear"]').tap();
 await questions.waitFor();
 assert(await nextRecording.isVisible());
 // Turning continuous reading off mid-page restores the teacher's next pause.
 const beforeContinuous=narrationCalls.length,beforeAutomaticTurn=speechCalls.length;
 await play.tap();await atSecondRecording();
 assert.equal(speechCalls.length,beforeAutomaticTurn);
 await autoContinue.uncheck();
 await waitForChoice();
 assert.deepEqual(narrationCalls.slice(beforeContinuous).map(call=>call.section_id),['c1-s2'],
   'Replay should reuse the first recording and request only the next page');
 assert.equal(await page.locator('.story-chapter[aria-current="page"]').getAttribute('data-number'),'1');
 await questions.tap();
 await page.locator('.story-question:visible').first().waitFor();
 assert.equal(await page.locator('.story-question:visible').count(),1);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 const afterContinuous=await page.evaluate(async book=>(await api('/api/story/chapter?book_id='+book+'&number=1')).progress,digital);
 assert.equal(afterContinuous.section_id,'c1-s2');
 assert.deepEqual(afterContinuous.completed_sections,[],'Listening alone must not award completion');
 assert(!afterContinuous.completed);
 // A single Listen tap crosses the last chapter boundary and ends in this book.
 await page.locator('[data-story="chapter"][data-number="34"]').tap();
 await page.locator('.story-passage[data-section-id="c34-s1"]').waitFor();
 await autoContinue.check();
 const beforeFinalPages=narrationCalls.length,beforeFinalSpeech=speechCalls.length;
 await play.tap();
 await page.waitForFunction(()=>!window.__narrators.at(-1)?.paused&&document.querySelector('.story-word.is-current'));
 await page.evaluate(()=>{window.__firstPlayer=window.__narrators.at(-1);});
 await page.waitForFunction(()=>document.querySelector('.story-passage')?.dataset.sectionId==='c35-s1'&&
   !window.__narrators.at(-1)?.paused&&document.querySelector('.story-word.is-current'));
 assert(await page.evaluate(()=>window.__firstPlayer===window.__narrators.at(-1)),
   'Automatic chapter turns should reuse the audio element unlocked by the phone tap');
 await page.locator('.story-page-break p').waitFor();
 assert(await page.evaluate(()=>window.__firstPlayer.ended));
 assert(!await nextRecording.isVisible());
 assert.equal(await page.evaluate(()=>audioPlayer.active),false);
 assert.equal(speechCalls.length,beforeFinalSpeech,'The teacher stays quiet through the final page');
 assert.deepEqual(narrationCalls.slice(beforeFinalPages).map(call=>[call.book_id,call.section_id]),
   [[digital,'c34-s1'],[digital,'c35-s1']]);
 assert(await page.locator('[data-story="page-next"]').isDisabled());
 assert.equal(await page.locator('.story-question:visible').count(),0);
 for(const number of [34,35]){
   const progress=await page.evaluate(async({book,number})=>
     (await api('/api/story/chapter?book_id='+book+'&number='+number)).progress,{book:digital,number});
   assert.deepEqual(progress.completed_sections,[]);
   assert(!progress.completed);
 }
 // Exercise all six bindings without requiring a downloaded novel or any voices.
 for(const [index,count] of [21,16,27,21,14,23].entries()){
   const book='hpmor-'+(index+1);
   const chapters=Array.from({length:count},(_,i)=>{
     const sentence=`Il volume ${index+1} contiene il capitolo ${i+1}. Ada prende appunti.`;
     return {number:i+1,text:i===0?[sentence.repeat(11),sentence.repeat(12)].join('\n\n'):sentence};
   });
   fs.writeFileSync(path.join(editions,book+'.json'),JSON.stringify({book_id:book,language:'it',chapters}));
 }
 await reloadReader(8);
 const shelf=page.locator('.story-shelf');
 await shelf.evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
 const bounds=await shelf.boundingBox(),start=await shelf.evaluate(el=>el.scrollLeft);
 const touch=await page.context().newCDPSession(page);
 // Native horizontal touch scrolling must stay inside the shelf.
 for(const fraction of [.86,.68,.44,.17,0]){
   const type=fraction===.86?'touchStart':fraction?'touchMove':'touchEnd';
   await touch.send('Input.dispatchTouchEvent',{type,touchPoints:fraction?[{x:bounds.x+bounds.width*fraction,y:bounds.y+bounds.height/2}]:[]});
 }
 await page.waitForFunction(left=>document.querySelector('.story-shelf').scrollLeft>left+40,start);
 await touch.detach();
 await page.emulateMedia({reducedMotion:'reduce'});
 await shelf.evaluate(el=>el.scrollLeft=el.scrollWidth);
 await page.waitForFunction(()=>document.querySelector('.story-shelf-arrow[data-step="1"]').disabled);
 const end=await shelf.evaluate(el=>el.scrollLeft);
 await page.locator('[data-story="shelf-scroll"][data-step="-1"]').tap();
 await page.waitForFunction(left=>document.querySelector('.story-shelf').scrollLeft<left-40,end);
 await page.locator('[data-story="shelf-scroll"][data-step="1"]').tap();
 await page.waitForFunction(left=>document.querySelector('.story-shelf').scrollLeft>=left-1,end);
 const last=page.locator('.story-books [data-book="hpmor-6"]');
 await last.tap();await page.locator('.story-book-cover[data-book="hpmor-6"]').waitFor();
 await textInView();
 assert(!await autoContinue.isChecked(),'Continuous reading is a separate choice for each book');
 assert.match(await page.locator('.story-passage').textContent(),/volume 6 contiene il capitolo 1/);
 assert.equal(await page.locator('.story-editions').count(),0);
 assert.equal(await last.getAttribute('aria-pressed'),'true');
 assert.match(await page.locator('.story-reader-heading').innerText(),/PDF [^\d]+100/i);
 assert.equal(await page.locator('.story-question:visible').count(),0);
 const seriesStart=narrationCalls.length;
 await play.tap();
 await page.waitForFunction(()=>document.querySelector('.story-word.is-current'));
 await play.tap();
 assert.deepEqual(narrationCalls.slice(seriesStart).map(a=>[a.book_id,a.section_id]),
   [['hpmor-6','c1-s1'],['hpmor-6','c1-s2']],'Prepare exactly one page ahead in the selected volume');
 assert.equal(await page.locator('.story-passage').getAttribute('data-section-id'),'c1-s1');
 const volumeProgress=await page.evaluate(async()=>(await api('/api/story/chapter?book_id=hpmor-6&number=1')).progress);
 assert.equal(volumeProgress.section_id,'c1-s1');
 assert.deepEqual(volumeProgress.completed_sections,[]);
 const box=await last.boundingBox();
 assert(box.x>=0&&box.x+box.width<=390,'The selected binding must stay within the phone shelf');
 await checkLayout('hpmor-6');
 await page.setViewportSize({width:1280,height:900});
 assert(await shelf.evaluate(el=>el.scrollWidth===el.clientWidth),'All eight bindings should fit a wide desktop');
 await page.setViewportSize({width:390,height:844});
 await page.waitForFunction(()=>document.querySelector('.story-book-choice.is-selected').getBoundingClientRect().right<=innerWidth);
 // On a recorded page Auto plays the attachment even when Nicola is installed.
 // Switching voices without matching timings must still start the new audio.
 await page.route('**/api/story/chapter?book_id=hpmor-6&number=1',async route=>{
   const response=await route.fetch();
   return route.fulfill({response,json:{...await response.json(),recordings:['c1-s1'],
     italian_dubs:[{id:'45VTIwDrhMw',label:'4–5'}]}});
 });
 await page.route('**/api/story/offline?book_id=hpmor-6',route=>route.fulfill({json:{
   narrator:'nicola',voices:['nicola','giorgio','cast'],audio_ready:1,sections:2,timings_ready:0}}));
 await page.route('**/api/story/speech',route=>{
   const request=route.request().postDataJSON();
   if(request.section_id!=='c1-s1'||request.voice!=='auto')return route.fallback();
   return route.fulfill({json:{url:narrator,narration:'imported',timing:'unavailable',words:[],duration:60}});
 });
 await reloadReader(8);
 const dubs=page.locator('details.story-dubs');
 assert.equal(await dubs.evaluate(el=>el.open),false);
 assert.equal(await dubs.locator('a').count(),1);
 assert.equal(await dubs.locator('a').getAttribute('href'),'https://www.youtube.com/watch?v=45VTIwDrhMw');
 await voice.locator('option[value="nicola"]').waitFor({state:'attached'});
 assert.match(await voice.locator('option[value="auto"]').textContent(),/Enregistrement|Recording/);
 const awaitRecording=async()=>{
   await page.waitForFunction(path=>window.__narrators.at(-1)?.src.endsWith(path)&&!window.__narrators.at(-1).paused,narrator);
   assert.equal(await page.locator('.story-word.is-current').count(),0);
   assert.match(await page.locator('.story-audio-status').innerText(),/sans minutage|without reliable word timing/);
 };
 await play.tap();await awaitRecording();
 await voice.selectOption('nicola');
 await page.waitForFunction(()=>document.querySelector('.story-word.is-current[data-word="1"]'));
 assert.equal(narrationCalls.findLast(call=>call.section_id==='c1-s1').voice,'nicola');
 await voice.selectOption('auto');await awaitRecording();
 assert.match(await page.locator('.story-audio-status').innerText(),/début de cette page|top of this page/);
 // Inspect the native navigation decision after the reader handles the click.
 // Cancel it here and use a local fragment so the fixture never opens YouTube.
 const linkAction=await dubs.locator('a').evaluate(link=>{
   let prevented;
   document.querySelector('#app').addEventListener('click',event=>{
     prevented=event.defaultPrevented;
     event.preventDefault();
   },{once:true});
   link.href='#test-dub';
   link.click();
   return {prevented,paused:window.__narrators.at(-1).paused};
 });
 assert.deepEqual(linkAction,{prevented:false,paused:true});
 await voice.selectOption('nicola');
 await reloadReader(8);
 assert.equal(await voice.inputValue(),'nicola','Explicit Nicola should survive reopening a recorded book');
 await page.locator('[data-story="page-next"]').tap();
 await page.locator('[data-section-id="c1-s2"]').waitFor();
 const unrecorded=await voice.locator('option').allTextContents();
 assert.equal(unrecorded.filter(label=>label==='Nicola').length,1);
 assert(!unrecorded.some(label=>/Enregistrement|Recording/.test(label)));
 assert.match(await voice.locator('option[value="cast"]').textContent(),/Dialogues · IA|Dialogue · AI/);
 await voice.selectOption('cast');
 await play.tap();
 await page.waitForFunction(()=>document.querySelector('.story-word.is-current'));
 assert.equal(narrationCalls.at(-1).voice,'cast');
 assert.match(await page.locator('.story-audio-status').innerText(),/Suivi mot à mot|Word highlighting/);
 await play.tap();await reloadReader(8);
 assert.equal(await voice.inputValue(),'cast','Synthetic dialogue should survive reopening a book');
 // Phone setup handles native and portable metadata without a pinned HTTPS port.
 for(const portable of [false,true]){await page.route('**/api/network',route=>route.fulfill({json:{enabled:false,portable,urls:[]}}));await page.goto(base+'/phone.html');await page.waitForFunction(()=>!document.querySelector('#phone-addresses').textContent.includes('Finding'));const text=await page.locator('#phone-addresses').textContent();assert(text.includes(portable?'portable launcher':'start_teacher.sh --lan'));await page.unroute('**/api/network');}
 await page.route('**/api/network',route=>route.fulfill({json:{enabled:true,portable:true,stable_url:base,urls:[base]}}));await page.reload();await page.locator('#phone-addresses a').waitFor();assert.equal(await page.locator('#phone-addresses a').count(),1);assert.equal(await page.locator('#phone-addresses a').getAttribute('href'),base);assert.equal(await page.locator('body').textContent().then(x=>x.includes('.local:9443')),false);
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 const report={passed:true,secureContext:true,syntheticAudio:true,realDatabase:true,layouts,metrics,keyboardFocusPreserved:true,notesSaved:true,bothBookMicrophones:true,pauseResumeDuringDelayedTeacher:true,transcriptTranslationReplay:true,explicitQuestionLanguages:true,resumeBookFromTeacher:true,digitalEditionNavigation:true,legacyPaperBookmark:true,digitalNarration:true,paceKeepsPosition:true,pageEndChoice:true,selectionHoldsReading:true,continuousReading:true,chapterBoundary:true,explicitPaperChoice:true,separateEditionNotebooks:true,phoneSetupNativeAndPortable:true,errors,external};
 const out=process.env.PHONE_STORY_REPORT;if(out){fs.mkdirSync(path.dirname(out),{recursive:true});fs.writeFileSync(out,JSON.stringify(report,null,2));}console.log(JSON.stringify(report));
 }catch(error){console.error(logs.slice(-1500));throw error;}finally{if(heldHelp)await heldHelp.abort().catch(()=>{});if(browser)await browser.close();if(server){server.kill('SIGTERM');await new Promise(resolve=>{if(server.exitCode!==null)return resolve();server.once('exit',resolve);setTimeout(()=>{if(server.exitCode===null)server.kill('SIGKILL');resolve();},5000).unref();});}fs.rmSync(temp,{recursive:true,force:true});}
})().catch(error=>{console.error(error);process.exit(1);});
