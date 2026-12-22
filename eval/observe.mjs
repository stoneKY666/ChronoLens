// 像学生一样使用课件页面，把“看到的东西”记成 observations/<任务>.json。后面的出题和打分只读这份记录，不读被测系统的内部数据。
//   node eval/observe.mjs lessons [--only p01,t03]    逐段点讲稿、点出处、截图、打开说明
//   node eval/observe.mjs ask     [--only p01,t03]    把题库里的问题打进页面的提问框，记下新出现的文字
// 页面地址由 config.json 的 page_url 决定（可用 {task} {job_id} 和环境变量 {HISTFIG_SERVER}）；控件位置由 adapters/*.json 决定。
// 只需要 Node 22+ 和本机 Chrome（可用环境变量 CHROME 指定路径），没有其他依赖。
import {spawn} from 'node:child_process';
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import {fileURLToPath} from 'node:url';
const HERE=path.dirname(fileURLToPath(import.meta.url)), J=f=>JSON.parse(fs.readFileSync(path.join(HERE,f),'utf8'));
const DATA=path.resolve(HERE,process.env.EVAL_DATA||'.');   // 一套课件及其记录所在目录，见 build.py
const cfg=J('config.json'), A=J(`adapters/${cfg.adapter}.json`), mode=process.argv[2];
const only=process.argv.includes('--only')?process.argv[process.argv.indexOf('--only')+1].split(','):null;
const sleep=ms=>new Promise(r=>setTimeout(r,ms)), q=JSON.stringify;
const jobs={}; { const f=path.join(DATA,'lessons/timing.csv'); if(fs.existsSync(f)) for(const l of fs.readFileSync(f,'utf8').trim().split(/\r?\n/).slice(1)){const c=l.split(',');jobs[c[0]]=c[2]} }
const urlOf=t=>cfg.page_url.replace(/\{(\w+)\}/g,(_,k)=>{const v=k==='task'?t:k==='job_id'?jobs[t]:process.env[k];if(!v)throw Error(`page_url 需要 ${k}`);return v.replace(/\/$/,'')});

