/* Isolated native text-selection integration: real routes/SQLite, deterministic model/audio. */
const assert=require('assert/strict'),fs=require('fs'),os=require('os'),path=require('path'),{spawn}=require('child_process');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fixture=String.raw`
import json,signal,threading
from teacher import engine
from teacher.server import AppServer
engine.model_info=lambda *a,**k:{'capabilities':[]}
engine.inventory=lambda:[]
def query(endpoint,data=None,**kwargs):
    if endpoint!='/api/chat': return {'models':[]}
    try: selection=json.loads(data['messages'][-1]['content'])
    except (ValueError,TypeError): selection={}
    # The system prompt contains examples in all three languages. Use the actual
    # requested response language, not incidental English words in those examples.
    description=data['format']['properties']['text']['description']
    assert description.startswith(('Plain English prose;', 'Plain French prose;')), description
    text='A helpful explanation.' if description.startswith('Plain English prose;') else 'Une explication utile.'
    if 'heard' not in data['format']['properties']:
        text='When' if description.startswith('Plain English prose;') else 'Quand'
    elif isinstance(selection,dict) and selection.get('selected_text'): text+=' '+selection['selected_text']
    return {'message':{'content':json.dumps({'text':text,'heard':''})},'done_reason':'stop'}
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
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'parliamo-selection-stories-'));let server,browser,logs='',heldHelp,holdHelp=false;
 try{
 server=spawn('python3',['-c',fixture],{cwd:path.resolve(__dirname,'..'),env:{...process.env,PARLIAMO_DATA:temp}});
 const base=await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(Error(logs||'Server startup timed out')),10000);server.stdout.on('data',chunk=>{logs+=chunk;const url=logs.match(/http:\/\/127\.0\.0\.1:\d+/);if(url){clearTimeout(timeout);resolve(url[0]);}});server.stderr.on('data',chunk=>logs+=chunk);server.once('exit',code=>{clearTimeout(timeout);reject(Error('Fixture exited '+code+': '+logs));});});
 browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH});
 const page=await browser.newPage({viewport:{width:1280,height:960}});page.setDefaultTimeout(10000);
 const errors=[],external=[],speech=[],help=[];page.on('pageerror',error=>errors.push(error.message));
 await page.addInitScript(()=>{const Native=window.Audio;window.__audios=[];window.__overlaps=[];window.Audio=function(...args){const p=new Native(...args);window.__audios.push(p);p.addEventListener('play',()=>{if(window.__audios.filter(a=>!a.paused&&!a.ended).length>1)window.__overlaps.push('overlap');});return p;};window.Audio.prototype=Native.prototype;});
 const narrator='/story-audio/'+'a'.repeat(64)+'.wav',teacher='/audio/'+'b'.repeat(64)+'.wav';
 await page.route('**/*',route=>{if(new URL(route.request().url()).origin===base)return route.continue();external.push(route.request().url());return route.abort();});
 for(const url of [narrator,teacher])await page.route('**'+url,route=>route.fulfill({contentType:'audio/wav',body:wav(60)}));
 await page.route('**/api/story/speech',route=>route.fulfill({json:{url:narrator,narration:'imported',timing:'aligned',duration:60,words:[{text:'Quando',index:0,start:0,end:60}]}}));
 await page.route('**/api/speech',route=>{speech.push(route.request().postDataJSON());return route.fulfill({json:{url:teacher}});});
 const releaseHelp=async route=>{const response=await route.fetch();await route.fulfill({response});};
 await page.route('**/api/story/help',route=>{help.push(route.request().postDataJSON());if(holdHelp){holdHelp=false;heldHelp=route;return;}return route.continue();});
 const select=async(start,end)=>{const selected=await page.evaluate(({start,end})=>{const passage=document.querySelector('.story-passage'),walk=document.createTreeWalker(passage,NodeFilter.SHOW_TEXT),range=document.createRange();let n,offset=0,started=false;while((n=walk.nextNode())){const next=offset+n.textContent.length;if(!started&&start<next){range.setStart(n,start-offset);started=true;}if(started&&end<=next){range.setEnd(n,end-offset);break;}offset=next;}const selection=getSelection();selection.removeAllRanges();selection.addRange(range);return range.toString().trim();},{start,end});await page.waitForFunction(text=>document.querySelector('.story-selection blockquote')?.textContent===text,selected);return selected;};
 const result=async action=>page.locator(`[data-selection-action="${action}"] .story-feedback`).waitFor();
 await page.goto(base);await page.waitForFunction(()=>state.data);await page.evaluate(async()=>{await api('/api/settings',{auto_speak:true,auto_translate:true});await refresh();});await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();assert.equal(await page.locator('.story-selection').count(),0);
 const fullText=await page.locator('.story-passage').textContent();await page.locator('[data-story="floating-toggle"]').click();await page.waitForFunction(()=>document.querySelector('.story-word.is-current'));
 // A genuine mouse selection shows adjacent controls without replacing the passage or its range.
 await page.evaluate(()=>window.__passage=document.querySelector('.story-passage'));await page.locator('.story-word').first().dblclick();await page.locator('.story-selection').waitFor();const word=await page.locator('.story-selection blockquote').textContent();assert.equal(word,await page.locator('.story-word').first().textContent());assert(await page.evaluate(()=>window.__passage===document.querySelector('.story-passage')));
 await page.locator('[data-story="selection-toolbar-translate"][data-language="fr"]').click();await result('translate');assert.equal(help.at(-1).selected_text,word);assert.equal(help.at(-1).action,'translate');assert.equal(help.at(-1).language,'fr');assert.equal(help.at(-1).text,undefined);assert.equal(await page.evaluate(()=>getSelection().toString()),word);const paused=await page.evaluate(()=>window.__audios.find(a=>a.src.includes('/story-audio/')).currentTime);assert(await page.evaluate(()=>window.__audios.find(a=>a.src.includes('/story-audio/')).paused));assert.match(await page.locator('[data-selection-action="translate"]').textContent(),/Quand/);
 await page.locator('[data-story="selection-toolbar-translate"][data-language="en"]').click();
 await page.waitForFunction(()=>document.querySelector('[data-selection-action="translate"] p[lang="en"]')?.textContent==='When');
 assert.equal(help.at(-1).language,'en');assert.equal(help.at(-1).selected_text,word);
 assert.equal(await page.locator('[data-field="support"]').inputValue(),'fr');
 assert.equal(await page.locator('.story-selection-toolbar').count(),1);
 assert.equal(await page.locator('.story-help-buttons').isVisible(),false);
 await page.locator('[data-story="floating-book"]').click();await page.waitForFunction(()=>window.__audios.some(a=>a.src.includes('/story-audio/')&&!a.paused));assert.equal(await page.evaluate(()=>audioPlayer.active),false);assert(await page.evaluate(t=>window.__audios.find(a=>a.src.includes('/story-audio/')).currentTime>=t,paused));
 // Native keyboard extension updates the pinned selection; complete sentences and cross-word ranges work too.
 await page.evaluate(()=>getSelection().modify('extend','forward','word'));await page.waitForFunction(word=>document.querySelector('.story-selection blockquote')?.textContent!==word,word);
 const sentence=await select(0,fullText.indexOf('.')+1);await page.locator('[data-field="support"]').selectOption('en');assert.equal(await page.locator('.story-selection blockquote').textContent(),sentence);await page.locator('[data-story="selection-toolbar-explain"]').click();await result('explain');assert.equal(help.at(-1).selected_text,sentence);assert.equal(help.at(-1).language,'en');assert.equal(help.at(-1).action,'explain');assert.match(await page.locator('[data-selection-action="explain"]').textContent(),/A helpful explanation/);
 // A custom question stays tied to the exact quote, even while its draft is edited during a slow response.
 await page.locator('[data-story="selection-toolbar-ask"]').click();const question='Perché il narratore usa questa espressione?';await page.locator('#story-selection-question').fill(question);holdHelp=true;await page.locator('[data-story-form="selection"] button').click();await waitUntil(()=>heldHelp,'pending teacher request');assert.equal(help.at(-1).text,question);assert.equal(help.at(-1).selected_text,sentence);
 const draft='Un’altra domanda da conservare.';await page.locator('#story-selection-question').fill(draft);await page.locator('#story-selection-question').focus();await page.locator('#story-selection-question').evaluate(x=>x.setSelectionRange(3,8));await releaseHelp(heldHelp);heldHelp=null;await result('ask');assert.equal(await page.locator('#story-selection-question').inputValue(),draft);assert.equal(await page.evaluate(()=>document.activeElement.id),'story-selection-question');assert.deepEqual(await page.locator('#story-selection-question').evaluate(x=>[x.selectionStart,x.selectionEnd]),[3,8]);assert.match(await page.locator('[data-selection-action="ask"]').textContent(),/Perché il narratore/);assert.equal(await page.locator('.story-selection blockquote').textContent(),sentence);
 const chapter=await page.evaluate(()=>api('/api/story/chapter?book_id=little-prince&number=1'));assert(chapter.history.some(item=>item.role==='user'&&item.content.includes(sentence)&&item.content.includes(question)));
 // Replacing a selection while a reply is pending suppresses stale voice and keeps the new quote visible.
 await page.locator('.story-passage').click();await select(0,word.length);holdHelp=true;await page.locator('[data-story="selection-toolbar-explain"]').click();await waitUntil(()=>heldHelp,'pending teacher request');const nextStart=fullText.indexOf(' ')+1,nextEnd=fullText.indexOf(' ',nextStart);const nextWord=await select(nextStart,nextEnd);const before=speech.length;await releaseHelp(heldHelp);heldHelp=null;await page.waitForTimeout(200);assert.equal(speech.length,before);assert.equal(await page.locator('.story-selection blockquote').textContent(),nextWord);assert.equal(await page.locator('.story-selection-result').count(),0);
 // Outside or cross-boundary text is never treated as a passage selection. Whole-passage controls still work.
 await page.evaluate(()=>{const r=document.createRange();r.selectNodeContents(document.querySelector('.story-header h1'));getSelection().removeAllRanges();getSelection().addRange(r);});await page.waitForFunction(()=>!document.querySelector('.story-selection'));await page.locator('[data-story="translate"][data-language="fr"]').click();await page.locator('.story-reader>[data-verbatim].story-feedback').waitFor();assert.equal(help.at(-1).selected_text,undefined);assert.equal(help.at(-1).text,undefined);
 await select(0,word.length);await page.evaluate(()=>{const r=document.createRange();r.setStart(document.querySelector('.story-word').firstChild,0);r.setEndAfter(document.querySelector('.story-audio-status'));getSelection().removeAllRanges();getSelection().addRange(r);});await page.waitForFunction(()=>!document.querySelector('.story-selection'));
 // Leaving a section/book/profile removes both controls and the persistent highlight.
 await select(0,word.length);await page.locator('[data-story="page-next"]').click();await page.waitForFunction(()=>document.querySelector('[data-nav-location="floating"]')?.getAttribute('aria-busy')==='false'&&document.querySelector('[data-question-card]')?.dataset.questionCard.startsWith('c1-s2-'));assert.equal(await page.locator('.story-selection').count(),0);assert(await page.evaluate(()=>!CSS.highlights?.has('story-selection')));await page.locator('[data-story="page-previous"]').click();await page.waitForFunction(()=>document.querySelector('[data-nav-location="floating"]')?.getAttribute('aria-busy')==='false'&&document.querySelector('[data-question-card]')?.dataset.questionCard.startsWith('c1-s1-'));await select(0,word.length);await page.locator('[data-story="book"][data-book="hitchhikers-guide"]').click();await page.locator('.story-paper-reader').waitFor();assert.equal(await page.locator('.story-selection-slot').count(),0);await page.locator('[data-story="book"][data-book="little-prince"]').click();await page.locator('.story-passage').waitFor();assert.equal(await page.locator('.story-selection').count(),0);
 // Phone touch controls keep a native selected range pinned through a tap and asynchronous response.
 const phone=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});phone.on('pageerror',error=>errors.push(error.message));await phone.route('**/api/speech',route=>route.fulfill({json:{url:teacher}}));await phone.route('**'+teacher,route=>route.fulfill({contentType:'audio/wav',body:wav(2)}));await phone.goto(base);await phone.waitForFunction(()=>state.data);await phone.locator('.sidebar [data-view="story"]').click();await phone.locator('.story-passage').waitFor();await phone.locator('.story-word').first().scrollIntoViewIfNeeded();const touchWord=await phone.evaluate(()=>{const r=document.createRange();r.selectNodeContents(document.querySelector('.story-word'));getSelection().removeAllRanges();getSelection().addRange(r);return r.toString();});await phone.locator('.story-selection-toolbar:not([hidden])').waitFor();const toolbar=await phone.locator('.story-selection-toolbar').boundingBox(),selectedWord=await phone.locator('.story-word').first().boundingBox();assert(toolbar.y>=0&&toolbar.y+toolbar.height<=844&&toolbar.x>=0&&toolbar.x+toolbar.width<=390,'Selection actions must be visible beside the first line on a phone');assert(Math.abs(toolbar.y-selectedWord.y-selectedWord.height)<100,'Toolbar should remain near selected text');await phone.locator('[data-story="selection-toolbar-explain"]').tap();await phone.locator('[data-selection-action="explain"] .story-feedback').waitFor();assert.equal(await phone.locator('.story-selection blockquote').textContent(),touchWord);for(const [width,height]of [[320,740],[390,844],[844,390]]){await phone.setViewportSize({width,height});assert.equal(await phone.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);}await phone.close();
 await select(0,word.length);await page.evaluate(async()=>{const p=await api('/api/profiles',{name:'Another reader',base:'en'});await switchProfile(p.id);});await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();assert.equal(await page.locator('.story-selection').count(),0);await select(0,word.length);await page.locator('[data-story="selection-clear"]').click();assert.equal(await page.locator('.story-selection').count(),0);assert.equal(await page.evaluate(()=>getSelection().toString()),'');
 assert.deepEqual(await page.evaluate(()=>window.__overlaps),[]);assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 const report={passed:true,realBackend:true,mouseSelection:true,keyboardExtension:true,sentenceSelection:true,customQuestionContext:true,frAndEn:true,nativeSelectionSurvivesRedraw:true,draftFocusPreserved:true,staleReplySilent:true,exactNarratorResume:true,outsideSelectionRejected:true,scopeIsolation:true,mobileTouch:true,nearbyToolbarInViewport:true,mobileLayouts:true,noAudioOverlap:true,errors};if(process.env.STORY_SELECTION_REPORT){fs.mkdirSync(path.dirname(process.env.STORY_SELECTION_REPORT),{recursive:true});fs.writeFileSync(process.env.STORY_SELECTION_REPORT,JSON.stringify(report,null,2));}console.log(JSON.stringify(report));
 }catch(error){if(browser)for(const context of browser.contexts())for(const p of context.pages())console.error(await p.evaluate(()=>({selected:document.querySelector('.story-selection')?.textContent,error:document.querySelector('.story-error')?.textContent,selection:getSelection().toString()})).catch(()=>null));console.error(logs.slice(-1500));throw error;}finally{if(heldHelp)await heldHelp.abort().catch(()=>{});if(browser)await browser.close();if(server){server.kill('SIGTERM');await new Promise(resolve=>{if(server.exitCode!==null)return resolve();server.once('exit',resolve);setTimeout(()=>{if(server.exitCode===null)server.kill('SIGKILL');resolve();},5000).unref();});}fs.rmSync(temp,{recursive:true,force:true});}
})().catch(error=>{console.error(error);process.exit(1);});
