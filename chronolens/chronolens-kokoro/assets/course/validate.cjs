// node validate.cjs [lesson.json]
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const source=process.argv[2]||path.join(__dirname,'lesson.js');
const S=JSON.parse(fs.readFileSync(source,'utf8').replace(/^\s*const\s+DEMO_LESSON_SCHEMA\s*=\s*/,'').replace(/;\s*$/,''));
const {meta:m,locations:L,timelineEvents:E,socialNetwork:{nodes:N,edges},routes,acts,questions,macroHistory:H}=S;
const rows=acts.flatMap(a=>a.narrationSegments), ids=items=>new Set(items.map(x=>x.id));
const events=ids(E),people=ids(N),places=ids(L),macros=ids(H);
const all=[...E,...N,...L,...H,...routes,...acts,...rows];
assert(all.every(x=>x.id&&/^[a-z0-9_]+$/i.test(x.id))&&ids(all).size===all.length,'IDs must be unique');
assert(ids(rows).has(m.initialSegment));
assert(m.scaleStops.every(([year,pos],i,stops)=>i===0||year>stops[i-1][0]&&pos>stops[i-1][1]));
assert(m.scaleStops.at(-1)[1]===1&&m.scaleStops[0][1]===0);
assert.equal(rows.reduce((sum,s)=>sum+s.durationMs,0),m.durationMs);
for(const s of rows){
 assert(s.durationMs>0&&s.text&&s.citation.source&&s.citation.recordId&&s.citation.rawFact,s.id);
 assert(places.has(s.cameraAction.focusLocationId)&&s.cameraAction.zoom>=1,s.id);
 assert(s.highlightEventIds.length&&s.highlightEventIds.every(id=>events.has(id)),s.id);
 assert(s.highlightPersonIds.every(id=>people.has(id)),s.id)
}
for(const l of L){
 const {x_coord:x,y_coord:y}=l.ADDR_CODES,[w,s,e,n]=m.bounds;
 assert(w<=x&&x<=e&&s<=y&&y<=n&&E.some(t=>t.locationId===l.id),l.id)
}
for(const [i,e] of E.entries()){
 assert(e.index>=-5&&e.index<=5&&(!i||e.year>=E[i-1].year),e.id);
 assert(e.personIds.every(id=>people.has(id))&&places.has(e.locationId),e.id);
 assert.equal(e.record.POSTED_TO_ADDR_DATA.c_addr_id,L.find(l=>l.id===e.locationId).ADDR_CODES.c_addr_id);
}
for(const r of routes){
 assert(places.has(r.from)&&places.has(r.to)&&events.has(r.eventId),r.id);
 const e=E.find(v=>v.id===r.eventId);
 assert.equal(r.type==='return'?r.from:r.to,e.locationId,r.id)
}
assert(N.length<=9&&N.length===edges.length+1&&N[0].c_personid===m.BIOG_MAIN.c_personid);
for(const n of N.slice(1)){
 const edge=edges.find(l=>l.source===N[0].id&&l.target===n.id);
 assert(edge&&edge.eventIds.every(id=>events.has(id)),n.id);
 assert(edge.eventIds.every(id=>{let e=E.find(x=>x.id===id);return e.personIds.includes(n.id)&&e.year>=n.activeYears[0]&&e.year<=n.activeYears[1]}),n.id)
}
for(const q of questions){
 new RegExp(q.pattern);
 assert(q.personIds.every(id=>people.has(id))&&q.macroIds.every(id=>macros.has(id))&&events.has(q.eventId))
}
console.log('PASS',acts.length,'acts,',rows.length,'segments,',m.durationMs,'ms,',L.length,'locations,',E.length,'events,',N.length,'people');
