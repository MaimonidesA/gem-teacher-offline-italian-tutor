/* Isolated integration for JSON edition identity and prepared comprehension questions. */
const assert=require('assert/strict'),{createHash}=require('crypto');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const base=process.env.STORY_TEST_URL||'http://127.0.0.1:8768',book='hitchhikers-guide';
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH});
 try{
 const page=await browser.newPage();const calls=[],errors=[],external=[];page.on('pageerror',err=>errors.push(err.message));
 await page.route('**/*',route=>{if(new URL(route.request().url()).origin===base)return route.continue();external.push(route.request().url());return route.abort();});
 await page.route('**/api/story/import',route=>{calls.push(route.request().postDataJSON());return route.continue();});
 await page.goto(base);await page.waitForFunction(()=>state.data);
 await page.evaluate(async()=>{const p=await api('/api/profiles',{name:'Import binding '+Date.now(),base:'fr'});await switchProfile(p.id);});
 await page.locator('.sidebar [data-view="story"]').click();await page.locator('.story-passage').waitFor();await page.locator(`[data-story="book"][data-book="${book}"]`).click();await page.locator('.story-header [data-story="import-toggle"]').click();
 const text='Ada legge una pagina nella biblioteca di prova. Scrive una domanda sul quaderno.',prompt='Dove scrive Ada la sua domanda?';
 const edition={book_id:book,language:'it',source:{title:'Original test-only text'},chapters:[{number:1,text}],questions:{'c1-s1':{sha256:createHash('sha256').update(text).digest('hex'),prompt}}};
 await page.locator('[data-field="replace"]').check();
 const submit=async value=>{await page.locator('[data-field="text-file"]').setInputFiles({name:'edition.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(value))});await page.waitForFunction(text=>document.querySelector('[data-field="import-text"]').value===text,JSON.stringify(value));await page.locator('[data-story-form="import"] button').click();};
 await submit({...edition,book_id:'little-prince'});await page.locator('.story-error').waitFor();assert.match(await page.locator('.story-error').textContent(),/autre livre/);assert.equal(calls.length,0);assert.equal(await page.locator('.story-book-cover').getAttribute('data-book'),book);
 await submit({...edition,language:'en'});await page.waitForFunction(()=>document.querySelector('.story-error')?.textContent.includes('Invalid import language'));assert.equal(calls.length,1);assert.equal(calls[0].language,'en');assert.equal(await page.locator('.story-passage').count(),0);
 await submit(edition);await page.locator('.story-passage').waitFor();assert.equal(calls.length,2);assert.equal(calls[1].book_id,book);assert.deepEqual(calls[1].questions,edition.questions);assert.equal(calls[1].language,'it');await page.locator('[data-story="questions-toggle"][data-scope="section"]').click();assert.equal(await page.locator('.story-question-prompt').first().textContent(),prompt);
 const lp=await page.evaluate(()=>api('/api/story/chapter?book_id=little-prince&number=1'));const originalText=lp.sections.map(s=>s.text).join('\n');assert.match(originalText,/Quando avevo sei anni/);assert(!originalText.includes(text));
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);console.log(JSON.stringify({passed:true,wrongBookRejectedBeforeWrite:true,languagePreserved:true,preparedQuestionsImported:true,otherBookUntouched:true,externalRequests:external.length,errors}));
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
