/* Isolated native text-selection integration: real routes/SQLite, deterministic model/audio. */
const assert=require('assert/strict'),fs=require('fs'),os=require('os'),path=require('path'),{spawn}=require('child_process');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fixture=String.raw`
import json,signal,threading
from teacher import engine
from teacher.server import AppServer
engine.model_info=lambda *a,**k:{'capabilities':['audio']}
engine.inventory=lambda:[]
spoken_question='Puoi spiegarmi questa frase?'
def query(endpoint,data=None,**kwargs):
    if endpoint!='/api/chat': return {'models':[]}
    if data['messages'][-1].get('images'):
        assert 'heard_language' in data['format']['properties']
        return {'message':{'content':json.dumps({'heard':spoken_question,'heard_language':'it','pronunciation':''})},'done_reason':'stop'}
    try: selection=json.loads(data['messages'][-1]['content'])
    except (ValueError,TypeError): selection={}
    # The system prompt contains examples in all three languages. Use the actual
    # requested response language, not incidental English words in those examples.
    description=data['format']['properties']['text']['description']
    assert description.startswith(('Plain English prose;', 'Plain French prose;')), description
    text='A helpful explanation.' if description.startswith('Plain English prose;') else 'Une explication utile.'
    if 'only the full translation' in description:
        text='When' if description.startswith('Plain English prose;') else 'Quand'
        if data['messages'][-1]['content']==spoken_question:
            text='Can you explain this sentence?' if description.startswith('Plain English prose;') else 'Peux-tu expliquer cette phrase ?'
    elif isinstance(selection,dict) and selection.get('selected_text'):
        if selection.get('learner_question')==spoken_question: text='Here is the answer to your spoken question.'
        text+=' '+selection['selected_text']
    return {'message':{'content':json.dumps({'text':text})},'done_reason':'stop'}
engine.query=query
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
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'parliamo-selection-stories-'));let server,browser,logs='',heldHelp,holdHelp=false,heldTranslation;
 try{
 server=spawn('python3',['-c',fixture],{cwd:path.resolve(__dirname,'..'),env:{...process.env,PARLIAMO_DATA:temp}});
 const base=await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(Error(logs||'Server startup timed out')),10000);server.stdout.on('data',chunk=>{logs+=chunk;const url=logs.match(/http:\/\/127\.0\.0\.1:\d+/);if(url){clearTimeout(timeout);resolve(url[0]);}});server.stderr.on('data',chunk=>logs+=chunk);server.once('exit',code=>{clearTimeout(timeout);reject(Error('Fixture exited '+code+': '+logs));});});
 const microphone=path.join(temp,'microphone.wav');fs.writeFileSync(microphone,wav(4));
 browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,
  args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+microphone]});
 const page=await browser.newPage({viewport:{width:1280,height:960},permissions:['microphone']});page.setDefaultTimeout(10000);
 const errors=[],external=[],speech=[],help=[];page.on('pageerror',error=>errors.push(error.message));
 await page.addInitScript(()=>{const Native=window.Audio;window.__audios=[];window.__overlaps=[];window.Audio=function(...args){const p=new Native(...args);window.__audios.push(p);p.addEventListener('play',()=>{if(window.__audios.filter(a=>!a.paused&&!a.ended).length>1)window.__overlaps.push('overlap');});return p;};window.Audio.prototype=Native.prototype;});
 const narrator='/story-audio/'+'a'.repeat(64)+'.wav',teacher='/audio/'+'b'.repeat(64)+'.wav';
 await page.route('**/*',route=>{if(new URL(route.request().url()).origin===base)return route.continue();external.push(route.request().url());return route.abort();});
 for(const url of [narrator,teacher])await page.route('**'+url,route=>route.fulfill({contentType:'audio/wav',body:wav(60)}));
 await page.route('**/api/story/speech',route=>route.fulfill({json:{url:narrator,narration:'imported',timing:'aligned',duration:60,words:[{text:'Quando',index:0,start:0,end:60}]}}));
 await page.route('**/api/speech',route=>{speech.push(route.request().postDataJSON());return route.fulfill({json:{url:teacher}});});
 const releaseHelp=async route=>{const response=await route.fetch();await route.fulfill({response});};
 await page.route('**/api/story/help',route=>{help.push(route.request().postDataJSON());if(holdHelp){holdHelp=false;heldHelp=route;return;}return route.continue();});
 const explanationURL='**/api/story/explanation-translation',translated=[],toggleSelector='[data-story="explanation-translate"]';
 const english={text:'A translation of the original explanation.',language:'en'};
 const sendEnglish=route=>route.fulfill({json:{...english,speech_segments:[english]}});
 const translateExplanation=route=>{translated.push(route.request().postDataJSON());return sendEnglish(route);};
 await page.route(explanationURL,translateExplanation);
 const select=async(start,end)=>{const selected=await page.evaluate(({start,end})=>{const passage=document.querySelector('.story-passage'),walk=document.createTreeWalker(passage,NodeFilter.SHOW_TEXT),range=document.createRange();let n,offset=0,started=false;while((n=walk.nextNode())){const next=offset+n.textContent.length;if(!started&&start<next){range.setStart(n,start-offset);started=true;}if(started&&end<=next){range.setEnd(n,end-offset);break;}offset=next;}const selection=getSelection();selection.removeAllRanges();selection.addRange(range);return range.toString().trim();},{start,end});await page.waitForFunction(text=>document.querySelector('.story-selection blockquote')?.textContent===text,selected);return selected;};
 const popup=page.locator('.story-selection');
 const result=async action=>{
  await popup.locator(`[data-selection-action="${action}"] .story-feedback`).first().waitFor();
  assert.equal(await popup.locator('[data-selection-action]:visible').count(),1,'Only the current answer should be visible');
 };
 const anchored=async (target,scroll)=>{
  const geometry=await target.evaluate(async()=>{
   await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
   const panels=document.querySelectorAll('.story-selection'),panel=panels[0];
   const word=CSS.highlights?.get('story-selection')?.values().next().value||document.querySelector('.story-word');
   return {count:panels.length,toolbars:document.querySelectorAll('.story-selection-toolbar').length,
    hasToolbar:!!panel?.querySelector('.story-selection-toolbar'),scroll:scrollY,width:innerWidth,height:innerHeight,
    box:panel?.getBoundingClientRect().toJSON(),word:word.getBoundingClientRect().toJSON()};
  });
  const {count,toolbars,hasToolbar,box,word,width,height}=geometry;
  assert(count===1&&toolbars===1&&hasToolbar,'Selection must have exactly one popup with its own actions');
  assert(Math.abs(geometry.scroll-scroll)<=2,'Selection must not move the page: '+JSON.stringify(geometry));
  assert(box.width>0&&box.height>0&&box.left>=0&&box.right<=width+1&&box.top>=0&&box.bottom<=height+1,'Selection must fit in the viewport: '+JSON.stringify(geometry));
  assert(Math.min(Math.abs(box.top-word.bottom),Math.abs(word.top-box.bottom))<100,'Selection must stay near the highlighted word: '+JSON.stringify(geometry));
 };
 const listen=async (button,language,text)=>{
  const start=speech.length;
  await button.click();
  await waitUntil(()=>speech.length>start,'playback of '+language+' selection');
  await page.waitForFunction(({language,text})=>audioPlayer.phase==='playing'&&audioPlayer.segment?.language===language&&audioPlayer.segment.text===text,{language,text});
  assert.deepEqual(speech.slice(start).map(({language,text})=>({language,text})),[{language,text}]);
 };
 await page.goto(base);await page.waitForFunction(()=>state.data);await page.evaluate(async()=>{await api('/api/settings',{auto_speak:true,auto_translate:true});await refresh();});await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();assert.equal(await page.locator('.story-selection').count(),0);
 const fullText=await page.locator('.story-passage').textContent();await page.locator('[data-story="floating-toggle"]').click();await page.waitForFunction(()=>document.querySelector('.story-word.is-current'));
 // A genuine mouse selection shows adjacent controls without replacing the passage or its range.
 await page.evaluate(()=>window.__passage=document.querySelector('.story-passage'));await page.locator('.story-word').first().dblclick();await page.locator('.story-selection').waitFor();const word=await page.locator('.story-selection blockquote').textContent();assert.equal(word,await page.locator('.story-word').first().textContent());assert(await page.evaluate(()=>window.__passage===document.querySelector('.story-passage')));
 const selectedScroll=await page.evaluate(()=>scrollY);
 await anchored(page,selectedScroll);
 const helpBefore=help.length;
 await listen(popup.locator('[data-story="selection-toolbar-listen"]'),'it',word);
 assert.equal(help.length,helpBefore,'Hearing the original must not call the teacher model');
 const paused=await page.evaluate(()=>window.__audios.find(a=>a.src.includes('/story-audio/')).currentTime);
 assert(await page.evaluate(()=>window.__audios.find(a=>a.src.includes('/story-audio/')).paused));
 await anchored(page,selectedScroll);
 for(const [language,translation] of [['fr','Quand'],['en','When']]){
  await listen(popup.locator(`[data-story="selection-toolbar-translate"][data-language="${language}"]`),language,translation);
  await result('translate');
  const reply=popup.locator('[data-selection-action="translate"]');
  assert.equal(await reply.locator(toggleSelector).count(),0);
  assert.equal(await reply.locator(`p[lang="${language}"]`).textContent(),translation);
  assert.equal(help.at(-1).selected_text,word);assert.equal(help.at(-1).action,'translate');
  assert.equal(help.at(-1).language,language);assert.equal(help.at(-1).text,undefined);
  assert.equal(await page.evaluate(()=>getSelection().toString()),word);
  await anchored(page,selectedScroll);
  const calls=help.length;
  await listen(reply.locator('[data-story="feedback-play"]'),language,translation);
  assert.equal(help.length,calls,'Replaying the translation must reuse the answer');
  await anchored(page,selectedScroll);
 }
 const beforeSwitch=help.length;
 await listen(popup.locator('[data-story="selection-toolbar-translate"][data-language="fr"]'),'fr','Quand');
 assert.equal(help.length,beforeSwitch,'Switching back to French should reuse the translation');
 assert.equal(await page.locator('[data-field="support"]').inputValue(),'fr');
 assert.equal(await page.locator('.story-help-buttons').isVisible(),false);
 // Translating an existing explanation keeps the original available, even after an error.
 await popup.locator('[data-story="selection-toolbar-explain"]').click();
 await result('explain');
 const explanation=popup.locator('[data-selection-action="explain"]');
 const toggle=explanation.locator(toggleSelector),original=await explanation.locator('p[lang="fr"]').textContent();
 const helpAfterExplanation=help.length;
 await page.route(explanationURL,route=>route.fulfill({status:400,json:{error:'Translation unavailable'}}),{times:1});
 await Promise.all([page.waitForResponse(explanationURL),toggle.click()]);
 await explanation.locator('.story-explanation-error[role="alert"]').waitFor();
 await explanation.locator(toggleSelector+':enabled').waitFor();
 assert.equal(await explanation.locator('p[lang="fr"]').textContent(),original);
 await toggle.click();
 await explanation.locator('p[lang="en"]').waitFor();
 assert.equal(await explanation.locator('.story-explanation-error').count(),0);
 assert.deepEqual(translated,[{text:original,language:'en',speech_segments:[{text:original,language:'fr'}]}]);
 assert.equal(await explanation.locator('p[lang="en"]').textContent(),english.text);
 assert.equal(await explanation.locator('p[lang="fr"]:visible').count(),0);
 await listen(explanation.locator('[data-story="feedback-play"]'),'en',english.text);
 await toggle.click();
 assert.equal(await explanation.locator('p[lang="fr"]').textContent(),original);
 await listen(explanation.locator('[data-story="feedback-play"]'),'fr',original);
 await toggle.click();
 await explanation.locator('p[lang="en"]').waitFor();
 assert.equal(translated.length,1,'Switching languages should reuse the same translation');
 assert.equal(help.length,helpAfterExplanation,'Translating the answer must not ask for a new explanation');
 await listen(explanation.locator('[data-story="feedback-play"]'),'en',english.text);
 assert.equal(await page.locator('[data-field="support"]').inputValue(),'fr');
 assert.equal(await page.evaluate(()=>getSelection().toString()),word);
 await anchored(page,selectedScroll);
 await page.locator('[data-story="floating-book"]').click();await page.waitForFunction(()=>window.__audios.some(a=>a.src.includes('/story-audio/')&&!a.paused));assert.equal(await page.evaluate(()=>audioPlayer.active),false);assert(await page.evaluate(t=>window.__audios.find(a=>a.src.includes('/story-audio/')).currentTime>=t,paused));
 // Native keyboard extension updates the pinned selection; complete sentences and cross-word ranges work too.
 await page.evaluate(()=>getSelection().modify('extend','forward','word'));await page.waitForFunction(word=>document.querySelector('.story-selection blockquote')?.textContent!==word,word);
 const sentence=await select(0,fullText.indexOf('.')+1);await page.locator('[data-field="support"]').selectOption('en');assert.equal(await page.locator('.story-selection blockquote').textContent(),sentence);await page.locator('[data-story="selection-toolbar-explain"]').click();await result('explain');assert.equal(help.at(-1).selected_text,sentence);assert.equal(help.at(-1).language,'en');assert.equal(help.at(-1).action,'explain');assert.match(await page.locator('[data-selection-action="explain"]').textContent(),/A helpful explanation/);
 // A custom question stays tied to the exact quote, even while its draft is edited during a slow response.
 await page.locator('[data-story="selection-toolbar-ask"]').click();const question='Perché il narratore usa questa espressione?';await page.locator('#story-selection-question').fill(question);holdHelp=true;await popup.locator('[data-story-form="selection"] button:not([type="button"])').click();await waitUntil(()=>heldHelp,'pending teacher request');assert.equal(help.at(-1).text,question);assert.equal(help.at(-1).selected_text,sentence);
 const draft='Un’altra domanda da conservare.';await page.locator('#story-selection-question').fill(draft);await page.locator('#story-selection-question').focus();await page.locator('#story-selection-question').evaluate(x=>x.setSelectionRange(3,8));await releaseHelp(heldHelp);heldHelp=null;await result('ask');assert.equal(await page.locator('#story-selection-question').inputValue(),draft);assert.equal(await page.evaluate(()=>document.activeElement.id),'story-selection-question');assert.deepEqual(await page.locator('#story-selection-question').evaluate(x=>[x.selectionStart,x.selectionEnd]),[3,8]);assert.match(await page.locator('[data-selection-action="ask"]').textContent(),/Perché il narratore/);assert.equal(await page.locator('.story-selection blockquote').textContent(),sentence);
 const chapter=await page.evaluate(()=>api('/api/story/chapter?book_id=little-prince&number=1'));assert(chapter.history.some(item=>item.role==='user'&&item.content.includes(sentence)&&item.content.includes(question)));
 // The same popup accepts a spoken question about the selected words.
 const record=popup.locator('[data-story="selection-record"]');
 await record.click();
 await record.and(page.locator('.story-recording:enabled')).waitFor();
 await page.waitForTimeout(800); // Supply more than the minimum duration of voiced PCM.
 await record.click();
 const spoken='Puoi spiegarmi questa frase?';
 await popup.getByText('Here is the answer to your spoken question.',{exact:false}).waitFor();
 assert.equal(help.at(-1).action,'explain');assert.equal(help.at(-1).selected_text,sentence);
 assert.equal(help.at(-1).language,'en');assert.equal(help.at(-1).teacher_context,undefined);
 assert.equal(Buffer.from(help.at(-1).audio,'base64').toString('ascii',0,4),'RIFF');
 assert.equal(await popup.locator('blockquote').textContent(),sentence);
 await result('ask');
 const voiceReply=popup.locator('[data-selection-action="ask"]');
 assert.equal(await page.locator('#story-selection-question').inputValue(),draft,'A recording must preserve a separate draft');
 assert.equal(await voiceReply.locator('.story-heard>p').first().textContent(),spoken);
 assert.equal(await voiceReply.locator('[data-field="transcript-language"]').inputValue(),'it');
 const beforeReplay=help.length;
 await listen(voiceReply.locator('[data-story="transcript-play"]'),'it',spoken);
 // A second tap after an autoplay block must play the prepared file immediately.
 await page.evaluate(()=>{
  const player=audioPlayer.element;
  player.play=()=>{delete player.play;return Promise.reject(new DOMException('Gesture required','NotAllowedError'));};
 });
 const hear=voiceReply.locator('[data-story="transcript-play"]');
 await hear.click();
 await page.waitForFunction(()=>audioPlayer.phase==='blocked');
 const prepared=speech.length;
 await hear.click();
 await page.waitForFunction(()=>audioPlayer.phase==='playing');
 assert.equal(speech.length,prepared);
 assert.equal(help.length,beforeReplay,'Hearing the transcript must not ask another question');
 for(const [language,translation] of [['fr','Peux-tu expliquer cette phrase ?'],['en','Can you explain this sentence?']]){
  await listen(voiceReply.locator(`[data-story="transcript-translate"][data-language="${language}"]`),language,translation);
  assert.equal(help.at(-1).transcript,spoken);assert.equal(help.at(-1).selected_text,undefined);
  assert.equal(await voiceReply.locator(`.story-heard .story-feedback p[lang="${language}"]`).textContent(),translation);
 }
 const afterVoice=await page.evaluate(()=>api('/api/story/chapter?book_id=little-prince&number=1'));
 assert(afterVoice.history.some(item=>item.role==='user'&&item.content.includes(sentence)&&item.content.includes(spoken)));
 // With no pending draft the transcript becomes an editable question.
 const input=popup.locator('#story-selection-question');
 await input.fill('');
 await record.click();
 await record.and(page.locator('.story-recording:enabled')).waitFor();
 await page.waitForTimeout(800);
 await record.click();
 await page.waitForFunction(spoken=>document.querySelector('#story-selection-question')?.value===spoken,spoken);
 const corrected='Puoi spiegarmi questa parola?';
 await input.fill(corrected);
 await popup.locator('button[type="submit"]').click();
 await result('ask');
 assert.equal(help.at(-1).text,corrected);
 assert.equal(help.at(-1).selected_text,sentence);
 assert.equal(help.at(-1).audio,undefined);
 // Replacing a selection while a reply is pending suppresses stale voice and keeps the new quote visible.
 await popup.locator('[data-story="selection-clear"]').click();await select(0,word.length);holdHelp=true;await page.locator('[data-story="selection-toolbar-explain"]').click();await waitUntil(()=>heldHelp,'pending teacher request');const nextStart=fullText.indexOf(' ')+1,nextEnd=fullText.indexOf(' ',nextStart);const nextWord=await select(nextStart,nextEnd);const before=speech.length;await releaseHelp(heldHelp);heldHelp=null;await page.waitForTimeout(200);assert.equal(speech.length,before);assert.equal(await page.locator('.story-selection blockquote').textContent(),nextWord);assert.equal(await page.locator('.story-selection-result').count(),0);
 // A late English translation cannot replace the next selected word or start playback.
 await page.locator('[data-field="support"]').selectOption('fr');
 await popup.locator('[data-story="selection-toolbar-explain"]').click();
 await result('explain');
 await page.route(explanationURL,route=>{heldTranslation=route;},{times:1});
 await toggle.click();
 await waitUntil(()=>heldTranslation,'pending explanation translation');
 await select(0,word.length);
 const afterReplace=speech.length;
 await sendEnglish(heldTranslation);heldTranslation=null;
 await page.waitForTimeout(200);
 assert.equal(await popup.locator('blockquote').textContent(),word);
 assert.equal(await popup.locator('.story-selection-result').count(),0);
 assert.equal(speech.length,afterReplace);
 // Outside or cross-boundary text is never treated as a passage selection. Whole-passage controls still work.
 await page.evaluate(()=>{const r=document.createRange();r.selectNodeContents(document.querySelector('.story-header h1'));getSelection().removeAllRanges();getSelection().addRange(r);});await page.waitForFunction(()=>!document.querySelector('.story-selection'));await page.locator('[data-story="translate"][data-language="fr"]').click();await page.locator('.story-reader>[data-verbatim].story-feedback').waitFor();assert.equal(help.at(-1).selected_text,undefined);assert.equal(help.at(-1).text,undefined);
 await select(0,word.length);await page.evaluate(()=>{const r=document.createRange();r.setStart(document.querySelector('.story-word').firstChild,0);r.setEndAfter(document.querySelector('.story-audio-status'));getSelection().removeAllRanges();getSelection().addRange(r);});await page.waitForFunction(()=>!document.querySelector('.story-selection'));
 // Failures and dismissal also stay local to the highlighted word.
 await page.locator('.story-word').first().evaluate(word=>word.scrollIntoView({block:'center',behavior:'instant'}));
 await select(0,word.length);
 const atFailure=await page.evaluate(()=>scrollY);
 await page.route('**/api/story/help',route=>route.fulfill({status:400,json:{error:'Teacher unavailable'}}),{times:1});
 await popup.locator('[data-story="selection-toolbar-explain"]').click();
 await popup.locator('[role="alert"]').waitFor();
 assert.equal(await popup.locator('.story-selection-result').count(),0,'A failed request must not show a stale answer');
 await anchored(page,atFailure);
 await page.keyboard.press('Escape');
 await popup.waitFor({state:'hidden'});
 await select(0,word.length);
 await popup.locator('[data-story="selection-toolbar-ask"]').click();
 await record.click();
 await record.and(page.locator('.story-recording:enabled')).waitFor();
 const beforeDismiss=help.length;
 await popup.locator('[data-story="selection-clear"]').click();
 await popup.waitFor({state:'hidden'});
 assert.equal(help.length,beforeDismiss);
 assert.equal(await page.locator('[data-story="floating-record"].story-recording').count(),0);
 assert(await page.locator('[data-story="translate"][data-language="fr"]').isEnabled());
 // Leaving a section/book/profile removes both controls and the persistent highlight.
 await select(0,word.length);await page.locator('[data-story="page-next"]').click();await page.waitForFunction(()=>document.querySelector('[data-nav-location="floating"]')?.getAttribute('aria-busy')==='false'&&document.querySelector('.story-passage')?.dataset.sectionId==='c1-s2');assert.equal(await page.locator('.story-selection').count(),0);assert(await page.evaluate(()=>!CSS.highlights?.has('story-selection')));await page.locator('[data-story="page-previous"]').click();await page.waitForFunction(()=>document.querySelector('[data-nav-location="floating"]')?.getAttribute('aria-busy')==='false'&&document.querySelector('.story-passage')?.dataset.sectionId==='c1-s1');await select(0,word.length);await page.locator('[data-story="book"][data-book="hitchhikers-guide"]').click();await page.locator('.story-paper-reader').waitFor();assert.equal(await page.locator('.story-selection-slot').count(),0);await page.locator('[data-story="book"][data-book="little-prince"]').click();await page.locator('.story-passage').waitFor();assert.equal(await page.locator('.story-selection').count(),0);
 // Phone touch controls keep a native selected range pinned through a tap and asynchronous response.
 const phone=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});phone.on('pageerror',error=>errors.push(error.message));await phone.route('**/api/speech',route=>route.fulfill({json:{url:teacher}}));await phone.route('**'+teacher,route=>route.fulfill({contentType:'audio/wav',body:wav(2)}));await phone.goto(base);await phone.waitForFunction(()=>state.data);await phone.locator('.sidebar [data-view="story"]').click();await phone.locator('.story-passage').waitFor();await phone.locator('.story-word').first().evaluate(word=>word.scrollIntoView({block:'center',behavior:'instant'}));const touchWord=await phone.evaluate(()=>{const r=document.createRange();r.selectNodeContents(document.querySelector('.story-word'));getSelection().removeAllRanges();getSelection().addRange(r);return r.toString();});await phone.locator('.story-selection-toolbar:not([hidden])').waitFor();
 const phoneScroll=await phone.evaluate(()=>scrollY);
 await phone.route(explanationURL,translateExplanation);
 await anchored(phone,phoneScroll);
 for(const [language,translation] of [['fr','Quand'],['en','When']]){
  await phone.locator(`[data-story="selection-toolbar-translate"][data-language="${language}"]`).tap();
  const reply=phone.locator('.story-selection [data-selection-action="translate"]');
  await reply.locator(`p[lang="${language}"]`).waitFor();
  assert.equal(await reply.locator(`p[lang="${language}"]`).textContent(),translation);
  await anchored(phone,phoneScroll);
  await reply.locator('[data-story="feedback-play"]').tap();
  await anchored(phone,phoneScroll);
 }
 await phone.locator('[data-story="selection-toolbar-explain"]').tap();
 await phone.locator('.story-selection [data-selection-action="explain"] .story-feedback').waitFor();
 assert.equal(await phone.locator('.story-selection blockquote').textContent(),touchWord);
 const phoneExplanation=phone.locator('.story-selection [data-selection-action="explain"]');
 const touchOriginal=await phoneExplanation.locator('p[lang="fr"]').textContent();
 await phoneExplanation.locator(toggleSelector).tap();
 assert.equal(await phoneExplanation.locator('p[lang="en"]').textContent(),english.text);
 await anchored(phone,phoneScroll);
 await phoneExplanation.locator(toggleSelector).tap();
 assert.equal(await phoneExplanation.locator('p[lang="fr"]').textContent(),touchOriginal);
 assert.equal(await phone.locator('[data-field="support"]').inputValue(),'fr');
 await anchored(phone,phoneScroll);
 await phone.locator('[data-story="selection-toolbar-ask"]').tap();
 await phone.locator('#story-selection-question').fill('Come si usa?');
 await phone.setViewportSize({width:390,height:405});
 await phone.waitForFunction(()=>{
  const field=document.querySelector('#story-selection-question'),box=field.closest('.story-selection').getBoundingClientRect();
  const rect=field.getBoundingClientRect();
  return rect.top>=box.top&&rect.bottom<=box.bottom&&rect.bottom<=innerHeight;
 });
 await phone.locator('.story-selection button[type="submit"]').tap();
 await phone.locator('.story-selection [data-selection-action="ask"] .story-feedback').waitFor();
 const phoneAnswer=phone.locator('.story-selection [data-selection-action="ask"]');
 const answerText=await phoneAnswer.locator('.story-feedback p[lang="fr"]').textContent();
 const translationCount=translated.length;
 await phoneAnswer.locator(toggleSelector).tap();
 assert.equal(await phoneAnswer.locator('.story-feedback p[lang="en"]').textContent(),english.text);
 assert.equal(translated.length,translationCount+1);
 assert.equal(translated.at(-1).text,answerText);
 assert.match(await phoneAnswer.textContent(),/Come si usa\?/);
 assert.equal(await phone.locator('.story-selection blockquote').textContent(),touchWord);
 for(const [width,height]of [[320,740],[390,844],[844,390]]){await phone.setViewportSize({width,height});assert.equal(await phone.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);}await phone.close();
 await select(0,word.length);await page.evaluate(async()=>{const p=await api('/api/profiles',{name:'Another reader',base:'en'});await switchProfile(p.id);});await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();assert.equal(await page.locator('.story-selection').count(),0);await select(0,word.length);await page.locator('[data-story="selection-clear"]').click();assert.equal(await page.locator('.story-selection').count(),0);assert.equal(await page.evaluate(()=>getSelection().toString()),'');
 assert.deepEqual(await page.evaluate(()=>window.__overlaps),[]);assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 const report={passed:true,realBackend:true,mouseSelection:true,keyboardExtension:true,sentenceSelection:true,customQuestionContext:true,spokenSelectionQuestion:true,originalTranscriptReplay:true,italianSelectionSample:true,singleAnchoredPopup:true,translationReplay:true,explanationTranslation:true,frAndEn:true,nativeSelectionSurvivesRedraw:true,draftFocusPreserved:true,staleReplySilent:true,exactNarratorResume:true,outsideSelectionRejected:true,scopeIsolation:true,mobileTouch:true,nearbyToolbarInViewport:true,mobileLayouts:true,noAudioOverlap:true,errors};if(process.env.STORY_SELECTION_REPORT){fs.mkdirSync(path.dirname(process.env.STORY_SELECTION_REPORT),{recursive:true});fs.writeFileSync(process.env.STORY_SELECTION_REPORT,JSON.stringify(report,null,2));}console.log(JSON.stringify(report));
 }catch(error){if(browser)for(const context of browser.contexts())for(const p of context.pages())console.error(await p.evaluate(()=>({selected:document.querySelector('.story-selection')?.textContent,error:document.querySelector('.story-error')?.textContent,selection:getSelection().toString()})).catch(()=>null));console.error(logs.slice(-1500));throw error;}finally{if(heldTranslation)await heldTranslation.abort().catch(()=>{});if(heldHelp)await heldHelp.abort().catch(()=>{});if(browser)await browser.close();if(server){server.kill('SIGTERM');await new Promise(resolve=>{if(server.exitCode!==null)return resolve();server.once('exit',resolve);setTimeout(()=>{if(server.exitCode===null)server.kill('SIGKILL');resolve();},5000).unref();});}fs.rmSync(temp,{recursive:true,force:true});}
})().catch(error=>{console.error(error);process.exit(1);});
