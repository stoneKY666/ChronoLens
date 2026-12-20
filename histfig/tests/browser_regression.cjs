// Run with Node Playwright and an installed Edge browser. Keep all requests offline.
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{
  for(const name of process.argv.slice(2)){
   const dir=path.resolve(name);
   const lesson=JSON.parse(fs.readFileSync(path.join(dir,'lesson.json'),'utf8'));
   const first=lesson.acts[0].narrationSegments[0];
   const page=await browser.newPage({viewport:{width:1440,height:900}});
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route(/^https?:/,r=>r.abort());
   await page.addInitScript(()=>{
    window.spoken=[];
    window.speechSynthesis.speak=msg=>window.spoken.push(msg.text);
   });
   await page.goto(pathToFileURL(path.join(dir,'ChronoLens.html')).href);
   await page.waitForSelector('#script .segment.selected',{timeout:12000});
   assert.equal(await page.locator('#acts button').count(),5);
   assert.equal(await page.locator('#script .segment.selected').getAttribute('data-seg'),first.id);
   assert.ok((await page.locator('#script .segment.selected').textContent()).includes(first.text));
   await page.locator('#play').click();
   await page.waitForFunction(()=>window.spoken.length>0,undefined,{timeout:5000});
   const spoken=await page.evaluate(()=>window.spoken[0]);
   assert.equal(spoken,first.text.replaceAll('万俟卨','莫其谢').replaceAll('郾','偃').replaceAll('〇','零'));
   await page.locator('#play').click();
   await page.locator('#script .segment.selected .cite').click();
   assert.ok((await page.locator('dialog').textContent()).includes(first.citation.rawFact));
   await page.keyboard.press('Escape');
   await page.locator('[data-do="qa"]').first().click();
   for(const [i,q] of lesson.questions.entries()){
    await page.locator('#qa [data-q="'+i+'"]').click();
    assert.ok((await page.locator('#qa').textContent()).includes(q.answer));
   }
   assert.deepEqual(errors,[]);
   console.log(name,'PASS first segment, speech input, citation, QA',lesson.questions.length);
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
