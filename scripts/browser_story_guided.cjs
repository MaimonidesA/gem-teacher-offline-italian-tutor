/* Self-contained guided-lesson regression: real chapters/progress, deterministic teacher/audio. */
const assert=require('assert/strict'),fs=require('fs'),os=require('os'),path=require('path'),{spawn}=require('child_process');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fixture=String.raw`
import signal,threading
from teacher import engine,speech
from teacher.server import AppServer
engine.model_info=lambda *a,**k:{'capabilities':[]}
engine.inventory=lambda:[]
engine.query=lambda *a,**k:{'models':[]}
speech.transcribe=lambda *a,**k:'Una frase letta dal mio libro.'
server=AppServer(('127.0.0.1',0))
def stop(*args): threading.Thread(target=server.shutdown,daemon=True).start()
signal.signal(signal.SIGTERM,stop)
print('http://127.0.0.1:'+str(server.server_port),flush=True)
try: server.serve_forever()
finally: server.server_close()
`;
function wav(seconds){const b=Buffer.alloc(44+32000*seconds);b.write('RIFF');b.writeUInt32LE(b.length-8,4);b.write('WAVEfmt ',8);b.writeUInt32LE(16,16);b.writeUInt16LE(1,20);b.writeUInt16LE(1,22);b.writeUInt32LE(16000,24);b.writeUInt32LE(32000,28);b.writeUInt16LE(2,32);b.writeUInt16LE(16,34);b.write('data',36);b.writeUInt32LE(b.length-44,40);for(let i=0;i<16000*seconds;i++)b.writeInt16LE(Math.round(6000*Math.sin(i*Math.PI*880/16000)),44+i*2);return b;}
async function waitUntil(check,label){
 const deadline=Date.now()+10000;
 while(!check()){
  if(Date.now()>deadline)throw Error('Timed out waiting for '+label);
  await new Promise(resolve=>setTimeout(resolve,20));
 }
}
(async()=>{
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'parliamo-guided-stories-'));let server,browser,logs='',heldHelp,holdHelp=false,heldSpeech,holdSpeech=false,readFollowup='',unclearAnswer=false;
 try{
 const mic=path.join(temp,'mic.wav');fs.writeFileSync(mic,wav(3));
 server=spawn('python3',['-c',fixture],{cwd:path.resolve(__dirname,'..'),env:{...process.env,PARLIAMO_DATA:temp}});
 const base=await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(Error(logs||'Server startup timed out')),10000);server.stdout.on('data',chunk=>{logs+=chunk;const url=logs.match(/http:\/\/127\.0\.0\.1:\d+/);if(url){clearTimeout(timeout);resolve(url[0]);}});server.stderr.on('data',chunk=>logs+=chunk);server.once('exit',code=>{clearTimeout(timeout);reject(Error('Fixture exited '+code+': '+logs));});});
 browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+mic]});
 const page=await browser.newPage({viewport:{width:390,height:844},permissions:['microphone']});page.setDefaultTimeout(10000);
 const errors=[],external=[],speech=[],help=[],narration=[];page.on('pageerror',error=>errors.push(error.message));
 await page.addInitScript(()=>{const Native=window.Audio;window.__audios=[];window.__overlaps=[];window.__blockNextAudio=false;window.Audio=function(...args){const p=new Native(...args);window.__audios.push(p);p.addEventListener('play',()=>{if(window.__audios.filter(a=>!a.paused&&!a.ended).length>1)window.__overlaps.push('overlap');});const play=p.play.bind(p);p.play=()=>{if(window.__blockNextAudio){window.__blockNextAudio=false;return Promise.reject(new DOMException('Gesture required','NotAllowedError'));}return play();};return p;};window.Audio.prototype=Native.prototype;});
 const narrator='/story-audio/'+'a'.repeat(64)+'.wav',teacher='/audio/'+'b'.repeat(64)+'.wav';
 await page.route('**/*',route=>{if(new URL(route.request().url()).origin===base)return route.continue();external.push(route.request().url());return route.abort();});
 for(const url of [narrator,teacher])await page.route('**'+url,route=>route.fulfill({contentType:'audio/wav',body:wav(url===narrator?2:30)}));
 await page.route('**/api/story/speech',route=>{narration.push(route.request().postDataJSON());return route.fulfill({json:{url:narrator,narration:'imported',timing:'aligned',duration:2,words:[{text:'Quando',index:0,start:0,end:2}]}});});
 const speechReply=route=>route.fulfill({json:{url:teacher}});
 await page.route('**/api/speech',route=>{speech.push(route.request().postDataJSON());if(holdSpeech){holdSpeech=false;heldSpeech=route;return;}return speechReply(route);});
 const helpReply=route=>{if(unclearAnswer){unclearAnswer=false;return route.fulfill({json:{text:'Je n’ai pas entendu clairement. Réessayez.',language:'fr',heard:'',feedback_kind:'unclear'}});}return route.fulfill({json:{text:'Votre idée est claire. Expliquez aussi votre raison en italien.'+(route.request().postDataJSON().action==='read'&&readFollowup?'\n\n'+readFollowup:''),language:route.request().postDataJSON().language,heard:route.request().postDataJSON().audio?'La mia risposta in italiano.':'',feedback_kind:'transcript'}});};
 await page.route('**/api/story/help',route=>{help.push(route.request().postDataJSON());if(holdHelp){holdHelp=false;heldHelp=route;return;}return helpReply(route);});
 const stage=async value=>page.locator(`[data-guide-stage="${value}"]`).waitFor();
 const answerCurrent=async()=>{const q=page.locator('.story-question.is-guided'),id=await q.getAttribute('data-question-card');await q.locator('textarea').fill('La mia risposta spiega il motivo della scelta.');await q.locator('form button').click();await stage('feedback');assert.equal(help.at(-1).question_id,id);assert.match(await page.locator('.story-guide-message').textContent(),/Votre idée est claire/);};
 const stopTeacher=()=>page.evaluate(()=>audioPlayer.stop());
 const finishNarrator=async()=>{
   const choose=page.locator('[data-story="end-questions"]');
   await choose.waitFor();
   assert(await page.locator('[data-story="end-continue"]').isVisible());
   assert.equal(await page.locator('.story-question:visible').count(),0,'The narrator waits for a decision before starting any exercise');
   assert(!speech.some(s=>s.language==='it'&&s.text.includes('?')),'Finishing a guided page should not ask an Italian exercise immediately');
   await choose.click();await stage('question');
 };
 await page.goto(base);await page.waitForFunction(()=>state.data);await page.evaluate(async()=>{await api('/api/settings',{auto_speak:true});await refresh();});
 await page.locator('.sidebar [data-view="story"]').click();await stage('idle');assert.equal(speech.length,0);assert.equal(narration.length,0);assert.equal(help.length,0);
 // The teacher introduces the chapter before any narrator request; browser gesture recovery is available.
 await page.evaluate(()=>window.__blockNextAudio=true);await page.locator('[data-story="guide-start"]').click();await stage('reading');assert.equal(await page.locator('[data-story="guide-listen"]').count(),0);await page.locator('#audio-permission:not([hidden])').waitFor();assert.equal(narration.length,0);assert.equal(help.length,0);assert.match(speech[0].text,/Bonjour.*chapitre 1/);assert.equal(speech[0].language,'fr');await page.locator('[data-action="resume-audio"]').click();await page.waitForFunction(()=>audioPlayer.active&&!audioPlayer.element.paused);
 await page.locator('[data-story="floating-book"]').click();await page.waitForFunction(()=>document.querySelector('.story-word.is-current'));assert.equal(await page.evaluate(()=>audioPlayer.active),false);await finishNarrator();await page.waitForFunction(()=>audioPlayer.active);assert.equal(await page.locator('.story-question.is-guided').count(),1);assert.equal(await page.locator('[data-story="guide-next"]').count(),0);assert(speech.some(s=>s.language==='it'&&s.text.includes('?')));
 const firstQuestion=await page.locator('.story-question.is-guided').getAttribute('data-question-card'),speechCount=speech.length;await page.waitForTimeout(100);assert.equal(speech.length,speechCount,'Waiting does not request another question');
 await answerCurrent();await page.locator('[data-story="guide-next"]').click();await stage('question');assert.notEqual(await page.locator('.story-question.is-guided').getAttribute('data-question-card'),firstQuestion);
 // Explicit stop cancels pending teacher playback and clears automatic stage progression.
 await page.locator('[data-story="guide-stop"]').click();await stage('idle');assert.equal(await page.evaluate(()=>audioPlayer.active),false);
 const passage=id=>page.locator(`.story-passage[data-section-id="${id}"]`).waitFor();
 const openingChapter=await page.evaluate(()=>api('/api/story/chapter?book_id=little-prince&number=1'));
 await page.locator('[data-story="guide-start"]').click();await page.locator('[data-story="page-next"]').click();await passage(openingChapter.sections[1].id);await page.waitForFunction(()=>document.querySelector('.story-page-navigation')?.getAttribute('aria-busy')==='false');await stage('idle');assert.equal(await page.evaluate(()=>audioPlayer.active),false);
 // Starting a guide near the end returns to earlier unfinished sections before chapter completion.
 const currentChapter=await page.evaluate(()=>api('/api/story/chapter?book_id=little-prince&number='+document.querySelector('.story-chapter[aria-current="page"]').dataset.number));
 const currentId=await page.locator('.story-passage').getAttribute('data-section-id'),currentSection=currentChapter.sections.findIndex(section=>section.id===currentId);assert(currentSection>=0);
 for(let index=currentSection+1;index<currentChapter.sections.length;index++){await page.locator('[data-story="page-next"]').click();await passage(currentChapter.sections[index].id);}
 await page.locator('[data-story="guide-start"]').click();await page.locator('[data-story="guide-question"]').click();await stage('question');
 while(await page.locator('[data-guide-stage="question"]').count()){await answerCurrent();await page.locator('[data-story="guide-next"]').click();await page.waitForFunction(()=>document.querySelector('.story-guide').dataset.guideStage!=='feedback');}
 await stage('section-end');await page.locator('[data-story="guide-next"]').click();await stage('reading');assert.match(await page.locator('.story-progress-label').textContent(),/Page 1 \/ /);assert.equal(await page.locator('.story-chapter[aria-current="page"]').getAttribute('data-number'),String(currentChapter.number));await passage(currentChapter.sections[0].id);
 // A one-section chapter exercises the complete digital guide, including final reflection and persistence.
 await page.locator('[data-story="chapter"][data-number="12"]').click();await stage('idle');await page.locator('[data-story="guide-start"]').click();await page.locator('[data-story="guide-question"]').click();let answers=0;
 while(await page.locator('[data-guide-stage="question"]').count()){await answerCurrent();answers++;await page.locator('[data-story="guide-next"]').click();await page.waitForFunction(()=>document.querySelector('.story-guide').dataset.guideStage!=='feedback');}
 await stage('section-end');await page.locator('[data-story="guide-next"]').click();await stage('question');assert.match(await page.locator('.story-guide-message').textContent(),/exercice d’italien/);
 const reflectionChapter=await page.evaluate(()=>api('/api/story/chapter?book_id=little-prince&number=12')),reflectionIds=reflectionChapter.questions.map(question=>question.id);assert(reflectionIds.includes(await page.locator('.story-question.is-guided').getAttribute('data-question-card')));
 while(await page.locator('[data-guide-stage="question"]').count()){await answerCurrent();answers++;await page.locator('[data-story="guide-next"]').click();await page.waitForFunction(()=>document.querySelector('.story-guide').dataset.guideStage!=='feedback');}
 await stage('finish');assert(reflectionIds.every(id=>help.some(call=>call.question_id===id)),'The guide must ask the current chapter reflection and Italian practice questions');await page.locator('[data-story="guide-next"]').click();await stage('done');assert(answers>=3);assert.equal((await page.evaluate(()=>api('/api/story/chapter?book_id=little-prince&number=12'))).progress.completed,true);
 // Paper guide explains the physical-copy workflow; no narrator call is made for this book.
 const narrationsBefore=narration.length;await page.locator('[data-story="book"][data-book="hitchhikers-guide"]').click();await stage('idle');await page.locator('[data-story="guide-start"]').click();await stage('reading');assert.match(await page.locator('.story-guide-message').textContent(),/livre italien/);assert.equal(await page.locator('[data-story="guide-listen"]').count(),0);await page.locator('[data-story="guide-question"]').click();await stage('question');const paperFirst=await page.locator('.story-question.is-guided').getAttribute('data-question-card');await answerCurrent();await page.locator('[data-story="guide-next"]').click();await stage('question');const paperSecond=await page.locator('.story-question.is-guided').getAttribute('data-question-card');assert.notEqual(paperSecond,paperFirst);
 readFollowup=await page.locator('.story-question.is-guided .story-question-prompt').textContent();
 // A reading breakpoint keeps the next unanswered question, and never treats reading as its answer.
 await page.locator('[data-story="record"]').click();await page.waitForFunction(()=>document.querySelector('[data-story="record"]').classList.contains('story-recording'));await page.waitForTimeout(700);await page.locator('[data-story="record"]').click();await page.locator('[data-result="read:c1-paper"]').waitFor();await stage('question');assert.equal(help.at(-1).action,'read');assert.equal(await page.locator('.story-question.is-guided').getAttribute('data-question-card'),paperSecond);assert.equal(await page.locator('.story-question.is-guided textarea').inputValue(),'');const readQuestion=await page.locator('.story-question.is-guided .story-question-prompt').textContent();assert(speech.some(s=>s.language==='it'&&s.text===readQuestion));assert(!speech.some(s=>s.language==='fr'&&s.text.includes(readQuestion)),'The Italian question must use its own Italian voice segment');
 // Unclear audio never advances the lesson or records a fabricated answer.
 unclearAnswer=true;await page.locator('[data-story="guide-answer"]').click();await page.waitForFunction(()=>document.querySelector('[data-story="record"]').classList.contains('story-recording'));await page.waitForTimeout(700);await page.locator('[data-story="guide-answer"]').click();await page.locator(`[data-result="answer:${paperSecond}"]`).waitFor();await stage('question');assert.equal(await page.locator('.story-question.is-guided textarea').inputValue(),'');assert.equal(await page.locator('[data-story="guide-next"]').count(),0);
 // The guide microphone submits a genuine recorded answer to its current question.
 await page.locator('[data-story="guide-answer"]').click();await page.waitForFunction(()=>document.querySelector('[data-story="record"]').classList.contains('story-recording'));await page.waitForTimeout(700);await page.locator('[data-story="guide-answer"]').click();await stage('feedback');assert.equal(help.at(-1).action,'answer');assert.equal(help.at(-1).question_id,paperSecond);assert(help.at(-1).audio);await page.locator('[data-story="guide-next"]').click();await stage('question');
 // Auto-speak is respected for teacher feedback; replay and deliberate next actions remain voiceable.
 await stopTeacher();await page.evaluate(()=>state.data.settings.auto_speak=false);const quiet=speech.length;await answerCurrent();await page.waitForTimeout(100);assert.equal(speech.length,quiet);await page.locator('[data-story="guide-replay"]').click();await page.waitForFunction(()=>audioPlayer.active);assert(speech.at(-2).text.includes('Votre idée est claire')||speech.at(-1).text.includes('Votre idée est claire'));
 await page.evaluate(()=>state.data.settings.auto_speak=true);await page.locator('[data-story="guide-next"]').click();await stage('question');
 while(await page.locator('[data-guide-stage="question"]').count()){await answerCurrent();await page.locator('[data-story="guide-next"]').click();await page.waitForFunction(()=>document.querySelector('.story-guide').dataset.guideStage!=='feedback');}
 await stage('section-end');await page.locator('[data-story="guide-next"]').click();await stage('question');
 while(await page.locator('[data-guide-stage="question"]').count()){await answerCurrent();await page.locator('[data-story="guide-next"]').click();await page.waitForFunction(()=>document.querySelector('.story-guide').dataset.guideStage!=='feedback');}
 await stage('finish');await page.locator('[data-story="guide-next"]').click();await stage('done');assert.equal(narration.length,narrationsBefore);assert.equal((await page.evaluate(()=>api('/api/story/chapter?book_id=hitchhikers-guide&number=1'))).progress.completed,true);
 // Every prepared paper component has a separate replay, including optional English support.
 await page.locator('[data-field="support"]').selectOption('en');await page.locator('.story-paper-context').evaluate(x=>x.open=true);await page.locator('[data-story="lesson-play"][data-lesson-part="support"]').click();await page.waitForFunction(()=>audioPlayer.active);assert.equal(speech.at(-1).language,'en');
 for(const [width,height]of [[320,740],[390,844],[844,390]]){await page.setViewportSize({width,height});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);}
 await page.setViewportSize({width:390,height:844});
 // Book change invalidates an outstanding introduction request and never starts late audio.
 await page.locator('[data-story="chapter"][data-number="2"]').click();await stage('idle');holdSpeech=true;await page.locator('[data-story="guide-start"]').click();await waitUntil(()=>heldSpeech,'teacher speech request');await page.locator('[data-story="book"][data-book="little-prince"]').click();await stage('idle');await speechReply(heldSpeech);heldSpeech=null;await page.waitForTimeout(100);assert.equal(await page.evaluate(()=>audioPlayer.active),false);
 // A stop while an answer is pending still saves feedback, but never restarts the guide or voice.
 await page.locator('[data-story="chapter"][data-number="2"]').click();await stage('idle');await page.locator('[data-story="guide-start"]').click();await page.evaluate(()=>state.data.settings.auto_speak=false);await page.locator('[data-story="floating-book"]').click();const quietQuestion=speech.length;await page.locator('[data-story="end-questions"]').click();await stage('question');assert.equal(speech.length,quietQuestion);await page.evaluate(()=>state.data.settings.auto_speak=true);const q=page.locator('.story-question.is-guided');await q.locator('textarea').fill('Una risposta da conservare.');holdHelp=true;await q.locator('form button').click();await waitUntil(()=>heldHelp,'teacher help request');await page.locator('[data-story="guide-replay"]').click();await page.locator('[data-field="support"]').selectOption('en');await page.waitForTimeout(100);const replayCount=speech.length;await helpReply(heldHelp);heldHelp=null;await stage('feedback');assert.equal(speech.length,replayCount,'Replay or support changes cancel stale voice but must allow feedback progression');await page.locator('[data-story="guide-next"]').click();await stage('question');await q.locator('textarea').fill('Un’altra risposta da conservare.');holdHelp=true;await q.locator('form button').click();await waitUntil(()=>heldHelp,'teacher help request');await page.locator('[data-story="guide-stop"]').click();await stage('idle');const stoppedCount=speech.length;await helpReply(heldHelp);heldHelp=null;await page.waitForTimeout(150);assert.equal(speech.length,stoppedCount);await stage('idle');assert.equal(await page.evaluate(()=>audioPlayer.active),false);
 await page.locator('[data-story="guide-start"]').click();await page.evaluate(()=>StoryTime.pause());await stage('idle');assert.equal(await page.evaluate(()=>audioPlayer.active),false);
 await page.locator('[data-story="guide-start"]').click();await page.evaluate(async()=>{const p=await api('/api/profiles',{name:'Another reader',base:'en'});await switchProfile(p.id);});await page.locator('.sidebar [data-view="story"]').click();await stage('idle');assert.equal(await page.evaluate(()=>audioPlayer.active),false);
 await page.reload();await page.locator('.sidebar [data-view="story"]').click();await stage('idle');assert.equal(await page.evaluate(()=>audioPlayer.active),false);
 assert.deepEqual(await page.evaluate(()=>window.__overlaps),[]);assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 const report={passed:true,teacherIntroduction:true,gestureRecovery:true,questionWaitsForAnswer:true,feedbackBeforeNextQuestion:true,digitalReflectionAndCompletion:true,paperReadBreakpoint:true,spokenGuidedAnswer:true,unfinishedSectionsRevisited:true,paperReflectionAndCompletion:true,explicitReplay:true,autoSpeakHonored:true,staleAudioCancelled:true,profileAndBookIsolation:true,mobile:true,noAudioOverlap:true,unclearAudioDoesNotAdvance:true,pendingReplayStillAdvances:true,errors};if(process.env.GUIDED_STORY_REPORT){fs.mkdirSync(path.dirname(process.env.GUIDED_STORY_REPORT),{recursive:true});fs.writeFileSync(process.env.GUIDED_STORY_REPORT,JSON.stringify(report,null,2));}console.log(JSON.stringify(report));
 }catch(error){if(browser)for(const context of browser.contexts())for(const p of context.pages())console.error(await p.evaluate(()=>({stage:document.querySelector('.story-guide')?.dataset.guideStage,audios:window.__audios?.map(a=>({time:a.currentTime,duration:a.duration,ended:a.ended,paused:a.paused,src:a.src})),text:document.querySelector('.story-error')?.textContent})).catch(()=>null));console.error(logs.slice(-1500));throw error;}finally{if(heldHelp)await heldHelp.abort().catch(()=>{});if(heldSpeech)await heldSpeech.abort().catch(()=>{});if(browser)await browser.close();if(server){server.kill('SIGTERM');await new Promise(resolve=>{if(server.exitCode!==null)return resolve();server.once('exit',resolve);setTimeout(()=>{if(server.exitCode===null)server.kill('SIGKILL');resolve();},5000).unref();});}fs.rmSync(temp,{recursive:true,force:true});}
})().catch(error=>{console.error(error);process.exit(1);});
