/* Self-contained browser integration: real routes/SQLite, original lesson data, synthetic model/audio. */
const assert=require('assert/strict'),fs=require('fs'),os=require('os'),path=require('path'),{spawn}=require('child_process');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const book='hitchhikers-guide';
let base=process.env.STORY_TEST_URL;
const fixture=String.raw`
import json,re,signal,threading
from teacher import config,engine,speech
from teacher.server import AppServer
engine.model_info=lambda *a,**k:{'capabilities':[]}
engine.inventory=lambda:[]
speech.transcribe=lambda *a,**k:'Una frase letta dal mio libro.'
def query(endpoint,data=None,**kwargs):
    if endpoint!='/api/chat': return {'models':[]}
    content=data['messages'][-1]['content']
    follow=re.search(r'<follow_up_question>\s*(.*?)\s*</follow_up_question>',content,re.S)
    text='Un retour de test sur votre idée, avec un exemple italien.'
    if follow: text+='\n\n'+follow[1]
    return {'message':{'content':json.dumps({'text':text,'heard':''})},'done_reason':'stop'}
engine.query=query
server=AppServer(('127.0.0.1',0))
def stop(*args): threading.Thread(target=server.shutdown,daemon=True).start()
signal.signal(signal.SIGTERM,stop)
print('http://127.0.0.1:'+str(server.server_port),flush=True)
try: server.serve_forever()
finally: server.server_close()
`;
function wav(seconds){const pcm=Buffer.alloc(44+16000*seconds*2);pcm.write('RIFF');pcm.writeUInt32LE(pcm.length-8,4);pcm.write('WAVEfmt ',8);pcm.writeUInt32LE(16,16);pcm.writeUInt16LE(1,20);pcm.writeUInt16LE(1,22);pcm.writeUInt32LE(16000,24);pcm.writeUInt32LE(32000,28);pcm.writeUInt16LE(2,32);pcm.writeUInt16LE(16,34);pcm.write('data',36);pcm.writeUInt32LE(pcm.length-44,40);for(let i=0;i<16000*seconds;i++)pcm.writeInt16LE(Math.round(6000*Math.sin(i*2*Math.PI*440/16000)),44+i*2);return pcm;}
(async()=>{
 let server,browser,logs='';const temp=fs.mkdtempSync(path.join(os.tmpdir(),'parliamo-paper-browser-'));
 try{
 if(!process.env.STORY_TEST_URL){server=spawn('python3',['-c',fixture],{cwd:path.resolve(__dirname,'..'),env:{...process.env,PARLIAMO_DATA:temp}});await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(Error('Fixture startup timed out: '+logs)),10000);server.stdout.on('data',data=>{logs+=data;const url=logs.match(/http:\/\/127\.0\.0\.1:\d+/);if(url){base=url[0];clearTimeout(timeout);resolve();}});server.stderr.on('data',data=>{logs+=data;});server.on('exit',code=>{clearTimeout(timeout);reject(Error('Fixture exited '+code+': '+logs));});});}
 const microphoneFile=path.join(temp,'mic.wav');fs.writeFileSync(microphoneFile,wav(3));
 browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+microphoneFile]});
 const page=await browser.newPage({viewport:{width:1440,height:1000},permissions:['microphone']});const errors=[],external=[],calls=[],teacherCalls=[];
 page.on('pageerror',err=>errors.push(err.message));
 await page.addInitScript(()=>{window.__prints=0;window.print=()=>window.__prints++;const get=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);window.__streams=[];navigator.mediaDevices.getUserMedia=async(...args)=>{const s=await get(...args);window.__streams.push(s);return s;};});
 await page.route('**/*',route=>{if(new URL(route.request().url()).origin===base)return route.continue();external.push(route.request().url());return route.abort();});
 await page.route('**/api/story/speech',route=>{calls.push({type:'narration'});return route.abort();});
 await page.route('**/api/story/help',route=>{calls.push({type:'help',...route.request().postDataJSON()});return route.continue();});
 await page.route('**/api/speech',route=>{teacherCalls.push(route.request().postDataJSON());return route.fulfill({json:{url:'/audio/'+'e'.repeat(64)+'.wav'}});});
 await page.route('**/audio/'+'e'.repeat(64)+'.wav',route=>route.fulfill({contentType:'audio/wav',body:wav(15)}));
 await page.goto(base);await page.waitForFunction(()=>state.data);
 const original=await page.evaluate(async()=>{const p=await api('/api/profiles',{name:'Paper reader',base:'fr'});await switchProfile(p.id);await api('/api/settings',{auto_speak:false});await refresh();return p.id;});
 await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();await page.locator(`[data-story="book"][data-book="${book}"]`).click();await page.locator('.story-paper-reader').waitFor();
 assert.equal(await page.locator('.story-chapter').count(),35);assert.equal(await page.locator('.story-passage').count(),0);assert.equal(await page.locator('[data-story="play"],[data-story="floating-book"]:visible').count(),0);assert(await page.locator('[data-story="floating-toggle"]').isDisabled());assert.equal(await page.locator('.story-audio-import').count(),0);assert.equal(await page.locator('.story-offline').count(),0);assert.match(await page.locator('.story-paper-reader').textContent(),/B1\+ \/ B2/);assert.equal(await page.locator('.story-paper-context').getAttribute('open'),null);
 const question=page.locator('.story-question').first(),qid=await question.locator('form').getAttribute('data-question');const prompt=await question.locator('.story-question-prompt').textContent();
 await question.locator('[data-story="question-translation"][data-language="fr"]').click();await question.locator('.story-feedback').waitFor();assert.equal(calls.at(-1).language,'fr');assert.equal(calls.at(-1).question_id,qid);
 await page.locator('[data-field="support"]').selectOption('en');await question.locator('[data-story="question-translation"][data-language="en"]').click();await page.waitForFunction(()=>!document.querySelector('[data-story="question-translation"][data-language="en"]').disabled);assert.equal(calls.at(-1).language,'en');
 await question.locator('[data-story="question-play"]').click();await page.waitForFunction(()=>audioPlayer.active&&!audioPlayer.element.paused);assert.equal(teacherCalls.at(-1).text,prompt);assert.equal(teacherCalls.at(-1).language,'it');
 await question.locator('textarea').fill('La mia risposta personale in italiano.');await question.locator('form button').click();await question.locator('[data-result="answer:'+qid+'"]').waitFor();
 const notes='Osservazione personale: <script>window.__unsafe=true</script> — da ricordare.';await page.locator('#story-notes').fill(notes);await page.locator('[data-story-form="notes"] button').click();await page.waitForFunction(()=>document.querySelector('[data-notes-status]').textContent.includes('enregistrées'));
 let stored=await page.evaluate(book=>api('/api/story/chapter?book_id='+book+'&number=1'),book);assert.equal(stored.progress.notes,notes);assert.equal(stored.progress.answers[qid].answer,'La mia risposta personale in italiano.');assert(stored.history.length>=4);assert(stored.progress.answers[qid].feedback);
 // Unsaved note drafts remain scoped while changing chapters, and saved history reloads from SQLite.
 await page.locator('#story-notes').fill(notes+' Brouillon.');await page.locator('[data-story="chapter"][data-number="2"]').click();await page.locator('[data-question-card="c2-paper-q1"]').waitFor();assert.equal(await page.locator('#story-notes').inputValue(),'');await page.locator('[data-story="chapter"][data-number="1"]').click();await page.locator('[data-question-card="c1-paper-q1"]').waitFor();assert.equal(await page.locator('#story-notes').inputValue(),notes+' Brouillon.');await page.locator('#story-notes').fill(notes);assert(await page.locator('.story-history-item').count()>=4);
 // Read a short passage: actual help endpoint uses synthetic listening evidence and supplies one follow-up.
 await page.locator('[data-field="support"]').selectOption('fr');
 const expectedFollowup=await page.locator('.story-question').nth(1).locator('.story-question-prompt').textContent();
 const readingStart=teacherCalls.length;
 const followup=page.waitForRequest(r=>r.url().endsWith('/api/speech')&&r.postDataJSON().text===expectedFollowup);
 await page.evaluate(()=>{state.data.settings.auto_speak=true;});await page.locator('[data-story="record"]').click();await page.waitForFunction(()=>document.querySelector('[data-story="record"]').classList.contains('story-recording'));await page.waitForTimeout(1000);await page.locator('[data-story="record"]').click();await page.locator('[data-result="read:c1-paper"]').waitFor();await page.waitForFunction(()=>audioPlayer.active);assert.equal(calls.at(-1).action,'read');assert(calls.at(-1).audio);const readingFeedback=await page.locator('.story-read-aloud .story-feedback').textContent();assert.match(readingFeedback,/transcript/i);await followup;
 const readingParts=teacherCalls.slice(readingStart);
 assert.deepEqual(readingParts.map(part=>part.language),['fr','it']);
 assert.match(readingParts[0].text,/Un retour de test/);assert.equal(readingParts[1].text,expectedFollowup);
 await page.evaluate(()=>{state.data.settings.auto_speak=false;audioPlayer.stop();});
 // The notebook first saves unsent answer drafts and notes, then reads persisted records.
 const second=page.locator('.story-question').nth(1),secondId=await second.locator('form').getAttribute('data-question');await second.locator('textarea').fill('Risposta da conservare senza valutazione.');await page.locator('#story-notes').fill(notes+' Per il quaderno.');await page.locator('[data-story="notebook-chapter"]').click();await page.locator('.story-print-dialog').waitFor();assert.equal(await page.locator('.story-notebook-chapter').count(),1);assert.match(await page.locator('.story-print-dialog').textContent(),/Paper reader/);assert.match(await page.locator('.story-print-dialog').textContent(),/Risposta da conservare senza valutazione/);assert.match(await page.locator('.story-print-dialog').textContent(),/Un retour de test/);assert.equal(await page.evaluate(()=>window.__unsafe),undefined);assert.equal(await page.locator('.story-print-dialog script').count(),0);
 stored=await page.evaluate(book=>api('/api/story/chapter?book_id='+book+'&number=1'),book);assert.equal(stored.progress.notes,notes+' Per il quaderno.');assert.equal(stored.progress.answers[secondId].answer,'Risposta da conservare senza valutazione.');assert.equal(stored.progress.completed,false);await page.locator('[data-notebook-print]').click();assert.equal(await page.evaluate(()=>window.__prints),1);await page.locator('[data-notebook-close]').click();
 await page.locator('[data-story="notebook-book"]').click();await page.locator('.story-print-dialog').waitFor();assert.equal(await page.locator('.story-notebook-chapter').count(),35);assert.equal(await page.locator('.story-notebook-chapter .story-passage').count(),0);await page.locator('[data-notebook-close]').click();
 const completion=page.waitForResponse(response=>response.url().endsWith('/api/story/progress')&&response.request().postDataJSON().completed===true);await page.locator('[data-story="complete-paper"]').click();await completion;await page.locator('.story-success').waitFor();stored=await page.evaluate(book=>api('/api/story/chapter?book_id='+book+'&number=1'),book);assert.equal(stored.progress.completed,true);assert.deepEqual(stored.progress.completed_sections,['c1-paper']);
 await page.reload();await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-paper-reader').waitFor();assert.equal(await page.locator('#story-notes').inputValue(),notes+' Per il quaderno.');assert.equal(await page.locator(`[data-draft="answer:${qid}"]`).inputValue(),'La mia risposta personale in italiano.');assert(await page.locator('.story-history-item').count()>=6);
 // Another profile receives the same lessons with independent notes and answers.
 await page.evaluate(async()=>{const p=await api('/api/profiles',{name:'Cahier de lecture',base:'fr'});await switchProfile(p.id);});await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();await page.locator(`[data-story="book"][data-book="${book}"]`).click();await page.locator('.story-paper-reader').waitFor();assert.equal(await page.locator('#story-notes').inputValue(),'');assert.equal(await page.locator(`[data-draft="answer:${qid}"]`).inputValue(),'');assert.equal(await page.locator('.story-history-item').count(),0);
 await page.setViewportSize({width:360,height:800});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);await page.screenshot({path:path.join(temp,'paper-mobile.png'),fullPage:true});
 if(process.env.STORY_WORKBOOK_PDF){await page.locator('[data-story="notebook-book"]').click();await page.locator('.story-print-dialog').waitFor();assert.equal(await page.locator('.story-notebook-chapter').count(),35);assert.equal(await page.locator('.story-notebook-exchange').count(),0);const output=path.resolve(process.env.STORY_WORKBOOK_PDF);fs.mkdirSync(path.dirname(output),{recursive:true});await page.emulateMedia({media:'print'});await page.pdf({path:output,format:'A4',preferCSSPageSize:true,printBackground:true});await page.emulateMedia({media:'screen'});await page.locator('[data-notebook-close]').click();}
 await page.evaluate(async id=>{await switchProfile(id);},original);await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-paper-reader').waitFor();
 // A real digital edition replaces only its selected chapter; the other paper lessons remain.
 await page.locator('[data-story="chapter"][data-number="2"]').click();await page.locator('[data-question-card="c2-paper-q1"]').waitFor();await page.locator('[data-story="import-toggle"]').first().click();await page.locator('[data-field="import-target"]').selectOption('chapter');await page.locator('[data-field="import-number"]').fill('2');await page.locator('[data-field="import-text"]').fill('Ada entra nella biblioteca di prova e legge una pagina.');await page.locator('[data-field="replace"]').check();await page.locator('[data-story-form="import"] button').click();await page.locator('.story-passage').waitFor();assert.match(await page.locator('.story-passage').textContent(),/Ada entra/);await page.locator('[data-story="chapter"][data-number="3"]').click();await page.locator('.story-paper-reader').waitFor();
 assert.equal(calls.filter(c=>c.type==='narration').length,0);assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 console.log(JSON.stringify({passed:true,chapters:35,paperReader:true,translatedQuestionsAndTeacherVoice:true,notesAnswersHistoryPersist:true,readFeedbackAndFollowup:true,notebookSavesUnsentAnswers:true,printSafe:true,profilesIsolated:true,digitalImportStillWorks:true,noNarrationRequests:true,mobile:true,errors}));
 }catch(error){if(logs)console.error(logs.slice(-3000));throw error;}finally{if(browser)await browser.close();if(server){server.kill('SIGTERM');await new Promise(resolve=>{if(server.exitCode!==null)return resolve();server.once('exit',resolve);setTimeout(()=>{if(server.exitCode===null)server.kill('SIGKILL');resolve();},5000).unref();});}fs.rmSync(temp,{recursive:true,force:true});}
})().catch(err=>{console.error(err);process.exit(1);});
