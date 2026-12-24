"use strict";
function renderLesson(S,assets={}){
const asset=name=>assets[name]||name;
const $=id=>document.getElementById(id), M=S.meta, E=S.timelineEvents, L=S.locations, H=S.macroHistory, N=S.socialNetwork.nodes, edges=S.socialNetwork.edges, C={...S.visualEncodingGuide.colors,ink:"#244c44"};
const paths={
book:"M12 6Q6 2 2 5V20Q6 17 12 20Q18 17 22 20V5Q18 2 12 6V20",
wave:"M3 10V14M7 6V18M12 3V21M17 7V17M21 10V14",
map:"M3 5L9 3L15 5L21 3V19L15 21L9 19L3 21ZM9 3V19M15 5V21",
net:"M15 12A3 3 0 1 1 9 12A3 3 0 1 1 15 12M5 6L10 10M14 10L18 6M12 15V19M6 4A2 2 0 1 1 2 4A2 2 0 1 1 6 4M22 4A2 2 0 1 1 18 4A2 2 0 1 1 22 4M14 21A2 2 0 1 1 10 21A2 2 0 1 1 14 21",
scroll:"M6 3H20Q23 3 22 8H18M18 18V6Q18 3 20 3M6 3Q3 3 3 6V18Q3 21 6 21H15Q18 21 18 17H8Q8 21 6 21M7 8H14M7 12H14",
trend:"M3 3V21H22M6 15L11 10L14 13L21 5M16 5H21V10",
reset:"M4 10A8 8 0 1 1 5 17M4 4V10H10",full:"M9 4H4V9M15 4H20V9M20 15V20H15M9 20H4V15",close:"M5 5L19 19M5 19L19 5",
prev:"M5 5V19M18 5V19L8 12Z",next:"M19 5V19M6 5V19L16 12Z",play:"M6 4L19 12L6 20Z",pause:"M6 5H9V19H6ZM15 5H18V19H15Z",
spark:"M10 3Q10 11 2 12Q10 13 10 21Q11 13 19 12Q11 11 10 3ZM19 2V8M16 5H22",send:"M21 3L14 21L10 14L3 10ZM10 14L21 3",
voice:"M3 9H7L12 5V19L7 15H3ZM16 8Q20 12 16 16M19 5Q25 12 19 19",mute:"M3 9H7L12 5V19L7 15H3ZM16 9L22 15M16 15L22 9",
fit:"M12 2V6M12 18V22M2 12H6M18 12H22M20 12A8 8 0 1 1 4 12A8 8 0 1 1 20 12M14 12A2 2 0 1 1 10 12A2 2 0 1 1 14 12",
brush:"M4 6V18M20 6V18M8 12H16M10 10L8 12L10 14M14 10L16 12L14 14"
};
const ico=k=>`<svg class="ico" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[k]}"/></svg>`;
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const clamp=(x,m,n)=>Math.min(n,Math.max(m,x)),by=(arr,id)=>arr.find(e=>e.id===id), at=l=>E.filter(e=>e.locationId===l), inRange=y=>!range||y>=range[0]&&y<=range[1];
const fmt=ms=>[Math.floor(ms/60000),Math.floor(ms/1000)%60].map(x=>String(x).padStart(2,'0')).join(':');
let total=0;
const segments=S.acts.flatMap((a,i)=>a.narrationSegments.map(s=>{let start=total; total+=s.durationMs;return {...s,start,act:i}}))
let seg=by(segments,M.initialSegment)||segments[0],pos=seg.start,playing=false,voice=true,speed=1,clock=0,range=null,ids=seg.highlightEventIds,persons=[],macros=[],selection=N[0],mode="home",zoom=1,pan=[0,0],brush=null,unscale,drag=null,focusPlace=null,focusRelated=[];
const event=()=>by(E,ids[0]),has=e=>ids.includes(e.id),profile=n=>`<div class="avatar" style="background-image:url(${asset(M.portraitSheet)});background-position:${n.sprite%3*50}% ${Math.floor(n.sprite/3)*50}%"></div>`;
document.querySelectorAll('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',ico(el.dataset.icon)));
document.querySelectorAll('[data-help]').forEach(el=>{el.textContent="?";el.setAttribute("aria-label","视觉编码说明")})
$('title').textContent=(M.quality?.status==='incomplete'?'[未完成] ':M.quality?.status==='needs_review'?'[待复核] ':'')+M.title;$('years').textContent=M.years.join(" — ");$('suggested').textContent=S.questions[0].question;
$('duration').textContent=S.acts.length+" 幕 · "+fmt(total);$('progress').max=total;
let sandbox=null;
function previewPlace(id){
 if(!id){timeline();network();return}
 const snapshot=[mode,selection,ids,persons,macros,range];
 try{
  mode='place';range=null;macros=[];filterEvents(at(id).reverse());selection=by(L,id);
  timeline();network()
 }finally{[mode,selection,ids,persons,macros,range]=snapshot}
}
function placeTip(id,pointer){
 const l=by(L,id),e=at(id).find(has)||at(id).at(-1);
 const {x_coord,y_coord}=l.ADDR_CODES;
 $('tip').innerHTML=`<b>${l.name} · ${e.year} ${e.name}</b>${e.office}<br>${e.description}<br><span class="quiet">${y_coord.toFixed(2)}°N　${x_coord.toFixed(2)}°E　·　今地近似</span>`;
 float($('tip'),pointer.clientX+15,pointer.clientY+15)
}
function relatedPlaces(id,lesson=S){
 const events=lesson.timelineEvents||[],routes=lesson.routes||[],acts=lesson.acts||[];
 const set=new Set();
 for(const r of routes){
  if(r.from===id&&r.to!==id)set.add(r.to);
  else if(r.to===id&&r.from!==id)set.add(r.from);
 }
 if(set.size)return [...set];
 const own=events.filter(e=>e.locationId===id);
 if(!own.length)return [];
 const ownIds=new Set(own.map(e=>e.id));
 const actIdx=new Set();
 acts.forEach((a,i)=>(a.narrationSegments||[]).forEach(s=>{
  if((s.highlightEventIds||[]).some(x=>ownIds.has(x)))actIdx.add(i)
 }));
 if(!actIdx.size)return [];
 const actEventIds=new Set();
 for(const i of actIdx)for(const s of acts[i].narrationSegments||[]){
  for(const x of s.highlightEventIds||[])actEventIds.add(x);
  const loc=s.cameraAction&&s.cameraAction.focusLocationId;
  if(loc&&loc!==id)set.add(loc)
 }
 for(const eid of actEventIds){const e=events.find(v=>v.id===eid);if(e&&e.locationId!==id)set.add(e.locationId)}
 for(const r of routes)if(actEventIds.has(r.eventId)){
  if(r.from!==id)set.add(r.from);
  if(r.to!==id)set.add(r.to)
 }
 return [...set];
}
function showFocusBar(){
 const bar=$('mapFocus'),txt=$('mapFocusText');if(!bar||!txt)return;
 const l=by(L,focusPlace);if(!l){bar.hidden=true;return}
 const names=focusRelated.map(rid=>by(L,rid)?.name).filter(Boolean);
 const summary=names.length?`关联 ${names.length} 地 · ${names.slice(0,3).join('、')}${names.length>3?'…':''}`:'孤立地点 · 无直接路线';
 txt.innerHTML=`<b>${esc(l.name)}</b><span>${esc(summary)}</span>`;
 bar.hidden=false
}
function dropPlaceFocus(){
 if(!focusPlace)return;
 focusPlace=null;focusRelated=[];
 sandbox?.clearFocus();
 const bar=$('mapFocus');if(bar)bar.hidden=true
}
function applyPlaceFocus(id){
 const l=by(L,id);if(!l)return;
 focusPlace=id;focusRelated=relatedPlaces(id);
 if(sandbox)sandbox.focusPlace(id,focusRelated);
 else camera({focusLocationId:id,zoom:1.35});
 showFocusBar()
}
function clearFocusAndView(){
 if(!focusPlace)return;
 dropPlaceFocus();camera();render()
}
try{
 if(window.THREE&&THREE.OrbitControls&&document.createElement('canvas').getContext('webgl')){
  sandbox=createSandTable({host:$('world'),lesson:S,textureURL:assets[M.terrain]||SURFACE_URI,colors:C,pick:choose,preview:previewPlace,tip:placeTip,
   onFocusLost:()=>{focusPlace=null;focusRelated=[];const bar=$('mapFocus');if(bar)bar.hidden=true;render()},
   onBlank:(hadFocus)=>{if(focusPlace)clearFocusAndView();else if(hadFocus){camera();render()}}});
 }
}catch(error){console.warn('沙盘初始化失败，保留平面舆图',error)}
window.__chronolensDebug={relatedPlaces:(id,lesson)=>relatedPlaces(id,lesson),focus:()=>focusPlace,related:()=>focusRelated.slice(),sandbox:()=>sandbox&&sandbox.debug?sandbox.debug():null,project:(id)=>sandbox&&sandbox.project?sandbox.project(id):null,focusAt:(id,related)=>sandbox?sandbox.focusPlace(id,related):null};
if(!sandbox){
 $('world').className='';$('world').style.backgroundImage='url("'+asset(M.terrain)+'")';
 $('mapModes').innerHTML='<span class="quiet" title="此浏览器无法启用 WebGL">2D 兼容视图</span>'
}
function syncTable(){
 const visibleRoutes=new Set(),visibleLocations=new Set();
 if(focusPlace){
  for(const r of S.routes){visibleRoutes.add(r.id);visibleLocations.add(r.from);visibleLocations.add(r.to)}
  for(const l of L)visibleLocations.add(l.id);
  for(const rid of focusRelated)visibleLocations.add(rid)
 }else{
  const filtered=range||mode==='person'&&selection!==N[0]||mode==='place'||mode==='macro';
  for(const r of S.routes){
   const e=by(E,r.eventId);
   if(range?inRange(e.year)&&r.type!=='transfer':!filtered||has(e)||mode==='place'&&(r.from===selection.id||r.to===selection.id)){
    visibleRoutes.add(r.id);visibleLocations.add(r.from);visibleLocations.add(r.to)
   }
  }
  for(const l of L)if(!filtered||at(l.id).some(e=>has(e)||range&&inRange(e.year)))visibleLocations.add(l.id)
 }
 sandbox.update({visibleRoutes,visibleLocations,mode,playing,rate:speed,segment:seg.id,eventIds:ids,
  focus:focusPlace?{id:focusPlace,related:focusRelated}:null});
 $('focusYear').textContent=range?range.join(' – '):event()?event().year+' 年':''
}
function script(){
 $('acts').innerHTML=S.acts.map((a,i)=>`<button data-act="${i}" title="${a.fullTitle}" class="${seg.act===i?"current":""}"><i>0${i+1}</i><b>${a.category}</b>${a.title}${seg.act===i?ico('wave'):''}</button>`).join('');
 $('script').innerHTML=segments.filter(s=>s.act===seg.act).map(s=>`<div class="segment ${seg.id===s.id?'selected':''}" data-seg="${s.id}" tabindex="0">${s.text}<button class="cite" data-cite="${s.id}">CBDB 出处</button></div>`).join('');
 const active=document.querySelector(".selected");$('script').scrollTop=active.offsetTop-$('script').offsetTop;
 document.querySelector('[data-do="prev"]').disabled=seg.act===0;document.querySelector('[data-do="next"]').disabled=seg.act===S.acts.length-1
}
const speech=window.speechSynthesis;
let utterance=null, speechDeadline=0;
const audio=new Audio();let fallback=!M.audio;
if(M.audio){audio.src=asset(M.audio);audio.preload='auto';audio.onerror=()=>{fallback=true;if(playing)speak()}}
function syncAudio(){if(!fallback){audio.currentTime=pos/1000;audio.playbackRate=speed;audio.muted=!voice}}
function speak(){
 utterance=null;speech?.cancel();
 if(!fallback){
   syncAudio();
   if(playing&&audio.paused)audio.play().catch(err=>{if(err.name!=='AbortError'){fallback=true;speak()}});
   return
 }
 if(!voice||!speech||!playing)return;
 const offset=(pos-seg.start)/(seg.speechMs||seg.durationMs);
 if(offset>=1)return;
 let text=seg.text.slice(Math.floor(offset*seg.text.length)).replaceAll("万俟卨","莫其谢").replaceAll("郾","偃").replaceAll("〇","零");
 let msg=new SpeechSynthesisUtterance(text);msg.lang="zh-CN";
 const v=speech.getVoices().find(v=>v.localService&&/^zh[-_]CN/i.test(v.lang));if(v)msg.voice=v;
 msg.rate=speed*(seg.speechMs?clamp(seg.spokenChars*1000/seg.speechMs/3.95,.75,.85):clamp(seg.text.length*1000/seg.durationMs/3.95,.88,1.25));
 utterance=msg;
 speechDeadline=performance.now()+Math.max(seg.speechMs||0,seg.durationMs)*2/speed+3000;
 msg.onend=()=>{if(utterance===msg)utterance=null};
 msg.onerror=e=>{if(utterance!==msg)return;utterance=null;if(!['canceled','interrupted'].includes(e.error)&&playing){voice=false;controls();$('voice').textContent="无可用语音 · 字幕"}};
 speech.speak(msg)
}
function progress(){
 $('clock').innerHTML='<b>'+fmt(pos)+'</b> / '+fmt(total);$('progress').value=pos;
 $('progress').style.background='linear-gradient(90deg,var(--jade) '+pos/total*100+'%,#dad9cf 0)'
}
function controls(){
 if(!$('qa').hidden){$('play').innerHTML=ico('play');$('play').title='播放';progress();return}
 $('play').innerHTML=ico(playing?'pause':'play');$('play').title=playing?'暂停':'播放';$('voice').innerHTML=ico(voice?'voice':'mute')+(voice?'语音讲解':'仅字幕');progress()
}
function stop(){playing=false;sandbox?.play(false,speed);audio.pause();speech?.cancel();controls()}
function closeQA(){$('qa').hidden=true;$('script').hidden=false;document.querySelector('.transcript h2').innerHTML=ico('wave')+'同步讲稿';$('voice').dataset.do='voice';controls()}
function manual(){stop();$('tip').hidden=true;macros=[];persons=[];ids=[];range=null;dropPlaceFocus()}
function seek(value,continuous=false){
 dropPlaceFocus();pos=clamp(value,0,total);seg=segments.findLast(s=>s.start<=pos);mode='lesson';range=null;macros=[];ids=seg.highlightEventIds;persons=seg.highlightPersonIds;selection=event();closeQA();script();camera(seg.cameraAction);render();if(!continuous||fallback)speak();clock=performance.now()
}
function toggle(){if(playing)return stop();playing=true;seek(pos>=total?0:pos)}
setInterval(()=>{if(!playing)return;let t=performance.now();pos=fallback?pos+(t-clock)*speed:audio.currentTime*1000;clock=t;
 // Voices differ across platforms. Let an active sentence finish before moving on.
 if(fallback&&voice&&utterance&&t<speechDeadline&&pos>=seg.start+seg.durationMs){
   pos=seg.start+seg.durationMs-1;progress();return
 }
 if(pos>=total||!fallback&&audio.ended){pos=total;stop()}else if(pos>=seg.start+seg.durationMs)seek(pos,true);else progress()
},80)
$('progress').oninput=e=>seek(+e.target.value)
function camera(action){
 if(sandbox)return sandbox.flyTo(action)
 const w=$('mapArea').clientWidth,h=$('mapArea').clientHeight;
 zoom=action?.zoom||1;let [x,y]=action?point(by(L,action.focusLocationId),w,h):[0,0];
 pan=[w/2-x*zoom,h/2-y*zoom];transform()
}
function transform(){
 let w=$('mapArea').clientWidth,h=$('mapArea').clientHeight;pan=[clamp(pan[0],w*(1-zoom),0),clamp(pan[1],h*(1-zoom),0)];$('world').style.transform=`translate(${pan[0]}px,${pan[1]}px) scale(${zoom})`;
 $('scale').style.width=200/((M.bounds[2]-M.bounds[0])*93)*w*zoom+'px';$('scale').textContent='200 km'
}
function magnify(d,x=$('mapArea').clientWidth/2,y=$('mapArea').clientHeight/2){
 if(sandbox)return sandbox.magnify(d);
 let f=clamp(zoom*d,1,3)/zoom;zoom*=f;pan=[x-(x-pan[0])*f,y-(y-pan[1])*f];transform()
}
function point(l,w,h){const [west,south,east,north]=M.bounds;return [(l.ADDR_CODES.x_coord-west)/(east-west)*w,(north-l.ADDR_CODES.y_coord)/(north-south)*h]}
function drawMap(){
 if(sandbox)return syncTable()
 let w=$('mapArea').clientWidth,h=$('mapArea').clientHeight,xy=id=>point(by(L,id),w,h);
 let svg='<svg><defs>'+['blue','orange','gray'].map(k=>`<marker id="arr${k}" markerWidth="5" markerHeight="5" refX="4" refY="2.5" orient="auto"><path d="M0 0L5 2.5L0 5L1.4 2.5Z" fill="${C[k]}"/></marker>`).join('')+'</defs>';
 for(let [t,x,y,angle,c] of M.mapLabels){
 svg+=`<text transform="translate(${x*w} ${y*h}) rotate(${angle})" class="${M.regions.includes(t)?'kingdom':'mapLabel'}" style="fill:${c}" text-anchor="middle">${t}</text>`}
 const seen=new Set(),forced=range||mode==='person'&&selection!==N[0]||mode==='place'||mode==='macro';
 for(const r of S.routes){
 let e=by(E,r.eventId),sel=has(e),show=range?inRange(e.year)&&r.type!=='transfer':!forced||sel||mode==='place'&&(r.from===selection.id||r.to===selection.id);
 if(!show)continue;seen.add(r.from);seen.add(r.to);
 let [x,y]=xy(r.from),[X,Y]=xy(r.to),dx=X-x,dy=Y-y,dist=Math.hypot(dx,dy);
 const a=x+dx/2-dy*r.bend,b=y+dy/2+dx*r.bend,k=r.type==='return'?'orange':r.type==='advance'?'blue':'gray',col=C[k],sw=k==='gray'?1.7:sel?3.8:2.9;
 const path=`M${x},${y} Q${a},${b} ${X},${Y}`,q=.62,
 part=`M${x},${y} Q${x+(a-x)*q},${y+(b-y)*q} ${(1-q)**2*x+2*q*(1-q)*a+q*q*X},${(1-q)**2*y+2*q*(1-q)*b+q*q*Y}`;
 svg+=`<g fill="none" stroke-linecap="round"><path d="${path}" stroke="#fffaf0bb" stroke-width="${sw+2}"/><path d="${path}" stroke="${col}" stroke-width="${sw}" stroke-dasharray="${k==='orange'?'7 6':k==='gray'?'2 5':'none'}">${sel&&mode==='lesson'?`<animate attributeName="stroke-dasharray" from="0 ${dist*1.4}" to="${dist*1.4} ${dist*1.4}" dur="1.7s"/>`:''}</path>${dist>34?`<path d="${part}" stroke="${col}" stroke-opacity=".001" stroke-width="${sw}" marker-end="url(#arr${k})"/>`:''}</g>`
 }
 const focusSet=focusPlace?new Set([focusPlace,...focusRelated]):null;
 for(const l of L){
 const [x,y]=xy(l.id),[dx,dy]=l.labelOffset,events=at(l.id),on=events.some(has),active=on||!forced||seen.has(l.id)||range&&events.some(e=>inRange(e.year)),last=l.pulse,c=last||on&&event()?.color==='orange'?C.orange:l.neutral?'#686757':C.blue;
 const dimFocus=focusSet&&!focusSet.has(l.id);
 let f=w<530?13:16,ty=y+dy,tx=x+dx,label=l.name;
 
 if(w<525&&last){tx=x-16;ty=y+18}
 if(last&&on&&w<720){tx=x-13;ty=y+10}let left=tx<x;
 svg+=`<g data-place="${l.id}" tabindex="0" role="button" aria-label="${label}" class="hit" opacity="${dimFocus?.28:active?1:.28}">${last||on?`<circle class="halo" cx="${x}" cy="${y}" r="12" fill="${c}" opacity=".3"/>`:''}
 <circle cx="${x}" cy="${y}" r="${on?8:last?7:5.2}" fill="white" stroke="${c}" stroke-width="2"/><circle cx="${x}" cy="${y}" r="${on?5:last?4.5:3}" fill="${c}"/>
 ${on?`<rect x="${tx-(left?label.length*f+5:5)}" y="${ty-f/2-6}" rx="4" width="${label.length*f+10}" height="${f+10}" fill="${c}"/>`:''}
 <text class="place" x="${tx}" y="${ty}" dominant-baseline="central" text-anchor="${left?'end':'start'}" style="font-size:${f}px;${on?'stroke:none;fill:white':''}">${label}</text></g>`
 }
 $('world').innerHTML=svg+'</svg>';transform();
 $('focusYear').textContent=range?range.join(' – '):event()?event().year+' 年':''
}

