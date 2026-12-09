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
 page.on('pageerror',error=>errors.push(error.message));
 await page.addInitScript(()=>{const Native=window.Audio;window.__narrators=[];window.Audio=function(...args){const p=new Native(...args);if(String(args[0]).startsWith('/story-audio/'))window.__narrators.push(p);return p;};window.Audio.prototype=Native.prototype;const get=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);window.__streams=[];navigator.mediaDevices.getUserMedia=async(...args)=>{const stream=await get(...args);window.__streams.push(stream);return stream;};});
 await page.route('**/*',route=>{if(new URL(route.request().url()).origin===base)return route.continue();external.push(route.request().url());return route.abort();});
 const narrator='/story-audio/'+'a'.repeat(64)+'.wav',teacher='/audio/'+'b'.repeat(64)+'.wav',audio=wav(60);
 const serveAudio=route=>route.fulfill({contentType:'audio/wav',body:audio});
 await page.route('**'+narrator,serveAudio);await page.route('**'+teacher,serveAudio);
 await page.route('**/api/story/speech',route=>route.fulfill({json:{url:narrator,narration:'imported',timing:'aligned',duration:60,words:[{text:'Quando',index:0,start:0,end:60}]}}));
 await page.route('**/api/speech',route=>{speechCalls.push(route.request().postDataJSON());return route.fulfill({json:{url:teacher}});});
 const answer=route=>route.fulfill({json:{text:'Le professeur explique le sens avec un exemple italien.',language:route.request().postDataJSON().language,heard:route.request().postDataJSON().audio?'Una frase letta dal mio libro.':'',feedback_kind:'transcript'}});
 await page.route('**/api/story/help',route=>{helpCalls.push(route.request().postDataJSON());if(holdHelp){holdHelp=false;heldHelp=route;return;}return answer(route);});
 const begin=Date.now();await page.goto(base);await page.waitForFunction(()=>state.data);metrics.initialLoadMs=Date.now()-begin;
 assert(await page.evaluate(()=>isSecureContext&&!!navigator.mediaDevices?.getUserMedia));
 await page.evaluate(async()=>{await api('/api/settings',{auto_speak:true});await refresh();});
 const enter=Date.now();await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();metrics.littlePrinceOpenMs=Date.now()-enter;
 const checkLayout=async(book)=>{for(const [width,height]of [[320,740],[390,844],[844,390]]){await page.setViewportSize({width,height});const overflow=await page.evaluate(()=>({page:document.documentElement.scrollWidth>innerWidth,reader:document.querySelector('.story-reader').getBoundingClientRect().right>innerWidth}));assert.deepEqual(overflow,{page:false,reader:false},`${book} ${width}x${height}`);layouts.push({book,width,height});}await page.setViewportSize({width:390,height:844});};
 await checkLayout('little-prince');
 await page.locator('[data-story="play"]').click();await page.waitForFunction(()=>window.__narrators.length&&!window.__narrators.at(-1).paused);await page.waitForFunction(()=>document.querySelector('.story-word.is-current'));
 await page.locator('[data-story="ask-teacher"]').click();const paused=await page.evaluate(()=>window.__narrators.at(-1).currentTime);assert(await page.evaluate(()=>window.__narrators.at(-1).paused));
 await page.locator('#story-ask').fill('Che cosa significa questa parola?');holdHelp=true;await page.locator('[data-story-form="ask"] button').click();await page.waitForFunction(()=>document.querySelector('[data-story-form="ask"] button').disabled);
 const resume=Date.now();await page.locator('[data-story="play"]').click();await page.waitForFunction(()=>!window.__narrators.at(-1).paused);metrics.resumeWhileTeacherPendingMs=Date.now()-resume;assert(await page.evaluate(t=>window.__narrators.at(-1).currentTime>=t,paused));
 const speechBefore=speechCalls.length;await answer(heldHelp);heldHelp=null;await page.waitForFunction(()=>!document.querySelector('[data-story-form="ask"] button').disabled);assert.equal(speechCalls.length,speechBefore);assert(await page.evaluate(()=>!window.__narrators.at(-1).paused));
 await page.locator('[data-story="ask-record"]').click();await page.waitForFunction(()=>document.querySelector('[data-story="record"]').classList.contains('story-recording'));await page.waitForTimeout(600);await page.locator('[data-story="ask-record"]').click();await page.waitForFunction(()=>audioPlayer.active);assert(helpCalls.at(-1).audio);assert.equal(helpCalls.at(-1).action,'explain');
 const switchStart=Date.now();await page.locator('[data-story="book"][data-book="hitchhikers-guide"]').click();await page.locator('.story-paper-reader').waitFor();metrics.hitchhikerOpenMs=Date.now()-switchStart;assert.equal(await page.locator('.story-chapter').count(),35);assert.equal(await page.locator('[data-story="play"]').count(),0);assert(await page.evaluate(()=>window.__streams.every(s=>s.getTracks().every(t=>t.readyState==='ended'))));
 await checkLayout('hitchhikers-guide');
 // A slow teacher response must not dismiss the keyboard while notes are edited.
 await page.locator('[data-story="ask-teacher"]').click();await page.locator('#story-ask').fill('Spiegami questa idea.');holdHelp=true;await page.locator('[data-story-form="ask"] button').click();await page.waitForFunction(()=>document.querySelector('[data-story-form="ask"] button').disabled);
 await page.locator('#story-notes').fill('La mia nota sul libro.');await page.locator('#story-notes').focus();await page.evaluate(()=>document.querySelector('#story-notes').setSelectionRange(6,9));
 // A short viewport approximates the space left by a phone keyboard.
 await page.setViewportSize({width:390,height:400});await answer(heldHelp);heldHelp=null;await page.waitForFunction(()=>!document.querySelector('[data-story-form="ask"] button').disabled);
 assert.equal(await page.evaluate(()=>document.activeElement.id),'story-notes','Teacher completion must preserve the active note editor');assert.deepEqual(await page.locator('#story-notes').evaluate(x=>[x.selectionStart,x.selectionEnd]),[6,9]);
 await page.locator('[data-story-form="notes"] button').click();await page.waitForFunction(()=>document.querySelector('[data-notes-status]').textContent.includes('enregistrées'));await page.setViewportSize({width:390,height:844});
 const saved=await page.evaluate(()=>api('/api/story/chapter?book_id=hitchhikers-guide&number=1'));assert.equal(saved.progress.notes,'La mia nota sul libro.');
 await page.locator('[data-story="record"]').click();await page.waitForFunction(()=>document.querySelector('[data-story="record"]').classList.contains('story-recording'));await page.waitForTimeout(600);await page.locator('[data-story="record"]').click();await page.locator('[data-result="read:c1-paper"]').waitFor();assert.equal(helpCalls.at(-1).action,'read');assert(helpCalls.at(-1).audio);
 await page.locator('[data-field="support"]').selectOption('en');await page.locator('[data-story="question-translation"]').first().click();await page.waitForFunction(()=>!document.querySelector('[data-story="question-translation"]').disabled);assert.equal(helpCalls.at(-1).language,'en');
 await page.locator('[data-story="chapter"][data-number="35"]').click();await page.waitForFunction(()=>document.querySelector('.story-reader-heading .story-eyebrow')?.textContent.includes('35'));const lastChapter=await page.locator('[data-story="chapter"][data-number="35"]').boundingBox();assert(lastChapter.x>=0&&lastChapter.x+lastChapter.width<=390,'Selected chapter should remain visible in the horizontal chapter strip');
 await page.locator('[data-story="notebook-chapter"]').click();await page.locator('.story-print-dialog').waitFor();assert.equal(await page.locator('.story-print-dialog').evaluate(x=>x.scrollWidth>x.clientWidth),false);await page.locator('[data-notebook-close]').click();
 // Phone setup handles native and portable metadata without a pinned HTTPS port.
 for(const portable of [false,true]){await page.route('**/api/network',route=>route.fulfill({json:{enabled:false,portable,urls:[]}}));await page.goto(base+'/phone.html');await page.waitForFunction(()=>!document.querySelector('#phone-addresses').textContent.includes('Finding'));const text=await page.locator('#phone-addresses').textContent();assert(text.includes(portable?'portable launcher':'start_teacher.sh --lan'));await page.unroute('**/api/network');}
 await page.route('**/api/network',route=>route.fulfill({json:{enabled:true,portable:true,stable_url:base,urls:[base]}}));await page.reload();await page.locator('#phone-addresses a').waitFor();assert.equal(await page.locator('#phone-addresses a').count(),1);assert.equal(await page.locator('#phone-addresses a').getAttribute('href'),base);assert.equal(await page.locator('body').textContent().then(x=>x.includes('.local:9443')),false);
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 const report={passed:true,secureContext:true,syntheticAudio:true,realDatabase:true,layouts,metrics,keyboardFocusPreserved:true,notesSaved:true,bothBookMicrophones:true,pauseResumeDuringDelayedTeacher:true,phoneSetupNativeAndPortable:true,errors,external};
 const out=process.env.PHONE_STORY_REPORT;if(out){fs.mkdirSync(path.dirname(out),{recursive:true});fs.writeFileSync(out,JSON.stringify(report,null,2));}console.log(JSON.stringify(report));
 }catch(error){console.error(logs.slice(-1500));throw error;}finally{if(heldHelp)await heldHelp.abort().catch(()=>{});if(browser)await browser.close();if(server){server.kill('SIGTERM');await new Promise(resolve=>{if(server.exitCode!==null)return resolve();server.once('exit',resolve);setTimeout(()=>{if(server.exitCode===null)server.kill('SIGKILL');resolve();},5000).unref();});}fs.rmSync(temp,{recursive:true,force:true});}
})().catch(error=>{console.error(error);process.exit(1);});
