/* Reader/teacher integration: real local routes, deterministic help/audio, fake microphone. */
const assert=require('assert/strict'),fs=require('fs'),os=require('os'),path=require('path');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const base=process.env.STORY_TEST_URL||'http://127.0.0.1:8768';
async function waitUntil(check){const deadline=Date.now()+10000;while(!check()){if(Date.now()>deadline)throw Error('Timed out waiting for intercepted response.');await new Promise(r=>setTimeout(r,20));}}
const narratorUrl='/story-audio/'+'a'.repeat(64)+'.wav',teacherUrl='/audio/'+'b'.repeat(64)+'.wav';
function wav(seconds){const pcm=Buffer.alloc(44+16000*seconds*2);pcm.write('RIFF');pcm.writeUInt32LE(pcm.length-8,4);pcm.write('WAVEfmt ',8);pcm.writeUInt32LE(16,16);pcm.writeUInt16LE(1,20);pcm.writeUInt16LE(1,22);pcm.writeUInt32LE(16000,24);pcm.writeUInt32LE(32000,28);pcm.writeUInt16LE(2,32);pcm.writeUInt16LE(16,34);pcm.write('data',36);pcm.writeUInt32LE(pcm.length-44,40);for(let i=0;i<16000*seconds;i++)pcm.writeInt16LE(Math.round(6000*Math.sin(i*2*Math.PI*440/16000)),44+i*2);return pcm;}
const microphoneFile=path.join(os.tmpdir(),'parliamo-story-pause-mic.wav'),pcm=wav(60);fs.writeFileSync(microphoneFile,wav(3));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+microphoneFile]});
 try{
 const page=await browser.newPage({viewport:{width:1440,height:1000},permissions:['microphone']});
 const errors=[],external=[],helpCalls=[],speechCalls=[],narrationCalls=[];
 let holdHelp=false,heldHelp=null,holdSpeech=false,heldSpeech=null;
 page.on('pageerror',err=>errors.push(err.message));
 await page.addInitScript(()=>{const NativeAudio=window.Audio;window.__narrators=[];window.Audio=function(...args){const audio=new NativeAudio(...args);if(String(args[0]).startsWith('/story-audio/'))window.__narrators.push(audio);return audio;};window.Audio.prototype=NativeAudio.prototype;});
 await page.route('**/*',route=>{if(new URL(route.request().url()).origin===base)return route.continue();external.push(route.request().url());return route.abort();});
 await page.route('**/api/story/chapter?*',async route=>{const response=await route.fetch(),chapter=await response.json();chapter.source={...chapter.source,narrator:'Narratore di prova',transcript_kind:'automatic'};await route.fulfill({json:chapter});});
 const serveWav=route=>{const range=/^bytes=(\d+)-(\d*)$/.exec(route.request().headers().range||'');if(!range)return route.fulfill({contentType:'audio/wav',headers:{'Accept-Ranges':'bytes'},body:pcm});const start=Number(range[1]),end=range[2]?Math.min(Number(range[2]),pcm.length-1):pcm.length-1;return route.fulfill({status:206,contentType:'audio/wav',headers:{'Accept-Ranges':'bytes','Content-Range':`bytes ${start}-${end}/${pcm.length}`},body:pcm.subarray(start,end+1)});};
 await page.route('**'+narratorUrl,serveWav);
 await page.route('**'+teacherUrl,serveWav);
 const helpResponse=route=>route.fulfill({json:{text:'Voici le sens du mot, avec un exemple italien.',language:route.request().postDataJSON().language,heard:route.request().postDataJSON().audio?'Come si pronuncia questa parola?':'',feedback_kind:'text'}});
 await page.route('**/api/story/help',async route=>{helpCalls.push(route.request().postDataJSON());if(holdHelp){holdHelp=false;heldHelp=route;return;}await helpResponse(route);});
 await page.route('**/api/speech',async route=>{speechCalls.push(route.request().postDataJSON());if(holdSpeech){holdSpeech=false;heldSpeech=route;return;}await route.fulfill({json:{url:teacherUrl}});});
 await page.route('**/api/story/speech',async route=>{narrationCalls.push(route.request().postDataJSON());await route.fulfill({json:{url:narratorUrl,narration:'imported',timing:'aligned',duration:60,words:[{text:'Quando',index:0,start:0,end:30}]}});});
 await page.goto(base);await page.waitForFunction(()=>state.data);
 await page.evaluate(async()=>{const p=await api('/api/profiles',{name:'Reader pause '+Date.now(),base:'fr'});await switchProfile(p.id);await api('/api/settings',{auto_speak:true,auto_translate:true});await refresh();});
 await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();
 assert.match(await page.locator('.story-voice-roles').textContent(),/Narratore di prova/);
 assert.match(await page.locator('.story-transcript-note').textContent(),/Transcription automatique/);
 const narrator=()=>page.evaluate(()=>{const p=window.__narrators.at(-1);return {count:window.__narrators.length,time:p.currentTime,paused:p.paused,src:p.getAttribute('src')};});
 const teacherPlaying=()=>page.waitForFunction(()=>audioPlayer.active&&!audioPlayer.element.paused);
 const resume=async()=>{const action=await page.evaluate(()=>audioPlayer.active)?'floating-book':'floating-toggle';await page.locator(`[data-story="${action}"]`).click();await page.waitForFunction(()=>!window.__narrators.at(-1).paused);assert.equal(await page.evaluate(()=>audioPlayer.active),false);assert.equal(await page.evaluate(()=>audioPlayer.element.paused),true);};
 const samePosition=async position=>{const p=await narrator();assert.equal(p.time,position);assert.equal(p.paused,true);assert.equal(p.count,1);assert.equal(p.src,narratorUrl);};
 await page.locator('[data-story="floating-toggle"]').click();await page.waitForFunction(()=>window.__narrators.length&&!window.__narrators[0].paused&&window.__narrators[0].readyState>=2);
 await page.evaluate(()=>{window.__narrators[0].currentTime=7.25;});await page.waitForFunction(()=>window.__narrators[0].currentTime>=7.25);
 await page.locator('[data-story="floating-ask"]').click();const typedPosition=(await narrator()).time;assert.equal(speechCalls.length,0);assert(typedPosition>=7.25&&typedPosition<12,`Pause position: ${typedPosition}`);
 await page.locator('#story-floating-question').fill('Che cosa significa questa parola?');await page.locator('[data-story-form="floating-ask"] button').click();await teacherPlaying();
 await samePosition(typedPosition);assert.equal(helpCalls.at(-1).action,'explain');assert.equal(helpCalls.at(-1).language,'fr');assert.equal(speechCalls.at(-1).teacher,await page.evaluate(()=>state.data.settings.teacher));
 await resume();assert.equal(narrationCalls.length,1);
 // The microphone pauses the narrator too; the teacher can answer without losing the position.
 await page.locator('[data-story="floating-record"]').click();await page.waitForFunction(()=>document.querySelector('[data-story="record"]').classList.contains('story-recording'));
 const spokenPosition=(await narrator()).time;await page.waitForTimeout(1000);await samePosition(spokenPosition);
 await page.locator('[data-story="floating-record"]').click();await teacherPlaying();await samePosition(spokenPosition);assert(helpCalls.at(-1).audio);assert.equal(helpCalls.at(-1).action,'explain');
 // Translation of a selected word also preserves the narrator and speaks with the teacher.
 await resume();await page.evaluate(()=>{const range=document.createRange();range.selectNodeContents(document.querySelector('.story-word'));const selected=getSelection();selected.removeAllRanges();selected.addRange(range);});
 await page.locator('[data-story="selection-toolbar-translate"][data-language="fr"]').click();const translatedPosition=(await narrator()).time;await teacherPlaying();await samePosition(translatedPosition);assert.equal(helpCalls.at(-1).selected_text,'Quando');assert.equal(helpCalls.at(-1).action,'translate');
 await page.locator('[data-field="support"]').selectOption('en');
 await page.locator('[data-result="ask:c1-s1"]').click();await teacherPlaying();await samePosition(translatedPosition);
 // A response arriving after Resume must stay as text and must not interrupt the narrator.
 holdHelp=true;await page.locator('#story-floating-question').fill('Why is this expression used?');await page.locator('[data-story-form="floating-ask"] button').click();
 await page.waitForFunction(()=>document.querySelector('[data-story-form="floating-ask"] button').disabled);await waitUntil(()=>heldHelp);
 const speechBefore=speechCalls.length;await resume();await helpResponse(heldHelp);heldHelp=null;
 await page.waitForFunction(()=>!document.querySelector('[data-story-form="floating-ask"] button').disabled);assert.equal(speechCalls.length,speechBefore);assert.equal((await narrator()).paused,false);assert.equal(helpCalls.at(-1).language,'en');
 // A pending teacher WAV must likewise never start after narration resumes.
 holdSpeech=true;await page.locator('[data-result="ask:c1-s1"]').click();await waitUntil(()=>heldSpeech);
 const pendingPosition=(await narrator()).time;await resume();await heldSpeech.fulfill({json:{url:teacherUrl}});heldSpeech=null;await page.waitForTimeout(150);
 assert.equal(await page.evaluate(()=>audioPlayer.active),false);assert.equal((await narrator()).paused,false);assert((await narrator()).time>=pendingPosition);assert.equal(narrationCalls.length,1);
 // At a natural end the learner can choose whether to hear the first question.
 await page.keyboard.press('Escape');
 await page.locator('[data-story="floating-ask"]').click();
 await page.locator('#story-floating-question').waitFor({state:'hidden'});
 await resume();
 const beforeEnd=speechCalls.length;
 await page.evaluate(()=>{window.__narrators[0].currentTime=59.8;});await page.waitForFunction(()=>window.__narrators[0].ended);
 await page.locator('[data-story="end-questions"]').waitFor();
 assert.equal(await page.locator('.story-question:visible').count(),0);
 assert(!speechCalls.slice(beforeEnd).some(call=>call.language==='it'),'Do not read an Italian exercise before the learner opts in');
 await page.locator('[data-story="end-questions"]').click();await teacherPlaying();
 assert.equal(speechCalls.at(-1).language,'it');assert.equal(speechCalls.at(-1).text,await page.locator('.story-question-prompt').first().textContent());assert.equal(speechCalls.at(-1).teacher,await page.evaluate(()=>state.data.settings.teacher));
 const endedPosition=(await narrator()).time;await page.locator('[data-story="question-play"]').first().click();await teacherPlaying();await samePosition(endedPosition);
 // With automatic speech disabled, the reader ends quietly; the question can still be played explicitly.
 await page.evaluate(()=>{state.data.settings.auto_speak=false;});await page.locator('[data-story="repeat"]').click();await page.waitForFunction(()=>!window.__narrators[0].paused);const beforeQuietEnd=speechCalls.length;
 await page.evaluate(()=>{window.__narrators[0].currentTime=59.8;});await page.waitForFunction(()=>window.__narrators[0].ended);await page.waitForTimeout(100);assert.equal(speechCalls.length,beforeQuietEnd);assert.equal(await page.evaluate(()=>audioPlayer.active),false);await page.evaluate(()=>{state.data.settings.auto_speak=true;});
 // A voice change cancels a stale answer; switching sections really does reset the reader.
 await page.locator('[data-story="floating-ask"]').click();
 holdHelp=true;await page.locator('#story-floating-question').fill('One more question');await page.locator('[data-story-form="floating-ask"] button').click();await waitUntil(()=>heldHelp);
 const beforeVoiceChange=speechCalls.length;await page.locator('[data-field="voice"]').selectOption('teacher');await helpResponse(heldHelp);heldHelp=null;await page.waitForFunction(()=>!document.querySelector('[data-story-form="floating-ask"] button').disabled);assert.equal(speechCalls.length,beforeVoiceChange);assert.equal((await narrator()).src,null);
 await page.locator('[data-story="floating-toggle"]').click();await page.waitForFunction(()=>window.__narrators.length===2&&!window.__narrators[1].paused);await page.locator('[data-story="page-next"]').click();assert.equal((await narrator()).src,null);
 await page.locator('[data-story="chapter"][data-number="12"]').click();await page.locator('.story-chapter-finish').waitFor();await page.locator('[data-story="questions-toggle"][data-scope="chapter"]').click();await page.locator('.story-chapter-finish [data-story="question-play"]').first().click();await teacherPlaying();assert.equal(speechCalls.at(-1).text,await page.locator('.story-chapter-finish .story-question-prompt').first().textContent());assert.equal(speechCalls.at(-1).language,'it');
 await page.setViewportSize({width:360,height:800});await page.locator('[data-story="floating-ask"]').click();assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 console.log(JSON.stringify({passed:true,typedAndSpokenQuestions:true,preservedNarratorPosition:true,teacherVoiceSeparate:true,lateResponsesDoNotInterrupt:true,optionalEndTeacherQuestion:true,autoplayPreferenceHonored:true,sourceDisclosure:true,externalRequests:external.length,errors}));
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