function network(){
 const w=$('network').clientWidth,h=$('network').clientHeight,cx=w*.5,cy=h*.48,R=Math.min(w*.395,h*.39),size=clamp(R/134,.67,1.28);
 const active=n=>n===N[0]|| (range?n.activeYears[0]<=range[1]&&n.activeYears[1]>=range[0]:!['place','macro'].includes(mode)||persons.includes(n.id));
 let rings=[.62,1,1.13].map(k=>`<ellipse cx="${cx}" cy="${cy}" rx="${(w*.365)*k}" ry="${h*.373*k}" stroke="#dbd4c4" stroke-dasharray="${k==1?'3 4':'1 4'}" fill="none"/>`).join('');
 let links='',nodes='';
 N.forEach(n=>{
 if(!active(n))return;
 let idx=n.slot,a=(idx-1)*Math.PI/4-Math.PI/2;
 let x=n===N[0]?cx:cx+w*.367*Math.cos(a),y=n===N[0]?cy:cy+h*.367*Math.sin(a);
 const sel=persons.includes(n.id)||selection===n&&mode==='person',dim=persons.length&&!sel&&n!==N[0],c=C[n.color],r=(n===N[0]?39:16+n.weight*1.35)*size;
 if(n!==N[0])links+=`<path d="M${cx} ${cy}L${x} ${y}" stroke="${c}" stroke-dasharray="${n.color==='orange'?'6 5':'none'}" stroke-width="${sel?3:1.9}" opacity="${dim?.2:.9}"/>`;
 nodes+=`<g tabindex="0" role="button" aria-label="${n.name}" data-person="${n.id}" class="hit" opacity="${dim?.46:1}">
 <circle cx="${x}" cy="${y}" r="${r+3}" fill="#fffefa" stroke="${c}" stroke-width="${sel?3:1.8}"/>
 ${sel||n===N[0]?`<circle cx="${x}" cy="${y}" r="${r+7}" fill="none" stroke="${c}" stroke-opacity=".38"/>`:''}
 <defs><pattern id="face${n.sprite}" width="1" height="1" viewBox="${n.sprite%3} ${Math.floor(n.sprite/3)} 1 1"><image href="${asset(M.portraitSheet)}" width="3" height="3"/></pattern></defs>
 <circle cx="${x}" cy="${y}" r="${r}" fill="url(#face${n.sprite})"/>
 ${n===N[0]?`<rect x="${cx-27}" y="${cy+r-6}" width="54" height="25" rx="5" fill="${C.ink}"/>`:''}
 <text x="${x}" y="${y+r+(n===N[0]?12:20)}" class="netLabel" style="${n===N[0]?'stroke:none;fill:white;font-size:18px':''}" text-anchor="middle">${n.name}</text></g>`
 })
 $('network').innerHTML='<svg>'+rings+links+nodes+'</svg>';$('count').textContent=N.filter(active).length+' 人'
}
function timeline(){
 const w=$('chart').clientWidth,h=$('chart').clientHeight,left=36,end=w-26,W=end-left,ht=h<205?21:25;
 const stops=M.scaleStops;
 function piece(val,k){
 let i=clamp(stops.findIndex(p=>p[k]>=val),1,stops.length-1);if(val>stops.at(-1)[k])i=stops.length-1;
 let a=stops[i-1],b=stops[i];return a[1-k]+(b[1-k]-a[1-k])*(val-a[k])/(b[k]-a[k])
 }
 let x=y=>left+piece(y,0)*W;unscale=px=>E.find(e=>Math.abs(X(e)-px)<5)?.year??Math.round(piece(clamp((px-left)/W,0,1),1));
 let top=h<205?76:86,bottom=h-31,mid=(top+bottom)/2,Y=i=>mid-(bottom-top)*i/10;
 let X=e=>x(e.year)+W*(e.xOffset||0);
 const rect=(x,y,w,h,fill,r=0)=>`<rect x="${x}" y="${y}" width="${Math.max(0,w)}" height="${h}" fill="${fill}" rx="${r}"/>`;
 const label=(x,y,t,c='#646861',an='middle',more='')=>`<text x="${x}" y="${y}" fill="${c}" text-anchor="${an}" ${more}>${t}</text>`;
 let out='<svg><defs><linearGradient id="fill"><stop stop-color="#0072b2" stop-opacity=".2"/><stop offset="1" stop-color="#0072b2" stop-opacity=".05"/></linearGradient></defs>';
 const colors={blue:'#dbeaf3',orange:'#f7e3cf',gray:'#e9e6dc'};
 out+=label(12,17,'时代背景','#4c574f','start','font-weight="bold"')
 const names=H.map(m=>w<550?m.compact:m.abbr);
 let starts=[.104,.239,.374,.509,.644,.779,.864,.946,1.036];if(w<500)starts=[.144,.259,.374,.489,.604,.72,.83,.934,1.052]
 if(H.length!==8)starts=Array.from({length:H.length+1},(_,i)=>.14+.89*i/H.length);
 H.forEach((m,i)=>{
 let z=left+starts[i]*W,bw=(starts[i+1]-starts[i])*W-2,hot=macros.includes(m.id),c=C[m.color];
 const begin=x(m.start)+(i===6?W*.063:0),finish=m.end===m.start?begin+Math.max(4,W*.022):x(m.end);
 out+=rect(begin,ht+4,finish-begin,hot?5:3,hot?c:colors[m.color],1);
 out+=`<g data-macro="${m.id}" tabindex="0" class="hit">${rect(z,0,bw,ht,hot?c:colors[m.color],4)}${label(z+bw/2,ht/2+5,names[i],hot?'white':'#574a39')}${hot?rect(z,ht,bw,3,c):''}</g>`
 })
 out+=label(12,ht+24,'战功与官阶指数','#4c574f','start','font-weight="bold"')+label(w*.56,ht+24,w<500?'分段年轴':'分段年轴  ·  1127 年后展开','#827f74','middle');
 for(let i of [5,0,-5])out+=label(24,Y(i)+4,i>0?'+'+i:i,'#76766d','end')+`<path d="M${left} ${Y(i)}H${end}" stroke="#d8d6cd" stroke-dasharray="${i?'3 4':'none'}"/>`;
 for(let y=M.years[0];y<=M.years[1];y++){
 out+=rect(x(y),bottom+6,1,4,'#b9b8af');
 if((w<500?M.compactTicks:M.ticks).includes(y))out+=label(x(y),h-4,y)
 }
 for(let i=1;i<E.length;i++){
 let e=E[i],p=E[i-1],a=X(p),b=X(e),y=Y(p.index),z=Y(e.index),col=p.index<0?C.orange:p.color==='gray'?C.gray:C.blue;
 out+=rect(a,Math.min(mid,y),b-a,Math.abs(mid-y),p.index<0?'#d55e0022':'#0072b21b');
 out+=`<path d="M${a} ${y}H${b}" fill="none" stroke="${col}" stroke-width="2.6"/><path d="M${b} ${y}V${z}" stroke="${e.index<0?C.orange:C.blue}" stroke-width="2.6"/>`
 }
 if(range){
   const rStart=x(range[0]), rEnd=Math.max(x(range[1]),...E.filter(e=>inRange(e.year)).map(X));
   out+=rect(left,top-17,rStart-left,bottom-top+26,'#fffefaba')+rect(rEnd,top-17,end-rEnd,bottom-top+26,'#fffefaba')+rect(rStart-3,top-17,rEnd-rStart+6,bottom-top+26,'#0072b211')
 }
 E.forEach((e,i)=>{
 let a=X(e),b=Y(e.index),c=C[e.color],hot=has(e)||range&&inRange(e.year);
 out+=`<g tabindex="0" class="hit" data-id="${e.id}" role="button" aria-label="${e.year} ${e.name}" opacity="${range&&!inRange(e.year)?.38:1}">`;
 if(hot)out+=`<path d="M${a} ${top-6}V${bottom+9}" stroke="${c}" stroke-dasharray="3 3" opacity=".55"/><circle cx="${a}" cy="${b}" r="10" fill="${c}30" stroke="${c}"/>`;
 out+=`<circle cx="${a}" cy="${b}" r="8" fill="transparent"/><g stroke="white" stroke-width="1.6" fill="${c}">${['orange','green'].includes(e.color)?`<rect x="${a-5}" y="${b-5}" width="10" height="10" transform="rotate(${e.color=='orange'?45:0} ${a} ${b})"/>`:`<circle cx="${a}" cy="${b}" r="${hot?6:5}"/>`}</g>`;
 const labels=E.map(e=>e.annotation);
 if(labels[i]&&!(h<210&&[4,6].includes(i))&&!(w<500&&[4,13].includes(i))){
 let [t,u,v]=labels[i];if(w<480&&i===6)u=-27;out+=label(a+u,b+v,t,hot||i>10?c:'#4a5556','middle','style="paint-order:stroke;stroke:#fffefa;stroke-width:3px"')
 }
 out+='</g>'
 })
 $('chart').innerHTML=out+'<rect id="brushBox" width="0" y="'+(ht+2)+'" height="'+(h-ht-6)+'" fill="#0072b21f" stroke="#0072b2" pointer-events="none"/></svg>';
 $('brushHint').innerHTML=range?range.join(' – ')+' ×':ico('brush')+'拖拽刷选年份';$('brushHint').className=range?'filter':''
}

