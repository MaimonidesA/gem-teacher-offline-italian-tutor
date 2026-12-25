/* English study and reader round-trip. All state lives in a disposable directory. */
const assert = require('assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const {spawn} = require('child_process');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const fixture = String.raw`
import signal, threading
from teacher.server import AppServer
from teacher import engine, speech
import json
def sample(session,prefs,text,action,audio):
    feedback={"rating":3,"verdict":"needs_work","corrected":"I am fine.","explanation":"Usa il verbo essere.","clarity":"clear"}
    part={"text":"How are you?","language":"en","kind":"dialogue"}
    yield {"type":"segment","segment":part,"index":0}
    yield {"type":"result","result":{"segments":[part],"assessment":feedback,
        "phrase":{"text":"Hello","translation":"Ciao","english":"Hello"},"score":2},"metrics":{}}
engine.stream_turn=sample
speech.transcribe=lambda audio,language: "Come si pronuncia?"
engine.model_info=lambda *args,**kwargs: {"capabilities":[]}
engine.translate_phrase=lambda text,source,base,model: {"translation":{"fr":"Bonjour","it":"Ciao"}[base],"english":"Hello"}
def reading_help(payload):
    prompt=payload['messages'][0]['content']
    reply='Bonjour' if 'answer in French only' in prompt else 'Ciao'
    return {"message":{"content":json.dumps({"answer":reply,"example":"Hello there!"})}}
engine.story_query=reading_help
server = AppServer(('127.0.0.1', 0))
signal.signal(signal.SIGTERM, lambda *args: threading.Thread(target=server.shutdown, daemon=True).start())
print('PORT=' + str(server.server_port), flush=True)
try: server.serve_forever()
finally: server.server_close()
`;

(async () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'parliamo-english-browser-'));
  let server, browser, logs = '';
  try {
    server = spawn('python3', ['-c', fixture], {
      cwd: path.resolve(__dirname, '..'), env: {...process.env, PARLIAMO_DATA: temp, PARLIAMO_LAN: '0'},
    });
    const port = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error('Fixture startup timed out: ' + logs)), 10000);
      server.stdout.on('data', data => {
        logs += data;
        const match = logs.match(/PORT=(\d+)/);
        if (match) { clearTimeout(timeout); resolve(match[1]); }
      });
      server.stderr.on('data', data => { logs += data; });
      server.on('exit', code => { clearTimeout(timeout); reject(Error('Fixture exited ' + code + ': ' + logs)); });
    });
    const base = 'http://127.0.0.1:' + port;
    browser = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_PATH,
      args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream']});
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    const errors=[], external=[];
    page.setDefaultTimeout(7500);
    page.on('pageerror',error=>errors.push(error.message));
    page.on('response',resp=>{if(resp.status()>=400) errors.push(resp.status()+' '+resp.url());});
    await page.route('**/*',route=>{
      const url=new URL(route.request().url());
      if(url.origin!==base){external.push(url.href);return route.abort();}
      if(url.pathname==='/api/health')return route.fulfill({json:{online:true,model:'fixture'}});
      return route.continue();
    });
    try {
      await page.goto(base);
      await page.waitForSelector('a.reader-link');
      assert.equal(await page.locator('.reader-link').getAttribute('href'),'/reader/?learn=it&support=fr');
      await page.locator('.sidebar [data-view=settings]:visible').click();
      await page.selectOption('#level','A2');
      await page.selectOption('#base','en');
      await page.locator('#settings-form [type=submit]').click();
      await page.waitForFunction(()=>state.data.settings.level==='A2'&&state.data.settings.base==='en');
      await page.selectOption('#target-language','en');
      await page.waitForFunction(()=>state.data.settings.target==='en'&&!state.busy);
      assert.deepEqual(await page.locator('#support-language option').evaluateAll(opts=>opts.map(o=>o.value)),['fr','it']);
      await page.selectOption('#support-language','it');
      await page.waitForFunction(()=>document.documentElement.lang==='it'&&!state.busy);
      await page.reload();
      await page.waitForFunction(()=>document.documentElement.lang==='it'&&state.data.settings.target==='en');
      assert.equal(await page.locator('.reader-link').getAttribute('href'),'/reader/?learn=en&support=it');
      assert.equal(await page.locator('.topic-card[data-topic=hello] h3').textContent(),'Le prime parole');
      await page.locator('.sidebar [data-view=settings]:visible').click();
      assert.equal(await page.locator('#feedback_base').inputValue(),'it');
      assert.equal(await page.locator('#level').inputValue(),'A1');
      await page.selectOption('#level','A0');
      await page.locator('#settings-form [type=submit]').click();
      await page.waitForFunction(()=>state.data.settings.level==='A0');
      await page.locator('.sidebar [data-view=learn]').click();
      await page.evaluate(()=>{window.voices=[];audioPlayer.enqueue=segment=>voices.push(segment.language);});
      await page.locator('.english-example [lang=en]').click();
      await page.locator('.english-example [lang=it]').click();
      assert.deepEqual(await page.evaluate(()=>voices),['en','it']);
      await page.locator('.topic-card[data-topic=hello]').click();
      await page.waitForFunction(()=>state.session?.messages.length&&!state.busy);
      assert.match(await page.locator('.lesson-objectives').innerText(),/Saluta/);
      assert.match(await page.locator('.grammar-example').first().textContent(),/I’m Sam/);
      assert.ok(await page.locator('.lesson-grammar [data-study-voice]').count());
      await page.locator('[data-translation][data-language=it]').first().click();
      await page.waitForFunction(()=>document.querySelector('.requested-translation.visible')?.textContent==='IT · Ciao');
      assert.equal(await page.evaluate(()=>voices.at(-1)),'it');
      await page.locator('#chat-input').fill('I fine.');
      await page.locator('#chat-input').press('Enter');
      await page.waitForFunction(()=>state.session.turns===1&&!state.busy);
      const explanation=page.locator('[data-explanation][data-language=fr][data-play=false]');
      await explanation.click();
      await page.waitForFunction(()=>document.querySelector('.feedback-explanation')?.textContent==='FR · Bonjour');
      await page.locator('[data-explanation][data-language=it][data-play=true]').click();
      await page.waitForFunction(()=>voices.at(-1)==='it'&&!state.busy);
      await page.locator('[data-action=save-phrase]').click();
      assert.equal(await page.locator('#word-translation').inputValue(),'Ciao');
      await page.locator('#word-english').fill('Bonjour');
      await page.locator('#word-form [type=submit]').click();
      await page.waitForFunction(()=>state.data.bookmarks[0]?.italian==='Ciao');
      assert.equal(await page.evaluate(()=>state.data.bookmarks[0].translation),'Bonjour');
      await page.selectOption('#support-language','fr');
      await page.waitForFunction(()=>document.documentElement.lang==='fr'&&!state.busy);
      assert.match(await page.locator('.lesson-objectives').innerText(),/Salue/);
      await page.locator('.sidebar [data-view=coffee]').click();
      await page.locator('#coffee-subject').fill('Talk about drawing');
      await page.locator('#coffee-form [type=submit]').click();
      await page.waitForFunction(()=>state.session?.mode==='coffee'&&state.session.messages.length&&!state.busy);
      assert.equal(await page.evaluate(()=>state.session.target),'en');
      assert.equal(await page.evaluate(()=>state.session.base),'fr');
      assert.equal(await page.locator('.lesson-objectives').count(),0);
      await page.locator('#chat-input').fill('I draw birds.');
      await page.selectOption('#support-language','it');
      await page.waitForFunction(()=>state.session.base==='it'&&!state.busy);
      assert.equal(await page.locator('#chat-input').inputValue(),'I draw birds.');
      await page.setViewportSize({width:375,height:812});
      const selection=new URLSearchParams({passage:'Hello <em>world</em>',context:'Some context'});
      for(const [language,label,answer] of [['fr','Expliquer','Bonjour'],['it','Spiega','Ciao']]){
        await page.goto(base+'/?learn=en&support='+language+'#'+selection);
        const explain=page.locator('[data-help-passage=explain]');
        await explain.waitFor();
        assert.equal(await explain.innerText(),label);
        assert.equal(await page.locator('.reader-help blockquote').getAttribute('lang'),'en');
        await explain.click();
        await page.waitForSelector('#reader-response [lang='+language+']');
        assert((await page.locator('#reader-response [lang='+language+']').innerText()).includes(answer));
        assert((await page.locator('#reader-response [lang=en]').innerText()).includes('Hello there!'));
      }
      await page.waitForSelector('#reader-question');
      assert.equal(page.url(),base+'/');
      assert.equal(await page.locator('blockquote').textContent(),'Hello <em>world</em>');
      assert.equal(await page.locator('blockquote em').count(),0);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),375);
      await page.locator('[data-help-passage=translate]').click();
      await page.waitForSelector('#reader-response [lang=it]');
      assert.equal(await page.locator('#reader-response [lang=en]').count(),0);
      await page.locator('#reader-text').fill('Come si usa?');
      await page.locator('#reader-question [type=submit]').click();
      await page.waitForSelector('#reader-response [lang=en]');
      await page.locator('#reader-question #mic-button').click();
      await page.waitForFunction(()=>state.recorder?.voiced>.3);
      await page.locator('#reader-question #mic-button').click();
      await page.waitForFunction(()=>document.querySelector('#reader-text').value==='Come si pronuncia?'&&!state.busy);
      assert.equal(await page.evaluate(()=>state.recorder),null);
      await page.locator('.modal-close').click();
      await page.waitForSelector('#target-language');
      await page.selectOption('#target-language','it');
      await page.waitForFunction(()=>state.data.settings.target==='it'&&!state.busy);
      assert.equal(await page.locator('#support-language').inputValue(),'en');
      assert.equal(await page.evaluate(()=>state.data.settings.level),'A2');
      await page.selectOption('#target-language','en');
      await page.waitForFunction(()=>state.data.settings.target==='en'&&!state.busy);
      assert.equal(await page.locator('#support-language').inputValue(),'it');
      assert.equal(await page.evaluate(()=>state.data.settings.level),'A0');
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),375);
      await page.goto(base+'/?learn=it&support=en#passage=Buongiorno');
      await page.waitForSelector('.reader-help blockquote[lang=it]');
      assert.equal(await page.locator('#support-language').inputValue(),'en');
      assert.deepEqual(errors,[]);
      assert.deepEqual(external,[]);
      console.log('English lessons, coffee chat, course levels, draft, voice, notebook and mobile reader links passed.');
    } catch(error) {
      console.error(errors,await page.evaluate(()=>document.body.innerText.slice(0,1200)),logs.slice(-650));
      throw error;
    }
  } finally {
    if (browser) await browser.close();
    if (server && server.exitCode === null) {
      server.kill('SIGTERM');
      await new Promise(resolve => server.once('exit', resolve));
    }
    fs.rmSync(temp, {recursive: true, force: true});
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