const CHROME=process.env.CHROME||['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/usr/bin/google-chrome','/usr/bin/chromium'].find(f=>fs.existsSync(f));
const prof=fs.mkdtempSync(path.join(os.tmpdir(),'observe-'));
const chrome=spawn(CHROME,['--headless=new','--remote-debugging-port=0','--user-data-dir='+prof,'--no-first-run','--mute-audio','--enable-unsafe-swiftshader','about:blank'],{stdio:['ignore','ignore','pipe']});
const bye=()=>{chrome.kill()}; process.on('exit',bye);
const wsURL=await new Promise((ok,no)=>{let b='';chrome.stderr.on('data',d=>{b+=d;const m=b.match(/ws:\/\/\S+/);if(m)ok(m[0])});setTimeout(()=>no(Error('Chrome 没有启动')),30000)});
const tab=(await (await fetch(`http://127.0.0.1:${new URL(wsURL).port}/json`)).json()).find(x=>x.type==='page');
const ws=new WebSocket(tab.webSocketDebuggerUrl); await new Promise(r=>ws.onopen=r);
let seq=0; const wait={}; ws.onmessage=e=>{const d=JSON.parse(e.data);if(d.id&&wait[d.id]){wait[d.id](d);delete wait[d.id]}};
const send=(method,params={})=>new Promise((ok,no)=>{const id=++seq;wait[id]=d=>d.error?no(Error(method+': '+d.error.message)):ok(d.result);ws.send(q({id,method,params}));setTimeout(()=>{if(wait[id]){delete wait[id];no(Error(method+' 超时'))}},60000)});
const ev=async x=>{const r=await send('Runtime.evaluate',{expression:x,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||'页面脚本出错');return r.result.value};
await send('Page.enable');
if(process.env.HISTFIG_INSECURE)await send('Security.setIgnoreCertificateErrors',{ignore:true});   // 自签名证书
await send('Emulation.setDeviceMetricsOverride',{width:1600,height:950,deviceScaleFactor:1,mobile:false});

// ---- 与具体页面无关的动作
const lines=()=>ev(`document.body.innerText.split('\\n').map(s=>s.trim()).filter(Boolean)`);
const added=(a,b)=>{const c=new Map();for(const s of a)c.set(s,(c.get(s)||0)+1);return b.filter(s=>{const n=c.get(s)||0;if(n){c.set(s,n-1);return false}return true})};
const click=(sel,i=0,inner='')=>ev(`(()=>{let e=document.querySelectorAll(${q(sel)})[${i}];if(e&&${q(inner)})e=e.querySelector(${q(inner)});if(!e)return false;e.scrollIntoView({block:'nearest'});e.click();return true})()`);
const key=async k=>{for(const type of ['keyDown','keyUp'])await send('Input.dispatchKeyEvent',{type,key:k,code:k,windowsVirtualKeyCode:k==='Enter'?13:27,...(k==='Enter'&&type==='keyDown'?{text:'\r'}:{})})};
async function settle(max=cfg.observe.answer_timeout_ms,quiet=cfg.observe.quiet_ms){let last='',t=Date.now(),t0=t;for(;;){const s=(await lines()).join('\n');if(s!==last){last=s;t=Date.now()}if(Date.now()-t>=quiet||Date.now()-t0>max)return s.split('\n');await sleep(100)}}
async function open(url){await send('Page.navigate',{url});for(let i=0;i<120;i++){await sleep(500);if(await ev(`!!document.querySelector(${q(A.ready)})`).catch(()=>false)){await sleep(1500);return}}throw Error('页面没有就绪: '+url)}
const unitText=i=>ev(`(()=>{const e=document.querySelectorAll(${q(A.units)})[${i}].cloneNode(true);e.querySelectorAll('button').forEach(b=>b.remove());return e.textContent.trim()})()`);
const headerText=()=>ev(`document.querySelector(${q(A.header)}).innerText.replace(/\\s+/g,' ').trim()`);   // 一直显示在页面上的标题栏
const count=sel=>ev(`document.querySelectorAll(${q(sel)}).length`);
async function shot(file){
  await ev(`document.querySelectorAll(${q(A.narration_area)}).forEach(e=>e.style.visibility='hidden')`);      // 不让评审从截图里读到讲稿
  const r=await send('Page.captureScreenshot',{format:'jpeg',quality:70});
  await ev(`document.querySelectorAll(${q(A.narration_area)}).forEach(e=>e.style.visibility='')`);
  fs.writeFileSync(file,Buffer.from(r.data,'base64'));
}

async function lesson(t){
  const o={task:t,adapter:cfg.adapter,observed_at:new Date().toISOString(),title:'',chapters:[],notices:[],suggested:[]};
  await open(urlOf(t));
  o.title=await ev(`document.querySelector(${q(A.title)}).textContent.trim()`); o.header=await headerText();
  const nc=await count(A.chapters); fs.mkdirSync(path.join(DATA,'shots',t),{recursive:true});
  for(let c=0;c<nc;c++){
    await click(A.chapters,c); await settle(5000);
    const ch={title:await ev(`document.querySelectorAll(${q(A.chapters)})[${c}].innerText.replace(/\\s+/g,' ').trim()`),units:[]}, nu=await count(A.units);
    const every=Math.max(1,Math.round(nu/cfg.observe.shots_per_chapter)), off=(c*2)%every;
    for(let i=0;i<nu;i++){
      const u={id:`c${c+1}u${String(i+1).padStart(2,'0')}`,text:await unitText(i)};
      await click(A.units,i);
      if(i%every===off&&ch.units.filter(x=>x.shot).length<cfg.observe.shots_per_chapter){await sleep(cfg.observe.animation_ms);u.shot=`shots/${t}/${u.id}.jpg`;await shot(path.join(DATA,u.shot))}
      const before=await settle(3000,250);
      if(await click(A.units,i,A.unit_source)){u.source=added(before,await settle(5000,250)).join('\n');await key('Escape');await settle(3000,150)}
      ch.units.push(u);
    }
    o.chapters.push(ch);
  }
  for(const s of A.notices){const b=await settle(3000,200);await click(s);o.notices.push(added(b,await settle(5000,300)).join('\n'));await key('Escape')}
  if(A.suggested_open){await click(A.suggested_open);await settle(3000,200);o.suggested=await ev(`[...document.querySelectorAll(${q(A.suggested_items)})].map(e=>e.innerText.trim()).filter(Boolean)`)}
  return o;
}
async function ask(t,items){
  await open(urlOf(t)); const out={};
  for(const it of items){
    await click(A.chapters,0); await click(A.units,0); const before=await settle(5000,300);
    await ev(`(()=>{const e=document.querySelector(${q(A.ask_input)});e.value='';e.focus()})()`);
    await send('Input.insertText',{text:it.input.question}); await key('Enter');
    out[it.id]={question:it.input.question,shown:added(before,await settle()).join('\n')};
  }
  return out;
}
const tasks=(fs.existsSync(path.join(DATA,'tasks.json'))?JSON.parse(fs.readFileSync(path.join(DATA,'tasks.json'),'utf8')):J('tasks.json')).tasks.map(t=>t.id).filter(t=>!only||only.includes(t)); let bad=0;
for(const t of tasks){
  const f=path.join(DATA,process.env.OBS_DIR||'observations',t+'.json'), t0=Date.now();   // OBS_DIR：另存一份记录，用来和已有记录比对
  fs.mkdirSync(path.dirname(f),{recursive:true});
  try{
    const jf=path.join(DATA,'lessons',t+'.job.json'), job=fs.existsSync(jf)?JSON.parse(fs.readFileSync(jf,'utf8')):null;
    if(job&&!job.html){   // 网站没有生成课件：学生只看到网站的说明文字，照原样记下
      if(mode==='lessons'){fs.writeFileSync(f,JSON.stringify({task:t,adapter:cfg.adapter,observed_at:new Date().toISOString(),refused:true,status:job.status,title:'',shown:job.message||job.error||'',chapters:[],notices:[],suggested:[]},null,1));console.log(t,'没有课件:',job.status)}
      continue}
    if(mode==='lessons'){const o=await lesson(t);fs.writeFileSync(f,JSON.stringify(o,null,1));console.log(t,o.title,o.chapters.map(c=>c.units.length).join('+'),'段',o.chapters.flatMap(c=>c.units).filter(u=>u.shot).length,'图',Math.round((Date.now()-t0)/1000)+'s')}
    else if(mode==='ask'){
      const items=fs.readFileSync(path.join(DATA,'题库.jsonl'),'utf8').trim().split('\n').map(x=>JSON.parse(x)).filter(i=>i.task===t&&i.input.question&&!i.control);
      const o=JSON.parse(fs.readFileSync(f,'utf8'));o.answers=await ask(t,items);o.header=await headerText();fs.writeFileSync(f,JSON.stringify(o,null,1));console.log(t,items.length,'问',Math.round((Date.now()-t0)/1000)+'s')}
    else throw Error('用法: observe.mjs lessons|ask');
  }catch(e){bad++;console.error(t,'失败:',e.message)}
}
bye(); process.exit(bad?1:0);