function inspect(){
 const n=selection,e=event(),p=M.poems[mode==='home'||seg.act<3?0:1],person=N.includes(n);
 let html='',detail='',chips='';
 if(person){
 const hero=n===N[0];
 html=`<div class="profile">${profile(n)}<div><h3>${n.name} <small>${n.activeYears.join(' — ')}${hero?'':' · 交集'}</small></h3>${hero?'字'+M.ALTNAME_DATA.c_alt_name_chn+' · '+M.nativePlace+'人 · ':''}${n.role}</div></div>`;
 detail=n.description;
 if(!hero)chips='<div class="chips">'+E.filter(has).map(e=>`<button data-id="${e.id}">${e.year} ${e.name}</button>`).join('')+'</div>'
 }else if(mode==='range'||mode==='macro'){
 html='<h3>'+n.name+'</h3>';detail=n.description;
 chips='<div class="chips">'+E.filter(has).map(e=>`<button data-id="${e.id}">${e.year} ${e.name}</button>`).join('')+'</div>'
 }else if(e){
 const l=by(L,e.locationId);
 html=`<h3 style="color:${C[e.color]}">${e.name}<small>${e.year} 年 · ${l.name}</small></h3><div class="quiet">${l.modern}　｜　${e.office}</div>`;
 detail=e.description;chips='<div class="chips">'+at(l.id).filter(v=>v!==e).map(v=>`<button data-id="${v.id}">${v.year} ${v.name}</button>`).join('')+'</div>'
 }
 $('inspector').innerHTML=html+'<p>'+detail+'</p>'+chips+`<blockquote>${p.line}<small>—— ${p.title}</small></blockquote>`;$('inspector').scrollTop=0
}
function render(){drawMap();timeline();network();inspect()}
function filterEvents(es){
 ids=es.map(e=>e.id);persons=[...new Set(es.flatMap(e=>e.personIds))];selection=es[0]
}
function choose(id){
 manual();let n=by(N,id),e=by(E,id),l=by(L,id),m=by(H,id);
 if(n){mode='person';selection=n;if(n!==N[0]){persons=[id];ids=edges.find(r=>r.target===id).eventIds}}
 if(e){mode='event';filterEvents([e]);macros=H.filter(m=>m.start<=e.year&&m.end>=e.year).map(m=>m.id)}
 if(l){mode='place';filterEvents(at(id).reverse());selection=l;applyPlaceFocus(id);render();return}
 if(m){mode='macro';filterEvents(E.filter(e=>e.year>=m.start&&e.year<=m.end));selection=m;macros=[id]}
 camera(e&&sandbox?{focusLocationId:e.locationId,zoom:1.22}:null);render()
}
function selectRange(a,b){
 manual();mode='range';range=[Math.min(a,b),Math.max(a,b)];filterEvents(E.filter(e=>inRange(e.year)));macros=H.filter(m=>m.start<=range[1]&&m.end>=range[0]).map(m=>m.id);
 selection={name:range.join(' — ')+' 年',description:ids.length?'区间内有 '+ids.length+' 个事件。点击下方条目查看官职和史料。':'这段时间没有已收录的事件。拖选其他年份或重置视图。'};camera();render()
}
function reset(){manual();mode='home';selection=N[0];ids=seg.highlightEventIds;camera();closeQA();render()}
function modal(title,html){
 stop();$('modalTitle').textContent=title;$('modalBody').innerHTML=html;document.querySelector('dialog').showModal();$('modalBody').scrollTop=0
}
function source(s){
 let n=s?by(E,s.highlightEventIds[0]):selection,e=s?n:event();
 const person=N.includes(n),hero=n===N[0],l=e&&by(L,e.locationId);
 let raw=hero?{BIOG_MAIN:M.BIOG_MAIN,ALTNAME_DATA:M.ALTNAME_DATA,BIOG_ADDR_DATA:M.BIOG_ADDR_DATA}:person?{...edges.find(r=>r.target===n.id).record,type:n.role,activeYears:n.activeYears}:H.includes(n)?{MACRO_HISTORY:n}:!s&&mode==='range'?E.filter(has).map(v=>v.record):{...e?.record,ADDR_CODES:l?.ADDR_CODES};
 if(s&&s.citation.source.includes('BIOG_MAIN'))raw={BIOG_MAIN:M.BIOG_MAIN,...raw};
 if(s&&s.citation.source.includes('ASSOC'))raw.links=edges.filter(r=>s.highlightPersonIds.includes(r.target)).map(r=>r.record)
 const fact=s?s.citation.rawFact:person||H.includes(n)||mode==='range'?n.description:e.description;
 const label=s?esc(s.citation.source)+' · '+esc(s.citation.recordId):'课程示意数据';
 const link=s?.citation.url?.startsWith('https://')?`<p><a href="${esc(s.citation.url)}" target="_blank" rel="noopener noreferrer">查看来源 ↗</a></p>`:'';
 modal("资料说明 · "+esc(n.name),`<b>${label}</b><p>${esc(fact)}</p>${s?.citation.flags?.length?esc(s.citation.flags.join("、")):""}${link}<details><summary>课件字段映射（非史料原文）</summary><pre>${esc(JSON.stringify(raw,null,2))}</pre></details><p class="quiet">${esc(M.disclaimer)}</p>`)
}
function info(){
 modal('课程信息',`<h3>${M.title}</h3><p>${M.prompt}</p><p>${S.acts.map((a,i)=>fmt(segments.find(s=>s.act===i).start)+'　'+a.fullTitle).join('<br>')}</p><b>课堂操作</b><p>点击幕名或讲稿定位，空格播放或暂停。内置本地合成中文旁白，按段同步播放。沙盘左键旋转、右键平移、滚轮缩放。俯视模式可直接拖移。悬停城池预览关联，点击锁定，时间轴拖选年份，双击清除。问答由离线预设与课程检索模拟。</p><b>资料说明</b><p>${M.disclaimer} 头像为 AI 插画。传记的朱仙镇记述与后世风波亭故事均作了来源区分。</p><a href="${M.sourceUrl}" target="_blank">《宋史·岳飞传》</a> · <a href="https://cbdb.hsites.harvard.edu/download-cbdb-standalone-database" target="_blank">CBDB</a> · <a href="https://www.naturalearthdata.com/downloads/10m-physical-vectors/" target="_blank">Natural Earth</a> · <a href="https://registry.opendata.aws/terrain-tiles/" target="_blank">Mapzen Terrain Tiles</a><p>地貌为现代地形，黄河南流、宋金分界和足迹为教学示意。</p><button data-do="export" class="source">下载课程 Schema ↓</button>`)
}
function matchQuestion(questions,text,entities){
 const clean=s=>s.replace(/[\s？?。！!]+/g,'');
 const input=clean(text);
 if(!input)return;
 const exact=questions.find(q=>clean(q.question)===input);
 if(exact)return exact;
 // A name alone should route to its information card, never a preset.
 const ignored=new Set(['为什么','为何','怎么','什么','如何','哪里','谁','哪年','何时','什么时候','哪里人','人物','原因','影响','结果','经历','生平','故事','关系','评价','介绍','讲讲','请问','结局','情况','哪个','怎么样','什么意思','有什么',...entities.map(n=>clean(n.name))]);
 const named=entities.some(n=>input.includes(clean(n.name)));
 const counts=new Map();
 for(const q of questions)for(const key of new Set(q.pattern.split('|').map(clean)))counts.set(key,(counts.get(key)||0)+1);
 let best,score=0;
 for(const q of questions){
  const keys=new Set(q.pattern.split('|').map(clean));
  let points=0;
  for(const key of keys)if(key&&(key.length>=2||named)&&counts.get(key)===1&&!ignored.has(key)&&input.includes(key))points+=key.length;
  if(points>score){best=q;score=points}
  else if(points===score)best=undefined;
 }
 return best
}
function qa(text,preset){
 manual();$('qa').hidden=false;$('script').hidden=true;$('question').value='';
 let q=preset||matchQuestion(S.questions,text,[...N,...L]),ans='';
 if(q){mode='qa';selection=by(E,q.eventId);ids=[q.eventId];macros=q.macroIds;persons=q.personIds;ans=q.answer;camera();render()}
 else if(text){
 const item=[...N.slice(1),...L,...E,N[0]].find(n=>text.includes(n.name)||n.year&&text.includes(n.year));
 if(item){choose(item.id);ans=item.description||event().description}
 else{reset();qa('');$('qa').insertAdjacentHTML('afterbegin','<p>课程里暂时没有这条记录。可以输入人名、地名或年份继续查找。</p>');return}
 }
 document.querySelector('.transcript h2').innerHTML=ico('spark')+'AI 助教';$('voice').innerHTML='返回讲稿 '+ico('close');$('voice').dataset.do='back';
 $('qa').innerHTML=(text?'<b>'+esc(text)+'</b><p>'+esc(ans)+'</p>':'')+'<div class="quiet">课堂提问 · 离线模拟</div>'+S.questions.map((v,i)=>`<button data-q="${i}">${esc(v.question)}</button>`).join('');$('qa').scrollTop=0
}
const actions={
 prev:()=>seek(segments.find(s=>s.act===seg.act-1).start),next:()=>seek(segments.find(s=>s.act===seg.act+1).start),
 play:toggle,voice:()=>{voice=!voice;controls();speak()},rate:()=>{speed=speed===1?1.25:speed===1.25?1.5:1;$('rate').textContent=(speed===1?'1.0':speed)+'×';sandbox?.play(playing,speed);speak()},
 qa:()=>qa(''),back:()=>{closeQA();script()},source:()=>source(),info,close:()=>document.querySelector('dialog').close(),
 export:()=>{let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(S,null,2)],{type:'application/json'}));a.download='lesson.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)},
 clear:reset,reset,full:async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}catch{modal('全屏提示','当前窗口不支持网页全屏，请在桌面浏览器使用 F11。')}},
 plan:()=>sandbox.toggleMode(true),perspective:()=>sandbox.toggleMode(false),fit:()=>{if(focusPlace)clearFocusAndView();else camera()},focusReset:clearFocusAndView,plus:()=>magnify(1.25),minus:()=>magnify(.8)
};
document.querySelector('form').onsubmit=e=>{e.preventDefault();qa($('question').value.trim())};
let blockClick=false;
const pick='[data-person],[data-place],[data-id],[data-macro]';
document.addEventListener('click',e=>{
 if(blockClick){blockClick=false;return}
 const t=e.target.closest('button,[data-seg],'+pick);if(!t)return;const d=t.dataset;
 if(d.do)return actions[d.do]();
 if(d.act)return seek(segments.find(s=>s.act===+d.act).start);
 if(d.cite)return source(by(segments,d.cite));
 if(d.seg)return seek(by(segments,d.seg).start);
 if(d.q!==undefined){const q=S.questions[d.q];if(q)return qa(q.question,q)}
 if(d.help){showHelp(t);return}
 if(t.matches(pick))choose(d.person||d.place||d.id||d.macro)
})
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){
  $('help').hidden=true;
  if(focusPlace&&!document.querySelector('dialog[open]'))clearFocusAndView()
 }
 if(e.target.matches('button,input')||document.querySelector('dialog[open]'))return;
 if(e.key==='Enter'&&e.target.matches(pick+',[data-seg]'))e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))
 if(e.code==='Space'){e.preventDefault();toggle()}
})
function float(el,x,y){
 el.hidden=false;el.style.left=clamp(x,6,innerWidth-el.offsetWidth-8)+'px';el.style.top=clamp(y,6,innerHeight-el.offsetHeight-8)+'px'
}
function showHelp(t){
 let b=t.getBoundingClientRect();$('help').innerHTML='<strong>视觉编码说明</strong>'+(t.dataset.help==='map'&&sandbox?[
 ['ADDR_CODES.x_coord / y_coord','经纬度定位。悬停光柱预览，点击联动，俯视可读坐标。'],
 ['timelineEvents.index','光柱越高，事件指数的绝对值越大。未选中时取该地最大值。'],
 ['routes.type / eventId','蓝色实线为北伐，橙色虚线为班师，灰色点线为早期足迹。棕色虚线示意宋金分界。'],
 ['沙盘操作','左键旋转，右键平移，滚轮缩放。点击地点聚焦并展示关联地点，Esc 或点击空白处恢复全局。浮雕经艺术夸张，河道与分界为示意。']
 ]:S.visualEncodingGuide[t.dataset.help]).map(([k,v])=>'<b>'+k+'</b>'+v).join('');float($('help'),b.right-330,b.bottom+6)
}
document.addEventListener('pointerover',e=>{
 const t=e.target.closest('[data-help]');if(t)showHelp(t);else if(!e.target.closest('#help'))$('help').hidden=true
})
document.addEventListener('pointermove',e=>{
 if(sandbox&&$('world').contains(e.target))return;
 const t=e.target.closest(pick);$('tip').hidden=true;if(!t||brush||drag||t.tagName==='BUTTON')return;
 const d=t.dataset,l=by(L,d.place),n=by(N,d.person),v=l?at(l.id).at(-1):by(E,d.id),m=by(H,d.macro);
 $('tip').innerHTML=v?`<b>${l?l.name+' · ':''}${v.year} ${v.name}</b>${v.office}<br>${v.description}`:n?`<b>${n.name} · ${n.role}</b>${n.activeYears.join(' — ')}<br>${n.description}`:`<b>${m.name} · ${[...new Set([m.start,m.end])].join(' — ')}</b>${m.description}`;float($('tip'),e.clientX+14,e.clientY+16)
})
$('chart').onpointerdown=e=>{
 if(e.target.closest('[data-macro]'))return;stop();let x=e.clientX-$('chart').getBoundingClientRect().left;brush={x,now:x}
}
$('chart').ondblclick=reset;
$('mapArea').onpointerdown=e=>{if(!sandbox&&!e.target.closest('button'))drag={x:e.clientX,y:e.clientY,p:pan}}
$('mapArea').onwheel=e=>{if(sandbox)return;e.preventDefault();const b=$('mapArea').getBoundingClientRect();magnify(e.deltaY>0?.88:1.14,e.clientX-b.x,e.clientY-b.y)}
window.addEventListener('pointermove',e=>{
 if(brush){
 brush.now=clamp(e.clientX-$('chart').getBoundingClientRect().left,0,$('chart').clientWidth);let a=Math.min(brush.x,brush.now),b=Math.max(brush.x,brush.now);
 $('brushBox').setAttribute('x',a);$('brushBox').setAttribute('width',b-a);$('brushHint').textContent=unscale(a)+' – '+unscale(b)
 }
 if(drag){let dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.hypot(dx,dy)>4){drag.moved=true;$('world').style.transition='none';pan=[drag.p[0]+dx,drag.p[1]+dy];transform()}}
})
window.addEventListener('pointerup',()=>{
 if(brush){if(Math.abs(brush.now-brush.x)>4){blockClick=true;selectRange(unscale(brush.x),unscale(brush.now))}else{$('brushBox').setAttribute('width',0);$('brushHint').textContent=range?range.join(' – ')+' ×':'拖拽刷选年份'}brush=null}
 if(drag){blockClick=drag.moved;$('world').style.transition='';drag=null}
 setTimeout(()=>blockClick=false,0)
})
window.addEventListener('pointercancel',()=>{brush=drag=null;timeline()})
window.addEventListener('resize',render);window.addEventListener('pagehide',()=>speech?.cancel());
script();controls();render()
}
renderLesson(DEMO_LESSON_SCHEMA);

