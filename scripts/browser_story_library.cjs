/* Isolated integration: real book storage/routes, deterministic model/audio and test-only text. */
const assert=require('assert/strict'),fs=require('fs'),os=require('os'),path=require('path');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const base=process.env.STORY_TEST_URL||'http://127.0.0.1:8768',LP='little-prince',HG='hitchhikers-guide';
const narratorUrl='/story-audio/'+'c'.repeat(64)+'.wav',teacherUrl='/audio/'+'d'.repeat(64)+'.wav';
function wav(seconds){const pcm=Buffer.alloc(44+16000*seconds*2);pcm.write('RIFF');pcm.writeUInt32LE(pcm.length-8,4);pcm.write('WAVEfmt ',8);pcm.writeUInt32LE(16,16);pcm.writeUInt16LE(1,20);pcm.writeUInt16LE(1,22);pcm.writeUInt32LE(16000,24);pcm.writeUInt32LE(32000,28);pcm.writeUInt16LE(2,32);pcm.writeUInt16LE(16,34);pcm.write('data',36);pcm.writeUInt32LE(pcm.length-44,40);for(let i=0;i<16000*seconds;i++)pcm.writeInt16LE(Math.round(6000*Math.sin(i*2*Math.PI*440/16000)),44+i*2);return pcm;}
const microphoneFile=path.join(os.tmpdir(),'parliamo-library-browser-mic.wav'),pcm=wav(60);fs.writeFileSync(microphoneFile,wav(3));
async function waitUntil(check){const deadline=Date.now()+10000;while(!check()){if(Date.now()>deadline)throw Error('Timed out waiting for intercepted response.');await new Promise(r=>setTimeout(r,20));}}
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+microphoneFile]});
 try{
 const page=await browser.newPage({viewport:{width:1440,height:1000},permissions:['microphone']});
 const errors=[],external=[],calls=[],offlineCalls=[];let holdNarration=false,heldNarration,holdHelp=false,heldHelp,holdProgress=false,heldProgress;
 page.on('pageerror',err=>errors.push(err.message));
 await page.addInitScript(()=>{const NativeAudio=window.Audio;window.__narrators=[];window.Audio=function(...args){const p=new NativeAudio(...args);if(String(args[0]).startsWith('/story-audio/'))window.__narrators.push(p);return p;};window.Audio.prototype=NativeAudio.prototype;const get=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);window.__streams=[];navigator.mediaDevices.getUserMedia=async(...args)=>{const s=await get(...args);window.__streams.push(s);return s;};});
 await page.route('**/*',route=>{if(new URL(route.request().url()).origin===base)return route.continue();external.push(route.request().url());return route.abort();});
 const serveWav=route=>{const range=/^bytes=(\d+)-(\d*)$/.exec(route.request().headers().range||'');if(!range)return route.fulfill({contentType:'audio/wav',headers:{'Accept-Ranges':'bytes'},body:pcm});const start=Number(range[1]),end=range[2]?Math.min(Number(range[2]),pcm.length-1):pcm.length-1;return route.fulfill({status:206,contentType:'audio/wav',headers:{'Accept-Ranges':'bytes','Content-Range':`bytes ${start}-${end}/${pcm.length}`},body:pcm.subarray(start,end+1)});};
 await page.route('**'+narratorUrl,serveWav);await page.route('**'+teacherUrl,serveWav);
 await page.route('**/api/story/offline?*',route=>{offlineCalls.push(new URL(route.request().url()).searchParams.get('book_id'));return route.continue();});
 const narrationResponse=route=>route.fulfill({json:{url:narratorUrl,narration:'imported',timing:'aligned',duration:60,words:[{text:'Ada',index:0,start:0,end:30}]}});
 await page.route('**/api/story/speech',route=>{calls.push({kind:'narration',...route.request().postDataJSON()});if(holdNarration){holdNarration=false;heldNarration=route;return;}return narrationResponse(route);});
 const helpResponse=route=>route.fulfill({json:{text:'Retour de test pour '+route.request().postDataJSON().book_id,language:route.request().postDataJSON().language,feedback_kind:'text'}});
 await page.route('**/api/story/help',route=>{calls.push({kind:'help',...route.request().postDataJSON()});if(holdHelp){holdHelp=false;heldHelp=route;return;}return helpResponse(route);});
 await page.route('**/api/story/progress',route=>{calls.push({kind:'progress',...route.request().postDataJSON()});if(holdProgress){holdProgress=false;heldProgress=route;return;}return route.continue();});
 await page.route('**/api/speech',route=>{calls.push({kind:'teacher',...route.request().postDataJSON()});return route.fulfill({json:{url:teacherUrl}});});
 await page.route('**/api/story/import',route=>{calls.push({kind:'import',...route.request().postDataJSON()});return route.continue();});
 await page.goto(base);await page.waitForFunction(()=>state.data);
 const original=await page.evaluate(async()=>{const p=await api('/api/profiles',{name:'Library browser '+Date.now(),base:'fr'});await switchProfile(p.id);await api('/api/settings',{auto_speak:false});await refresh();return p.id;});
 await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();
 const choose=async(id,empty=false)=>{await page.locator(`[data-story="book"][data-book="${id}"]`).click();await page.waitForFunction(({id,empty})=>document.querySelector('.story-book-cover')?.dataset.book===id&&(empty?document.querySelector('.story-paper-reader'):document.querySelector('.story-passage')),{id,empty});};
 const answer=()=>page.locator('[data-draft="answer:c1-s1-q1"]');
 const openPractice=async()=>{
   await page.locator('.story-passage[data-section-id="c1-s1"]').waitFor();
   await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();
   await page.locator('details.story-talk > summary').click();
 };
 assert.equal(await page.locator('.story-book-choice').count(),2);assert.equal(await page.locator('.story-chapter').count(),27);
 await openPractice();
 await answer().fill('Mon brouillon du Petit Prince.');await page.locator('#story-discuss').fill('Discussion du Petit Prince.');
 // In-flight narration and queued progress retain their original book context.
 holdNarration=true;await page.locator('[data-story="floating-toggle"]').click();await waitUntil(()=>heldNarration);
 holdProgress=true;await page.locator('[data-story="complete-section"]').click();await waitUntil(()=>heldProgress);await page.locator('[data-story="page-next"]').click();
 assert.equal(await page.locator('.story-page-navigation').getAttribute('aria-busy'),'true');
 await page.locator(`[data-story="book"][data-book="${HG}"]`).click();
 assert.equal(await page.locator('.story-book-cover').getAttribute('data-book'),LP,'The current page must finish saving before leaving');
 await heldProgress.continue();heldProgress=null;await page.locator('.story-passage[data-section-id="c1-s2"]').waitFor();
 await choose(HG,true);await narrationResponse(heldNarration);heldNarration=null;await page.waitForTimeout(100);
 assert.equal(await page.evaluate(()=>window.__narrators.length),0);assert.equal(await page.locator('.story-source').count(),0);assert.equal(await page.locator('.story-passage').count(),0);
 assert.equal(await page.locator('.story-chapter').count(),35);assert.match(await page.locator('.story-book-cover').textContent(),/Douglas Adams/);assert.equal(await page.locator('.story-offline').count(),0);assert.match(await page.locator('.story-paper-reader').textContent(),/Lisez dans votre livre papier/);
 await page.setViewportSize({width:360,height:800});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);await page.setViewportSize({width:1440,height:1000});
 const saves=calls.filter(c=>c.kind==='progress');
 assert.deepEqual(saves.slice(0,3).map(c=>c.section_id),['c1-s1','c1-s1','c1-s2']);assert(saves.every(c=>c.book_id===LP));
 // Imported source and text belong to the selected book; chapter numbering is not capped at XXVII.
 await page.locator('.story-header [data-story="import-toggle"]').click();assert.match(await page.locator('.story-import').textContent(),/Guida galattica per gli autostoppisti/);
 const sample='I\nAda entra nella biblioteca di prova. Cerca un quaderno e saluta il bibliotecario.\n\nII\nAda trova un tavolo tranquillo. Legge una pagina e scrive una domanda.\n\nXXVIII\nLa biblioteca chiude. Ada mette il quaderno nella borsa e torna a casa.';
 await page.locator('[data-field="replace"]').check();await page.locator('[data-field="import-text"]').fill(sample);await page.locator('[data-field="source-title"]').fill('Test-only library fixture');await page.locator('[data-field="source-rights"]').fill('Original test sentences');await page.locator('[data-story-form="import"] button').click();await page.locator('.story-passage').waitFor();
 assert.equal(calls.find(c=>c.kind==='import').book_id,HG);assert.equal(await page.locator('.story-chapter').count(),35);assert.match(await page.locator(`[data-story="book"][data-book="${HG}"] .story-book-readiness`).textContent(),/32.*3/);assert.match(await page.locator('.story-source').textContent(),/Test-only library fixture/);assert.doesNotMatch(await page.locator('.story-source').textContent(),/Perini|Giuseppe/);
 await openPractice();
 assert.equal(await answer().inputValue(),'');assert.equal(await page.locator('#story-discuss').inputValue(),'');assert.equal(await page.locator('[data-story="complete-section"]').isDisabled(),false);
 await answer().fill('Mon brouillon de la bibliothèque.');await page.locator('#story-discuss').fill('Discussion de la bibliothèque.');
 await page.locator('[data-story="floating-toggle"]').click();await page.waitForFunction(()=>window.__narrators.length===1&&!window.__narrators[0].paused);await page.locator('[data-story="floating-ask"]').click();await page.locator('#story-floating-question').fill('Une question pour ce livre.');
 holdHelp=true;await page.locator('[data-story-form="floating-ask"] button').click();await waitUntil(()=>heldHelp);
 await choose(LP);assert.equal(await page.evaluate(()=>window.__narrators[0].getAttribute('src')),null);await helpResponse(heldHelp);heldHelp=null;await page.waitForTimeout(100);assert.equal(await page.locator('.story-feedback').count(),0);
 await page.locator('.story-passage[data-section-id="c1-s2"]').waitFor();
 await page.locator('[data-story="page-previous"]').click();await openPractice();assert.equal(await answer().inputValue(),'Mon brouillon du Petit Prince.');assert.equal(await page.locator('#story-discuss').inputValue(),'Discussion du Petit Prince.');assert.equal(await page.locator('[data-story="complete-section"]').isDisabled(),true);
 await page.locator('[data-story="chapter"][data-number="2"]').click();await page.locator('.story-passage[data-section-id="c2-s1"]').waitFor();
 await choose(HG);await openPractice();assert.equal(await answer().inputValue(),'Mon brouillon de la bibliothèque.');assert.equal(await page.locator('#story-discuss').inputValue(),'Discussion de la bibliothèque.');assert.equal(await page.locator('.story-feedback').count(),0);
 // The teacher uses this book and chosen support language; old history never appears.
 await page.locator('[data-field="support"]').selectOption('en');await page.locator('[data-story="explain"]').click();await page.locator('.story-reader .story-feedback').waitFor();assert.equal(calls.filter(c=>c.kind==='help').at(-1).book_id,HG);assert.equal(calls.filter(c=>c.kind==='help').at(-1).language,'en');
 await page.locator('[data-story="feedback-play"]').click();await page.waitForFunction(()=>audioPlayer.active&&!audioPlayer.element.paused);await choose(LP);assert.equal(await page.evaluate(()=>audioPlayer.active),false);assert.equal(await page.locator('.story-chapter.is-selected').getAttribute('data-number'),'2');
 // Microphone tracks stop at the book boundary, and neither recording nor its response can leak.
 await page.locator('details.story-practice > summary').click();
 await page.locator('[data-story="record"]').click();await page.waitForFunction(()=>document.querySelector('[data-story="record"]').classList.contains('story-recording'));await choose(HG);assert.equal(await page.evaluate(()=>window.__streams.flatMap(s=>s.getTracks()).every(t=>t.readyState==='ended')),true);assert.equal(await page.locator('.story-recording').count(),0);
 await page.locator('[data-story="chapter"][data-number="28"]').click();await page.locator('.story-passage[data-section-id="c28-s1"]').waitFor();
 await page.locator('[data-story="import-toggle"]').first().click();await page.locator('[data-field="import-target"]').selectOption('chapter');assert.equal(await page.locator('[data-field="import-number"]').getAttribute('max'),'1000');await page.locator('[data-field="import-text"]').fill('Brouillon réservé à ce livre.');
 await choose(LP);assert.equal(await page.locator('.story-chapter.is-selected').getAttribute('data-number'),'2');await page.locator('[data-story="import-toggle"]').first().click();assert.equal(await page.locator('[data-field="import-text"]').inputValue(),'');await page.locator('[data-field="import-target"]').selectOption('chapter');assert.equal(await page.locator('[data-field="import-number"]').getAttribute('max'),'27');
 await choose(HG);assert.equal(await page.locator('.story-chapter.is-selected').getAttribute('data-number'),'28');await page.locator('[data-story="import-toggle"]').first().click();assert.equal(await page.locator('[data-field="import-text"]').inputValue(),'Brouillon réservé à ce livre.');
 // Profile changes and a reload preserve each profile's chosen book/chapter independently.
 await page.evaluate(async()=>{const p=await api('/api/profiles',{name:'Other library profile '+Date.now(),base:'fr'});await switchProfile(p.id);});await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();assert.equal(await page.locator('.story-book-cover').getAttribute('data-book'),LP);await openPractice();assert.equal(await answer().inputValue(),'');await choose(HG,true);
 await page.evaluate(async id=>{await switchProfile(id);},original);await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage[data-section-id="c28-s1"]').waitFor();
 await page.reload();await page.waitForFunction(()=>state.data);await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage[data-section-id="c28-s1"]').waitFor();assert.equal(await page.locator('.story-book-cover').getAttribute('data-book'),HG);
 await page.setViewportSize({width:360,height:800});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 assert(offlineCalls.includes(LP)&&offlineCalls.includes(HG));assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 console.log(JSON.stringify({passed:true,bookChooser:true,paperBookDefault:true,dynamicChapterImport:true,bookScopedDraftsAndProgress:true,queuedSavesKeepOriginalBook:true,staleAudioAndHelpDiscarded:true,microphoneAndTeacherStopped:true,profileAndChapterSelectionIsolated:true,offlineRequestsScoped:true,mobile:true,externalRequests:external.length,errors}));
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
