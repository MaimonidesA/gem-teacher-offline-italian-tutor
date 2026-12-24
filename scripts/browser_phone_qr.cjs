/* Offline QR integration: temporary server/data, real canvas decoded by jsQR. */
const assert=require('assert/strict'),fs=require('fs'),os=require('os'),path=require('path'),{spawn}=require('child_process');
const browserModule=process.env.PLAYWRIGHT_MODULE||'playwright';
const {chromium}=require(browserModule);
const decodeQR=require(process.env.QR_DECODER_MODULE||require.resolve('jsqr',{paths:[path.dirname(require.resolve(browserModule))]}));
const fixture=String.raw`
import signal,threading
from teacher.server import AppServer
server=AppServer(('127.0.0.1',0))
signal.signal(signal.SIGTERM,lambda *args:threading.Thread(target=server.shutdown,daemon=True).start())
print('PORT='+str(server.server_port),flush=True)
try:server.serve_forever()
finally:server.server_close()
`;
(async()=>{
  const temporary=fs.mkdtempSync(path.join(os.tmpdir(),'parliamo-phone-qr-'));let server,browser,logs='';
  try{
    server=spawn('python3',['-c',fixture],{cwd:path.resolve(__dirname,'..'),env:{...process.env,PARLIAMO_DATA:temporary,PARLIAMO_LAN:'0'}});
    const port=await new Promise((resolve,reject)=>{
      const timeout=setTimeout(()=>reject(Error('Fixture startup timed out: '+logs)),10000);
      server.stdout.on('data',data=>{logs+=data;const match=logs.match(/PORT=(\d+)/);if(match){clearTimeout(timeout);resolve(match[1]);}});
      server.stderr.on('data',data=>logs+=data);server.once('exit',code=>{clearTimeout(timeout);reject(Error('Fixture exited '+code+': '+logs));});
    });
    const base='http://127.0.0.1:'+port,errors=[],external=[],writes=[],reads={};
    let android=true,paired=true;
    let network={enabled:true,portable:false,phone_host:'',setup_urls:['http://192.168.10.21:8765/phone.html','http://10.2.3.4:8765/phone.html'],
      urls:['https://192.168.10.21:9443','https://10.2.3.4:9443'],stable_setup_url:'http://teacher.local:8765/phone.html',stable_url:'https://teacher.local:9443'};
    browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH});
    const page=await browser.newPage({viewport:{width:1440,height:1000}});page.setDefaultTimeout(10000);
    page.on('pageerror',error=>errors.push(error.message));
    await page.route('**/*',async route=>{
      const request=route.request(),url=new URL(request.url());
      if(url.origin!==base){external.push(request.url());return route.abort();}
      if(request.method()==='POST')writes.push(url.pathname);
      else reads[url.pathname]=(reads[url.pathname]||0)+1;
      if(url.pathname==='/reader/install.json')return route.fulfill({json:{android,paired}});
      if(url.pathname==='/reader/pair.json')return route.fulfill({json:{ca:'A'.repeat(1400),code:'9EBA-A332-FF31'}});
      if(url.pathname==='/api/network')return route.fulfill({json:network});
      if(url.pathname==='/api/state'){const response=await route.fetch();const data=await response.json();return route.fulfill({response,json:{...data,network}});}
      if(url.pathname==='/api/health')return route.fulfill({json:{online:true,model:'fixture',models:[],audio:true,whisper:true}});
      return route.continue();
    });
    const decoded=async selector=>{
      const pixels=await page.locator(selector).evaluate(canvas=>({width:canvas.width,height:canvas.height,
        data:Array.from(canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data)}));
      const result=decodeQR(new Uint8ClampedArray(pixels.data),pixels.width,pixels.height);
      assert(result,'The rendered QR must decode');return result.data;
    };
    await page.goto(base);await page.locator('#phone-startup canvas').waitFor();
    assert.equal(await decoded('#phone-startup canvas'),network.setup_urls[0]);
    assert.equal(await page.locator('#phone-startup .phone-link').textContent(),network.setup_urls[0]);
    assert.match(await page.locator('#phone-startup').textContent(),/Même Wi-Fi/);
    assert.equal(await page.locator('#modal').evaluate(node=>node.open),false);
    const apk=page.locator('#reader-install .apk-download'),installQR=page.locator('#reader-install .apk-qr');
    await apk.waitFor();
    assert.equal(await apk.getAttribute('href'),'/reader/android.apk');
    assert.match(await apk.innerText(),/Télécharger pour Android/);
    await installQR.click();
    assert.equal(await decoded('#reader-install-code canvas'),'http://192.168.10.21:8765/reader/install/');
    assert((await page.locator('#reader-install-code canvas').boundingBox()).width>=216);
    await page.locator('#reader-install-code select').selectOption('http://10.2.3.4:8765/reader/install/');
    assert.equal(await decoded('#reader-install-code canvas'),'http://10.2.3.4:8765/reader/install/');
    await page.locator('.modal-close').click();
    assert.equal(await decoded('#phone-startup canvas'),network.setup_urls[0]);
    for(const width of [320,390]){
      await page.setViewportSize({width,height:800});
      assert(await apk.isVisible());assert(!await installQR.isVisible());
      assert.equal(await page.locator('#reader-install small a').getAttribute('href'),'/reader/install/');
      assert.match(await page.locator('#reader-install small').innerText(),/fichier APK/);
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Reader links overflow at '+width);
    }
    await page.setViewportSize({width:1440,height:1000});
    if(process.env.QR_SCREENSHOT_DIR){fs.mkdirSync(process.env.QR_SCREENSHOT_DIR,{recursive:true});await page.screenshot({path:path.join(process.env.QR_SCREENSHOT_DIR,'phone-qr-desktop.png'),fullPage:true});}
    await page.locator('#phone-startup select').selectOption(network.setup_urls[1]);
    assert.equal(await decoded('#phone-startup canvas'),network.setup_urls[1]);
    await page.evaluate(()=>window.originalQR=document.querySelector('#phone-startup canvas'));
    await page.waitForFunction(()=>state.health?.online);
    const beforePoll={...reads};
    await page.waitForTimeout(5200); // An unchanged network must preserve the chosen interface and canvas.
    assert(reads['/api/network']>beforePoll['/api/network']);
    assert.equal(reads['/api/state'],beforePoll['/api/state']);assert.equal(reads['/api/health'],beforePoll['/api/health']);
    assert(await page.evaluate(()=>window.originalQR===document.querySelector('#phone-startup canvas')));
    assert.equal(await page.locator('#phone-startup select').inputValue(),network.setup_urls[1]);

    network={enabled:true,portable:true,phone_host:'192.168.50.8',setup_urls:['http://192.168.50.8:20123/phone.html'],urls:['https://192.168.50.8:20443']};
    await page.waitForFunction(url=>document.querySelector('#phone-startup .phone-link')?.textContent===url,network.setup_urls[0]);
    assert.equal(await decoded('#phone-startup canvas'),network.setup_urls[0]);
    network={...network,setup_urls:[],urls:[]};
    await page.waitForFunction(()=>!document.querySelector('#phone-startup canvas'));
    assert.match(await page.locator('#phone-startup').textContent(),/Connectez cet ordinateur au Wi-Fi/);
    network={...network,setup_urls:['http://192.168.50.8:20123/phone.html'],urls:['https://192.168.50.8:20443']};
    await page.locator('#phone-startup canvas').waitFor();
    assert.equal(await decoded('#phone-startup canvas'),network.setup_urls[0]);

    await page.evaluate(()=>{state.data.settings.base='en';setView('settings');});
    await page.locator('#instructions').fill('Keep this unsaved draft while addresses refresh.');
    assert.equal(await decoded('.phone-panel canvas'),network.setup_urls[0]);
    assert.match(await page.locator('.phone-panel').textContent(),/same Wi-Fi/);
    await apk.waitFor();
    assert.match(await apk.innerText(),/Download for Android/);
    await installQR.click();
    assert.equal(await decoded('#reader-install-code canvas'),'http://192.168.50.8:20123/reader/install/');
    network={...network,phone_host:'192.168.50.9',setup_urls:['http://192.168.50.9:20123/phone.html'],urls:['https://192.168.50.9:20443']};
    await page.waitForFunction(url=>document.querySelector('.phone-panel .phone-qr .phone-link')?.textContent===url,network.setup_urls[0]);
    assert.equal(await decoded('#reader-install-code canvas'),'http://192.168.50.9:20123/reader/install/');
    await page.locator('.modal-close').click();
    assert.equal(await page.locator('#instructions').inputValue(),'Keep this unsaved draft while addresses refresh.');
    assert.equal(await decoded('.phone-panel canvas'),network.setup_urls[0]);
    for(const width of [320,390,844]){
      await page.setViewportSize({width,height:800});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Settings overflow at '+width);
      assert.equal(await decoded('.phone-panel canvas'),network.setup_urls[0]);
      if(width===390&&process.env.QR_SCREENSHOT_DIR)await page.locator('.phone-panel').screenshot({path:path.join(process.env.QR_SCREENSHOT_DIR,'phone-qr-settings-mobile.png')});
    }

    android=false;
    network={...network,enabled:false};await page.reload();await page.waitForFunction(()=>state.data);
    assert.equal(await page.locator('#phone-startup').isVisible(),false);
    assert(!await apk.isVisible());
    await page.evaluate(()=>{state.data.settings.base='en';setView('settings');});
    assert.match(await page.locator('.phone-panel').textContent(),/portable launcher/);
    assert.doesNotMatch(await page.locator('.phone-panel').textContent(),/start_teacher/);
    network={...network,portable:false};await page.reload();await page.waitForFunction(()=>state.data);
    await page.evaluate(()=>setView('settings'));
    assert.match(await page.locator('.phone-panel').textContent(),/\.\/start_teacher\.sh --lan/);
    android=true;paired=false;
    await page.reload();await apk.waitFor();
    assert.equal(await apk.getAttribute('href'),'/reader/install/');
    assert.equal(await apk.getAttribute('download'),null);
    await page.setViewportSize({width:390,height:800});
    assert.match(await page.locator('#reader-install small').innerText(),/QR/);
    network={...network,enabled:true,portable:true};
    await page.setViewportSize({width:1200,height:840});
    await page.goto(base+'/?phone=1');
    await page.locator('#reader-install-code .pair-code').waitFor();
    assert.equal(await page.locator('.pair-code').innerText(),'9EBA-A332-FF31');
    assert.equal(await decoded('#reader-install-code canvas'),'http://192.168.50.9:20123/reader/install/');
    assert.equal(new URL(page.url()).search,'');
    await page.goto(base+'/reader/install/');
    await page.locator('#connect-reader').waitFor();
    const pair=new URL(await page.locator('#connect-reader').getAttribute('href'));
    assert.equal(pair.protocol,'parliamo:');
    assert.equal(pair.searchParams.get('host'),network.urls[0]);
    assert.equal(pair.searchParams.get('ca'),'A'.repeat(1400));
    assert(!await page.locator('#certificate').isVisible());
    assert.match(await page.locator('#download').getAttribute('href'),/^https:\/\/github.com\/MaimonidesA\/.*\/Parliamo-Reader.apk$/);
    assert.equal(await page.locator('#local-apk').getAttribute('href'),'/reader/android.apk');
    for(const [language,width] of [['fr',390],['it',320],['en',844]]){
      await page.setViewportSize({width,height:800});
      await page.selectOption('#language',language);
      assert.equal(await page.locator('html').getAttribute('lang'),language);
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Installer overflow at '+width);
    }
    await page.addInitScript(()=>Object.defineProperty(navigator,'userAgent',{value:'Android Chrome/136.0 Mobile'}));
    await page.reload();await page.locator('#connect-reader').waitFor();
    assert.equal(await page.locator('#connect-reader').getAttribute('href'),
      pair.href.replace('parliamo://','intent://')+'#Intent;scheme=parliamo;package=org.parliamo.books;end');
    paired=true;await page.reload();await page.locator('#download').waitFor();
    assert(!await page.locator('#pairing').isVisible());
    assert(!await page.locator('#connect-reader').isVisible());
    assert.equal(await page.locator('#download').getAttribute('href'),'/reader/android.apk');
    android=false;await page.reload();await page.locator('#retry').waitFor();
    assert(!await page.locator('#download').isVisible());
    assert(await page.locator('#browser').isVisible());
    android=true;await page.locator('#retry').click();await page.locator('#download').waitFor();
    await page.goto(base+'/phone.html');await page.locator('#phone-secure-qr').waitFor();
    await page.locator('#phone-reader-install a').waitFor();
    assert.equal(await page.locator('#phone-reader-install a').getAttribute('href'),'/reader/install/');
    assert.equal(await page.locator('#phone-secure-qr').evaluate(node=>node.open),false);
    await page.locator('#phone-secure-qr summary').click();
    assert.equal(await decoded('#phone-secure-code canvas'),network.urls[0]);
    assert.match(await page.locator('#phone-secure-code').textContent(),/After installing the certificate/);
    for(const width of [320,390,844]){await page.setViewportSize({width,height:800});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Phone setup overflow at '+width);}

    await page.evaluate(network=>PhoneQR.render(document.querySelector('#phone-secure-code'),network,
      {secure:true,installer:true,language:'it'}),network);
    assert.equal(await decoded('#phone-secure-code canvas'),'https://192.168.50.9:20443/reader/install/');
    assert.match(await page.locator('#phone-secure-code').innerText(),/Installa i libri su Android/);
    assert(!reads['/reader/android.apk'],'APK download must be requested by the learner');
    const filtered=await page.evaluate(()=>PhoneQR.addresses({enabled:true,setup_urls:[
      'http://localhost:8765/phone.html','http://127.0.0.1:8765/phone.html','http://teacher.local:8765/phone.html',
      'http://8.8.8.8/phone.html','https://192.168.1.3:9443/phone.html','http://192.168.1.3/phone.html?redirect=evil',
      'http://user@192.168.1.3/phone.html','http://192.168.1.3/','javascript:alert(1)',
      'http://192.168.1.3:9876/phone.html','http://192.168.1.3:9876/phone.html']}));
    assert.deepEqual(filtered,['http://192.168.1.3:9876/phone.html']);
    const preferred={...network,setup_urls:['http://10.2.3.4:20123/phone.html',...network.setup_urls]};
    await page.evaluate(network=>PhoneQR.render(document.querySelector('#phone-secure-code'),network,{language:'en'}),preferred);
    assert.equal(await decoded('#phone-secure-code canvas'),network.setup_urls[0]);
    await page.context().setOffline(true);
    const generationMs=await page.evaluate(network=>{const start=performance.now();PhoneQR.render(document.querySelector('#phone-secure-code'),network,{language:'en'});return performance.now()-start;},network);
    assert.equal(await decoded('#phone-secure-code canvas'),network.setup_urls[0]);
    await page.evaluate(network=>{qrcodegen=undefined;PhoneQR.render(document.querySelector('#phone-secure-code'),network,{language:'en'});},network);
    assert.equal(await page.locator('#phone-secure-code canvas').count(),0);
    assert.equal(await page.locator('#phone-secure-code .phone-link').textContent(),network.setup_urls[0]);
    assert.match(await page.locator('#phone-secure-code').textContent(),/Open this address/);
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);assert.deepEqual(writes,[]);
    console.log(JSON.stringify({passed:true,generation_ms:Math.round(generationMs*10)/10,
      checks:['Android APK availability, pairing instructions and installer QR over HTTP and HTTPS','decoded native and portable startup QR','unchanged address preserves interface choice','polling does not refresh state or model health','preferred portable host with multiple interfaces','live IP and Wi-Fi recovery','settings draft survives network refresh',
        'custom HTTP/HTTPS ports','native and portable disabled instructions','optional secure QR after certificate setup','320/390/844 layouts',
        'numeric private addresses only','offline generation','generator failure keeps plain address'],errors,external}));
  }finally{
    if(browser)await browser.close();
    if(server&&server.exitCode===null){server.kill('SIGTERM');await new Promise(resolve=>server.once('exit',resolve));}
    fs.rmSync(temporary,{recursive:true,force:true});
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
