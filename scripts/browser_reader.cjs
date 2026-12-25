/* Offline reader, browser storage and Android bridge contracts. No external requests. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fixture=String.raw`
import json, signal, threading, os, hashlib
from teacher import reader
from teacher.server import AppServer
if not os.environ.get('READER_USE_EDITIONS'):
    original=reader.asset
    def asset(path):
        if path=='/reader/data/catalog.json':
            books=[{'id':'little-prince','language':'it','title':'Il piccolo principe','author':'Saint-Exupéry','chapter_count':27},
                {'id':'hpmor-en-1','language':'en','title':'Harry Potter and the Methods of Rationality','author':'Eliezer Yudkowsky','volume':1,'chapter_count':2,'first_chapter':1},
                {'id':'hpmor-en-2','language':'en','title':'Second book','author':'Author','volume':2,'chapter_count':1,'first_chapter':3}]
            for b in books:
                raw=asset('/reader/data/'+b['id']+'.json')
                b.update(size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
                    episodes=[e for c in json.loads(raw)['chapters'] for e in c.get('episodes',[])])
            return reader.encode({'books':books,'version':2})
        if path=='/reader/data/hpmor-en-1.json':
            return reader.encode({'id':'hpmor-en-1','credit':'test',
                'chapters':[{'number':1,'original_number':1,'title':'Example',
                 'sections':[{'id':'c1-s1','text':'Good morning everyone. Are you ready?', 'roles':[{'index':0,'role':'harry'},{'index':3,'role':'woman'}]},
                             {'id':'c1-s2','text':'We are on the second page.'}],
                 'episodes':[{'id':'1','label':'Chapter 1','size':1600,'chapters':[1]}]},
                 {'number':2,'original_number':2,'title':'Short chapter',
                  'sections':[{'id':'c2-s1','text':'A short second chapter.'}],
                  'episodes':[{'id':'2-3','label':'Chapters 2 and 3','size':1600,'chapters':[2,3]}]}]})
        if path=='/reader/data/hpmor-en-2.json':
            return reader.encode({'id':'hpmor-en-2','credit':'test',
                'chapters':[{'number':1,'original_number':3,'title':'Next volume',
                 'sections':[{'id':'c1-s1','text':'Across the boundary.'}],
                 'episodes':[{'id':'2-3','label':'Chapters 2 and 3','size':1600,'chapters':[2,3]}]}]})
        if path=='/reader/tracks/1.json':
            return reader.encode({'id':'1','marks':[[100,500,1,0,1],[600,900,1,1,2]]})
        if path=='/reader/tracks/2-3.json':
            return reader.encode({'id':'2-3','marks':[[100,500,2,0,1],[600,900,3,0,2]]})
        return original(path)
    reader.asset=asset
server=AppServer(('127.0.0.1',0))
signal.signal(signal.SIGTERM,lambda *a: threading.Thread(target=server.shutdown,daemon=True).start())
print(server.server_port,flush=True)
try:server.serve_forever()
finally:server.server_close()
`;
(async()=>{
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'reader-browser-'));
 let browser,server;
 try{
   if(process.env.READER_USE_EDITIONS){
     for(const file of ['story/editions','reader/en/hpmor.epub','reader/en/audio','reader/it']){
       fs.mkdirSync(path.join(temp,path.dirname(file)),{recursive:true});
       fs.symlinkSync(path.resolve('data',file),path.join(temp,file));
     }
   }
   server=spawn('python3',['-c',fixture],{cwd:path.resolve(__dirname,'..'),env:{...process.env,PARLIAMO_DATA:temp,PARLIAMO_LAN:'0'}});
   server.stderr.on('data',data=>{if(process.env.READER_DEBUG)process.stderr.write(data);});
   const port=await new Promise((ok,fail)=>{
     server.stdout.once('data',data=>ok(parseInt(data,10)));
     server.once('exit',()=>fail(Error('server stopped')));
   });
   const base='http://127.0.0.1:'+port,errors=[];
   browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
   const ctx=await browser.newContext({viewport:{width:375,height:812},isMobile:true,hasTouch:true});
   const watch=p=>{
     p.on('pageerror',err=>errors.push(err.message));
     p.on('request',req=>{if(!req.url().startsWith(base)&&!req.url().startsWith('blob:'))errors.push(req.url());});
     p.setDefaultTimeout(18000);
   };
   const page=await ctx.newPage();watch(page);
   const screenshot=async(p,name)=>{if(process.env.READER_SCREEN)await p.screenshot({path:path.join(process.env.READER_SCREEN,name+'.png')});};
   await page.goto(base+'/reader/?learn=it&support=fr');
   await page.waitForSelector('#books .volume');
   await page.evaluate(()=>navigator.serviceWorker.ready.then(()=>true));
   const width=async p=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'horizontal overflow');
   await width(page);
   await screenshot(page,'shelf');
   const getText=async id=>{
     await page.locator('#books [data-id="'+id+'"]').tap();
     await page.locator('#add-text').tap();
     await page.locator('#openCopy').tap();
     await page.waitForSelector('#text span');
   };
   const remove=async part=>{
     await page.locator('#del-'+part).tap();
     await page.locator('#confirm').tap();
     await page.waitForSelector('#manager');
   };
   assert.equal(await page.evaluate(async()=>!!await stored('book:little-prince')),false);
   if(process.env.READER_USE_EDITIONS){
     assert.equal(await page.locator('#books .volume').count(),8);
     await page.waitForSelector('[data-id="hitchhikers-guide-digital"]');
     await getText('hitchhikers-guide-digital');
     await screenshot(page,'guida');
     await page.locator('#back').click();
   }
   await getText('little-prince');
   await page.locator('#next').tap();
   const where=await page.locator('#where').textContent();
   await width(page);await screenshot(page,'reading');
   await ctx.setOffline(true);
   await page.reload();await page.waitForSelector('#resume button');
   await page.locator('#resume button').click();
   await page.waitForSelector('#text span');
   assert.equal(await page.locator('#where').textContent(),where);
   // A bad replacement must leave the existing book readable.
   await page.evaluate(async()=>{
     const before=await stored('book:little-prince');
     const b=library.books.find(item=>item.id==='little-prince');
     b.sha256='deadbeef';await loadInventory();
     if(!outdated.has(b.id))throw Error('Stale book was hidden');
     download([b]);
     while(active)await new Promise(ok=>setTimeout(ok,20));
     if(!transferFailed||!ready(b.id)||(await stored('book:'+b.id)).id!==before.id)throw Error('Lost saved edition');
     transferFailed=false;
   });
   await page.locator('#back').click();
   await page.locator('[data-lang="en"]').click();
   await screenshot(page,'english');
   await ctx.setOffline(false);
   await getText('hpmor-en-1');
   await page.locator('#text').evaluate(el=>{
     const range=document.createRange(),selection=getSelection();
     range.setStartBefore(el.querySelector('[data-w="0"]'));range.setEndAfter(el.querySelector('[data-w="2"]'));
     selection.removeAllRanges();selection.addRange(range);
   });
   await page.waitForSelector('#selection:not([hidden])');
   await page.locator('#clear').tap();
   await page.waitForSelector('#selection',{state:'hidden'});
   assert.equal(await page.locator('#text .lit').count(),0);
   await ctx.setOffline(false);
   if(process.env.READER_USE_EDITIONS){
     await page.locator('#podcasts').tap();await page.locator('[data-ep="1"]').tap();
     await page.waitForFunction(()=>!document.querySelector('[data-ep="1"]').disabled&&/écouter|listen/i.test(document.querySelector('[data-ep="1"]').textContent));
     await page.locator('[data-ep="1"]').tap();
     await page.waitForFunction(()=>document.querySelector('#seek').max>1000000);
     await page.waitForSelector('#text .lit');await screenshot(page,'podcast');
     await page.locator('#play').tap();
     await ctx.setOffline(true);await page.reload();
     await page.locator('#resume button').tap();await page.waitForSelector('#track:not([hidden])');
     await page.locator('#play').tap();await page.waitForFunction(()=>document.querySelector('#seek').max>1000000);
     await page.locator('#play').tap();await ctx.setOffline(false);
     await page.locator('#back').tap();
     await page.locator('[data-files="hpmor-en-1"]').tap();
     await screenshot(page,'downloads');await width(page);
     await remove('text');
     await page.locator('#openCopy').tap();
     await page.waitForSelector('#track:not([hidden])');
     assert.equal(await page.locator('#text span').count(),0);
     await page.locator('#play').tap();
     await page.waitForFunction(()=>duration>1000000&&playing);
     await page.locator('#back').tap();
     await page.locator('[data-files="hpmor-en-1"]').tap();
     await page.locator('#add-text').tap();
     await page.waitForFunction(()=>ready('hpmor-en-1'));
     await remove('audio');
     assert.equal(await page.evaluate(async()=>!!(await stored('mp3:1'))||!!(await stored('timing:1'))),false);
     await page.locator('#openCopy').tap();await page.waitForSelector('#text span');
     await page.locator('#back').tap();
     await page.locator('[data-lang="it"]').tap();
     await page.locator('[data-files="hitchhikers-guide-digital"]').tap();
     await remove('text');
     await page.waitForSelector('[data-id="hitchhikers-guide-digital"]');
     assert.equal(await page.evaluate(async()=>!!await stored('book:hitchhikers-guide-digital')),false);
     if(await page.locator('#add-both').isVisible()){
       await page.locator('#add-both').tap();
       await page.waitForFunction(()=>!active&&ready(guide)&&!transferFailed,null,{timeout:100000});
       await page.locator('#openCopy').tap();
       await page.waitForSelector('#track:not([hidden])');
       await page.locator('#pages').evaluate(el=>{el.value=18;el.dispatchEvent(new Event('change'));});
       await page.waitForFunction(()=>page===17&&time>600000);
       await ctx.setOffline(true);
       await page.locator('#play').tap();
       await page.waitForFunction(()=>playing&&document.querySelector('#text .lit')&&time>600000&&duration>time);
       await page.locator('#play').tap();
       await page.locator('#back').tap();
       await page.locator('[data-files="hitchhikers-guide-digital"]').tap();
       await remove('both');
       assert.equal(await page.evaluate(async()=>!!(await stored('book:'+guide))||
         hasCopy(library.books.find(b=>b.id===guide))),false);
       await ctx.setOffline(false);
     }
   }else{
     const p=await browser.newPage({viewport:{width:360,height:720}});watch(p);
     await p.addInitScript(()=>{
       // Android 11's original WebView has no Element.replaceChildren.
       delete Element.prototype.replaceChildren;
       localStorage.setItem('reader:local:hpmor-en-1','true');
       window.called=[];window.ParliamoNative={
         setHost(){},refresh(){},voiceSettings(){},
         stop(){},stopSpeech(){},status(){return 'ready';},pause(){},resume(){},speed(){},seek(){},
         speak(text,lang,role,pitch,rate,token){called.push({text,lang,role,pitch,rate,token});window.readerEvent({type:'tts',token,state:'start'});},
         play(id,position,rate,token){window.pod={type:'podcast',id,token,duration:2000,state:'playing',position};}
       };
     });
     await p.goto(base+'/reader/index.html?learn=en&support=it');
     await p.locator('#books [data-id="hpmor-en-1"]').click();
     await p.locator('#play').click();
     assert.equal(await p.evaluate(()=>called.at(-1).role),'harry');
     await p.evaluate(()=>readerEvent({type:'tts',token:called.at(-1).token,state:'ended'}));
     await p.waitForFunction(()=>called.at(-1).role==='woman');
     await p.locator('#play').click();await p.locator('#text [data-w="1"]').click();
     assert.equal(await p.evaluate(()=>called.at(-1).text),'morning everyone.');
     await p.locator('#source').click();await p.locator('[data-ep="1"]').click();
     await p.waitForFunction(()=>window.pod);
     await p.evaluate(()=>readerEvent({...pod,position:310}));
     assert.equal(await p.locator('.lit').textContent(),'morning');
     await p.evaluate(()=>readerEvent({...pod,position:540}));
     assert.equal(await p.locator('.lit').count(),0);
     await p.evaluate(()=>readerEvent({...pod,position:660}));
     assert.equal(await p.locator('.lit').textContent(),'on');
     await p.locator('#prev').click();await p.evaluate(()=>readerEvent({...pod,position:660}));
     assert.equal(await p.locator('#text span').first().textContent(),'Good');
     await p.locator('#next').click();await p.locator('#next').click();
     await p.waitForFunction(()=>document.querySelector('#chapter').textContent==='Short chapter');
     await p.locator('#prev').click();
     assert.equal(await p.locator('#text span').first().textContent(),'We');
     await p.locator('#next').click();
     await p.locator('#podcasts').click();await p.locator('[data-ep="2-3"]').click();
     await p.waitForFunction(()=>window.pod?.id==='2-3');
     await p.evaluate(()=>readerEvent({...pod,position:660}));
     await p.waitForFunction(()=>document.querySelector('#chapter').textContent==='Next volume');
     assert.equal(await p.locator('.lit').textContent(),'boundary.');
     await p.evaluate(()=>readerEvent({...pod,position:210}));
     await p.waitForFunction(()=>document.querySelector('#chapter').textContent==='Short chapter');
     assert.equal(await p.locator('.lit').textContent(),'short');
     await width(p);

     // Fresh Android install, no local server, no existing books or language settings.
     const phone=await browser.newPage({viewport:{width:320,height:680}});watch(phone);
     phone.setDefaultTimeout(5000);
     await phone.addInitScript(()=>{
       const fetchAsset=window.fetch;
       Object.defineProperty(navigator,'language',{value:localStorage.getItem('mockLocale')||'fr-FR'});
       const books=JSON.parse(localStorage.getItem('mockBooks')||'[]');
       const add=language=>{
         const prefix=language==='it'?'hpmor-':'hpmor-en-';
         for(let volume=1;volume<=6;volume++){
           const id=prefix+volume;
           if(!books.some(b=>b.id===id))books.push({id,language,volume,chapter_count:1,size:456,
             title:'Book '+volume,author:'Author',episodes:[],offlineOnly:true,local:true});
         }
         localStorage.setItem('mockBooks',JSON.stringify(books));
         readerEvent({type:'books',state:'ready',id:prefix+1});
       };
       window.fetch=async (path,options)=>{
         if(path==='data/catalog.json')return Response.json({books,teacher:'',version:2});
         const book=books.find(b=>path==='data/'+b.id+'.json');
         if(!book)return fetchAsset(path,options);
         const text=book.language==='it'?'Buongiorno a tutti.':'Good morning everyone.';
         return Response.json({id:book.id,chapters:[{number:1,title:'Example',sections:[{text}]}]});
       };
       window.ParliamoNative={
         pairedHost(){return '';},setHost(){},stop(){},stopSpeech(){},status(){return 'ready';},
         teacher(value){window.sent=value;},
         installVoice(){window.openedVoiceInstaller=true;},voiceSettings(){window.openedVoiceSettings=true;},
         importEnglish(){readerEvent({type:'books',state:'cancelled'});},
         downloadEnglish(){add('en');},
         downloadItalian(){add('it');},
         downloadPrince(){
           books.push({id:'little-prince',language:'it',chapter_count:27,size:456,
             title:'Il piccolo principe',author:'Author',episodes:[],offlineOnly:true,local:true});
           readerEvent({type:'books',state:'ready',id:'little-prince'});
         },
         speak(text,lang,role,pitch,rate,token){window.spoken={text,lang};readerEvent({type:'tts',token,state:'start'});}
       };
     });
     await phone.goto(base+'/reader/index.html');
     const series=phone.locator('#getSeries');
     await series.waitFor();
     assert.equal(await phone.locator('html').getAttribute('lang'),'fr');
     assert.match(await series.innerText(),/6 tomes · 1,7 Mo/);
     assert(!await phone.locator('#sheet').isVisible());
     await screenshot(phone,'first-en');
     await width(phone);
     await phone.locator('#importBook').click();
     await phone.locator('#quickSupport').selectOption('it');
     assert.equal(await phone.locator('html').getAttribute('lang'),'it');
     assert.match(await series.innerText(),/Scarica i 6 volumi/);
     await series.click();
     await phone.locator('#reading').waitFor();
     assert.equal(await phone.locator('#text').getAttribute('lang'),'en');
     assert(!await phone.locator('#podcasts').isVisible());
     assert.match(await phone.locator('#play').innerText(),/Ascolta/);
     assert.equal(await phone.evaluate(()=>englishTips.length),122);
     assert(await phone.evaluate(()=>englishTips.every(t=>t.length===3&&t.every(s=>s.trim()))));
     await phone.locator('#studyTip summary').click();
     const italian=await phone.locator('#tipMeaning').innerText();
     assert.equal(await phone.locator('#tipMeaning').getAttribute('lang'),'it');
     assert.equal(italian,await phone.evaluate(()=>englishTips[0][2]));
     await width(phone);
     for(const support of ['fr','it']){
       await phone.locator('#prefs').click();
       await phone.locator('#support').selectOption(support);
       await phone.locator('#apply').click();
       assert.equal(await phone.locator('#tipMeaning').getAttribute('lang'),support);
       assert.equal(await phone.locator('#text').getAttribute('lang'),'en');
       assert.equal((await phone.locator('#tipMeaning').innerText())===italian,support==='it');
       const href=await phone.evaluate(()=>{
         const prior=host;host='https://192.168.10.25:19443';
         try{teacher('Good morning');return window.sent;}finally{host=prior;}
       });
       const link=new URL(href),selected=new URLSearchParams(link.hash.slice(1));
       assert.equal(link.searchParams.get('learn'),'en');
       assert.equal(link.searchParams.get('support'),support);
       assert.equal(selected.get('passage'),'Good morning');
       assert.equal(selected.get('context'),'Good morning everyone.');
     }
     await phone.locator('#studyTip summary').click();
     await phone.locator('#play').click();
     assert.deepEqual(await phone.evaluate(()=>spoken),{lang:'en',text:'Good morning everyone.'});
     await width(phone);
     await phone.locator('#back').click();
     assert(!await series.isVisible());
     assert.equal(await phone.locator('#books .volume').count(),6);
     assert(await phone.locator('[data-files="hpmor-en-1"]').isVisible());
     await phone.locator('[data-lang="it"]').click();
     await phone.reload();
     await series.waitFor();
     assert.equal(await phone.locator('html').getAttribute('lang'),'fr');
     assert.match(await series.innerText(),/6 tomes · 1,8 Mo/);
     assert(!await phone.locator('#importBook').isVisible());
     assert.equal(await phone.locator('#seriesTitle').getAttribute('lang'),'it');
     await width(phone);
     await screenshot(phone,'first-it');
     await series.click();
     await phone.locator('#reading').waitFor();
     assert.equal(await phone.evaluate(()=>italianTips.length),122);
     assert(await phone.evaluate(()=>italianTips.every(t=>t.length===3&&t.every(s=>s.trim()))));
     assert.equal(await phone.locator('#tipTerm').getAttribute('lang'),'it');
     assert.equal(await phone.locator('#tipMeaning').getAttribute('lang'),'fr');
     assert.match(await phone.locator('#play').innerText(),/Écouter/);
     await phone.locator('#play').click();
     assert.deepEqual(await phone.evaluate(()=>spoken),{lang:'it',text:'Buongiorno a tutti.'});
     await phone.locator('#play').click();
     await phone.evaluate(()=>onError('missing'));
     assert.match(await phone.locator('#openVoices').innerText(),/Installer une voix/);
     await phone.locator('#openVoices').click();
     assert(await phone.evaluate(()=>openedVoiceInstaller));
     await phone.locator('#prefs').click();
     await phone.locator('#voices').click();
     assert(await phone.evaluate(()=>openedVoiceSettings));
     await phone.locator('#support').selectOption('en');
     await phone.locator('#apply').click();
     assert.match(await phone.locator('#booktitle').innerText(),/CHAPTER/i);
     await phone.locator('#back').click();
     assert.equal(await phone.locator('#books .volume').count(),6);
     assert(!await series.isVisible());
     await phone.locator('[data-files="hpmor-1"]').click();
     assert.match(await phone.locator('#manager').innerText(),/Italian device voice/);
     await phone.locator('#sheet .close').click();
     await phone.locator('[data-lang="en"]').click();
     assert.equal(await phone.locator('html').getAttribute('lang'),'it');
     assert(await phone.locator('#importBook').isVisible());
     assert.equal(await phone.locator('#books .volume').count(),6);
     // A fresh device in each target audience gets a matching shelf and native help.
     for(const [locale,bookLang,help,button] of [
       ['it-IT','en','it','Scarica i 6 volumi'],
       ['fr-FR','en','fr','Télécharger les 6 tomes'],
       ['en-GB','it','en','Get all 6 volumes']
     ]){
       await phone.evaluate(locale=>{localStorage.clear();localStorage.setItem('mockLocale',locale);},locale);
       await phone.reload();
       await series.waitFor();
       assert.equal(await phone.locator('html').getAttribute('lang'),help);
       assert.equal(await phone.locator('#quickSupport').inputValue(),help);
       assert.equal(await phone.locator('#seriesTitle').getAttribute('lang'),bookLang);
       assert((await series.innerText()).includes(button));
       assert.equal(await phone.locator('#getPrince').isVisible(),bookLang==='it');
       await width(phone);await screenshot(phone,'start-'+locale);
       await series.click();
       await phone.locator('#studyTip summary').click();
       assert.equal(await phone.locator('#tipMeaning').getAttribute('lang'),help);
       assert.equal(await phone.locator('#text').getAttribute('lang'),bookLang);
       assert.equal(await phone.locator('#tipTerm').getAttribute('lang'),bookLang);
       await phone.locator('#play').click();
       assert.equal(await phone.evaluate(()=>spoken.lang),bookLang);
       await width(phone);await screenshot(phone,'study-'+locale);
     }
     await phone.locator('#back').click();
     await phone.locator('#getPrince').click();
     await phone.locator('#reading').waitFor();
     assert.match(await phone.locator('#booktitle').innerText(),/IL PICCOLO PRINCIPE/i);
     assert(!await phone.locator('#studyTip').isVisible());
     await phone.locator('#back').click();
     assert(!await phone.locator('#getPrince').isVisible());
     assert.equal(await phone.locator('#books .volume').count(),7);
   }
   assert.deepEqual(errors,[]);
   console.log('Passed offline reload, bookmark, selection, layout, voice and podcast controls.');
 }finally{if(browser)await browser.close();if(server)server.kill('SIGTERM');fs.rmSync(temp,{recursive:true,force:true});}
})().catch(err=>{console.error(err);process.exitCode=1;});
