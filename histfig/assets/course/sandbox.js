"use strict";
// All scene objects live in this renderer. The lesson is read-only.
function createSandTable({host,lesson,textureURL,colors,pick,preview,tip,onFocusLost,onBlank}){
 const T=THREE, V=T.Vector3, rad=Math.PI/180, el=id=>document.getElementById(id);
 const {meta,locations,timelineEvents:events,routes}=lesson;
 const [west,south,east,north]=meta.bounds, W=16.4,D=9.95;
 const at=(u,v,h=0)=>new V((u-.5)*W,h,(v-.5)*D);
 const geo=(x,y,h=0)=>at((x-west)/(east-west),(north-y)/(north-south),h);
 const points=new Map(locations.map(l=>[l.id,geo(l.ADDR_CODES.x_coord,l.ADDR_CODES.y_coord)]));
 const clamp=T.MathUtils.clamp,lerp=T.MathUtils.lerp;
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(20,1,.6,160);
 const renderer=new T.WebGLRenderer({alpha:true,antialias:true,powerPreference:'low-power'});
 renderer.setPixelRatio(clamp(devicePixelRatio,1.7,2.5));
 const canvas=renderer.domElement;canvas.setAttribute('aria-label','立体历史沙盘，左键旋转，右键平移，滚轮缩放');
 const labels=document.createElement('div');
 labels.className='cityLayer';host.replaceChildren(canvas,labels);host.classList.add('tableView');
 const controls=new T.OrbitControls(camera,host);
 controls.enableDamping=false;controls.rotateSpeed=.55;controls.zoomSpeed=1.1;controls.panSpeed=.95;
 controls.screenSpacePanning=false;controls.minPolarAngle=.00001;controls.maxPolarAngle=73*rad;
 const table=new T.Group();scene.add(table);
 const basic=(color,props={})=>new T.MeshBasicMaterial({color,...props});
 function mesh(geometry,material,parent=table){
  const obj=new T.Mesh(geometry,material);parent.add(obj);return obj
 }
 function paintTexture(w,h,paint){
  const c=document.createElement('canvas');c.width=w;c.height=h;paint(c.getContext('2d'),w,h);
  const tex=new T.CanvasTexture(c);tex.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());return tex
 }
 let seed=385;
 function random(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
 function box(extra,depth,y,color){
  const mats=[color,color,'#eae3d2',color,color,color].map((v,i)=>basic(v));
  mats[0].color.multiplyScalar(.87);mats[1].color.multiplyScalar(.82);
  const slab=mesh(new T.BoxGeometry(W+extra,depth,D+extra),mats);slab.position.y=y;return slab
 }
 box(.12,.12,-.46,'#876642');box(.09,.27,-.265,'#cdb48c');box(.11,.04,-.137,'#a47e4d');box(.085,.115,-.071,'#eae3d2');
 const shade=paintTexture(1024,640,(g,w,h)=>{
  g.shadowColor='#382b19';g.shadowBlur=38;g.fillStyle='#47341c';g.fillRect(72,54,w-144,h-108);
 });
 const shadow=mesh(new T.PlaneGeometry(W*1.16,D*1.21),basic(0xffffff,{map:shade,transparent:true,opacity:.37,depthWrite:false}));
 shadow.rotation.x=-Math.PI/2;shadow.position.set(.07,-.56,.12);
 const base=mesh(new T.PlaneGeometry(W,D),basic('#eae3d2',{polygonOffset:true,polygonOffsetFactor:.7,polygonOffsetUnits:1}));base.rotation.x=-Math.PI/2;
 const art=new Image();art.onload=()=>{
  const texture=paintTexture(2048,1240,(g,w,h)=>{
   g.fillStyle='#eae3d2';g.fillRect(0,0,w,h);
   g.globalAlpha=.95;g.drawImage(art,0,0,w,h);g.globalAlpha=1;
   const wash=g.createRadialGradient(w*.48,h*.5,h*.26,w*.5,h*.5,w*.59);
   wash.addColorStop(0,'#fff3c900');wash.addColorStop(.72,'#ba904509');wash.addColorStop(1,'#82562c48');
   g.fillStyle=wash;g.fillRect(0,0,w,h);
   for(let i=0;i<29000;i++){
    g.fillStyle=random()>.5?'#81531d14':'#fff9c931';
    g.fillRect(random()*w,random()*h,1+random()*8,1+random())
   }
   // The eastern section of the front follows the Huai. The western section is schematic.
   const frontier=[[106.8,34.15],[107.6,33.84],[108.4,33.55],[109.5,33.32],[110.6,32.95],[111,33.13],[111.7,32.78],[112.5,32.64],[113.35,32.41],[114,32.4],[114.7,32.5],[115.6,32.46],[116.7,32.65],[117.4,32.94],[118.15,33.23],[118.8,33.53],[119.6,33.87],[120,34.06]];
   g.strokeStyle='#916c48';g.setLineDash([15,10]);g.lineWidth=4;g.beginPath();
   for(const [x,y] of frontier)g.lineTo((x-west)/(east-west)*w,(north-y)/(north-south)*h-8);
   g.stroke();g.setLineDash([]);
   for(const n of [8,16]){
    g.lineWidth=n==8?4:1.5;g.strokeStyle='#8e713da6';g.strokeRect(n,n,w-2*n,h-2*n)
   }
   g.fillStyle='#715d39aa';
   for(let i=0;i<80;i++)for(let y of [17,h-17-(i%5?5:12)])g.fillRect(18+i*(w-36)/80,y,2,i%5?5:12)
  });
  base.material.map=texture;base.material.color.set(0xffffff);base.material.needsUpdate=true;
  relief.material.map=texture;relief.material.needsUpdate=true;host.dataset.ready='true';invalidate()
 };
 // Build irregular triangular facets from the same elevation tiles as the course map.
 const {nx,ny,samples}=RELIEF,bytes=atob(samples),verts=[],uv=[],indices=[],vertexColors=[];
 for(let j=0;j<=ny;j++)for(let i=0;i<=nx;i++){
  let u=(i+(i&&i<nx?(random()-.5)*.68:0))/nx,v=(j+(j&&j<ny?(random()-.5)*.68:0))/ny;
  let p=at(u,v),h=bytes.charCodeAt(j*(nx+1)+i)/255;
  let x=u*(east-west)+west,y=north-v*(north-south);
  let factor=x<111&&y<34.6?1.16:x<114.6&&y>34.8?1.12:.54;
  h*=factor*(.84+random()*.36)*Math.min(1,i/2,(nx-i)/2,j/2,(ny-j)/2);
  for(const c of points.values())h*=clamp((p.distanceTo(c)-.18)/.47,0,1);
  verts.push(p.x,h+.009,p.z);uv.push(u,1-v);
  if(i&&j){const d=j*(nx+1)+i,b=d-nx-1,a=b-1,c=d-1;
   const tri=random()<.5?[a,c,b,b,c,d]:[a,c,d,a,d,b];
   for(let k of [0,3])if(tri.slice(k,k+3).some(t=>verts[3*t+1]>.055))indices.push(...tri.slice(k,k+3))
  }
 }
 const grid=new T.BufferGeometry();
 grid.setAttribute('position',new T.Float32BufferAttribute(verts,3));grid.setAttribute('uv',new T.Float32BufferAttribute(uv,2));grid.setIndex(indices);
 const land=grid.toNonIndexed();land.computeVertexNormals();grid.dispose();
 const normals=land.attributes.normal,heights=land.attributes.position;
 const sun=new V(-.62,.72,-.39).normalize();
 for(let i=0;i<normals.count;i+=3){
  const n=new V().fromBufferAttribute(normals,i),light=.8+.39*n.dot(sun),height=heights.getY(i);
  const tint=new T.Color(.89,.97,.935).lerp(new T.Color(1.12,1.12,1.06),clamp(height,0,1)).multiplyScalar(light);
  for(let k=0;k<3;k++)vertexColors.push(tint.r,tint.g,tint.b)
 }
 land.setAttribute('color',new T.Float32BufferAttribute(vertexColors,3));
 const relief=mesh(land,basic(0xffffff,{vertexColors:true,transparent:true,opacity:.8,depthWrite:true,side:T.DoubleSide}));
 relief.renderOrder=1;
 const glow=paintTexture(96,96,g=>{const gr=g.createRadialGradient(48,48,0,48,48,48);
  gr.addColorStop(0,'white');gr.addColorStop(.21,'#ffffffc0');gr.addColorStop(.43,'#ffffff55');gr.addColorStop(1,'#ffffff00');g.fillStyle=gr;g.fillRect(0,0,96,96)});
 function sprite(color,size,parent){
  const s=new T.Sprite(new T.SpriteMaterial({color,map:glow,transparent:true,depthWrite:false}));
  s.scale.set(size,size,1);s.renderOrder=4;parent.add(s);return s
 }
 function ring(group,inner,outer,color,y,opacity=1){
  const r=mesh(new T.RingGeometry(inner,outer,48),basic(color,{transparent:true,opacity,depthWrite:false}),group);
  r.rotation.x=-Math.PI/2;r.position.y=y;r.renderOrder=4;return r
 }
 const targets=[],beacons=locations.map(l=>{
  const g=new T.Group();table.add(g);g.position.copy(points.get(l.id));
  const history=events.filter(e=>e.locationId===l.id);
  const group=new T.Group();group.matrixAutoUpdate=false;g.add(group);
  const disk=ring(g,0,.163,'#fffbee',.042),rim=ring(g,.126,.174,colors.blue,.049);
  const wave=ring(g,.222,.249,colors.blue,.052);
  const focusRing=ring(g,.262,.306,'#244c44',.06,0),relatedRing=ring(g,.205,.238,'#a98245',.058,0);
  focusRing.visible=false;relatedRing.visible=false;
  const stem=mesh(new T.CylinderGeometry(.049,.075,1,10),basic(colors.blue),group);stem.position.y=.5;
  const aura=mesh(new T.CylinderGeometry(.123,.165,1,16,1,true),basic(colors.blue,{transparent:true,opacity:.24,depthWrite:false}),group);aura.position.y=.5;
  const crown=new T.Group();g.add(crown);
  const orb=mesh(new T.SphereGeometry(.143,18,12),basic('#fffdf7',{transparent:true}),crown);
  const jewel=mesh(new T.SphereGeometry(.101,16,12),basic(colors.blue,{transparent:true}),crown);
  const flare=sprite(colors.blue,.78,crown);
  const proxy=mesh(new T.CylinderGeometry(.16,.16,1,10),basic(0,{visible:false}),group);
  proxy.position.y=.5;
  for(const m of [proxy,orb,disk]){m.userData.id=l.id;targets.push(m)}
  const link=document.createElement('i');link.className='cityLeader';labels.append(link);
  const label=document.createElement('button');label.className='cityTag';label.dataset.place=l.id;label.textContent=l.name;
  label.setAttribute('aria-label',l.name);labels.append(label);
  return {l,g,group,stem,aura,crown,jewel,flare,rim,wave,focusRing,relatedRing,label,link,history,height:1,on:false,active:true}
 });
 const landmarks=meta.mapLabels.map(([t,x,y,r,c])=>{
  const tag=document.createElement('span');tag.textContent=t;tag.className=meta.regions.includes(t)?'realm':'stream';
  if(t==='金'){x=.706;y=.126}
  if(t==='南 宋'){x=.358;y=.88}
  if(t==='黄 河'){x=.296;y=.177}
  tag.style.color=c;labels.append(tag);return {tag,p:at(x,y,.02),r}
 });
 // Preserve a complete tube for every route. DrawRange reveals it in arc-length order.
 const paths=routes.map(r=>{
  const a=points.get(r.from).clone(),b=points.get(r.to).clone();
  a.y=b.y=.092;const len=a.distanceTo(b),reverse=r.type==='return',early=!reverse&&r.type!=='advance';
  const mid=a.clone().lerp(b,.5);
  mid.x-=(b.z-a.z)*r.bend*.88;mid.z+=(b.x-a.x)*r.bend*.88;
  mid.y+=Math.min(reverse?4.65:early?1.15:2.8,len*(early?.34:.88));
  const curve=new T.QuadraticBezierCurve3(a,mid,b),color=reverse?colors.orange:early?'#65716c':colors.blue;
  const group=new T.Group();table.add(group);
  const tube=new T.TubeGeometry(curve,144,early?.026:reverse?.058:.052,8,false);
  if(reverse||early){
   const chunks=[],idx=tube.index.array,period=144/Math.max(3,Math.round(len/(early?.22:.42)));
   for(let i=0;i<144;i++)if((i%period)/period<(early?.4:.65))chunks.push(...idx.slice(i*48,i*48+48));
   tube.setIndex(chunks)
  }
  const castShadow=mesh(tube,basic('#453925',{transparent:true,opacity:early?.08:.17,depthWrite:false}),group);
  castShadow.position.set(.044,.019,.06);castShadow.scale.y=.002;castShadow.renderOrder=2;
  const line=mesh(tube,basic(color,{transparent:true,opacity:early?.7:1}),group);
  line.renderOrder=3;
  const arrow=mesh(new T.ConeGeometry(early?.091:.144,early?.265:.385,12),basic(color),table);
  arrow.position.copy(curve.getPointAt(.64));arrow.quaternion.setFromUnitVectors(new V(0,1,0),curve.getTangentAt(.64));
  arrow.visible=len>.7;
  const spark=new T.Group();group.add(spark);
  mesh(new T.SphereGeometry(.064,10,8),basic('#fffef1'),spark);
  sprite('#fff4bb',.44,spark);
  return {r,group,curve,tube,castShadow,arrow,spark,early,line,len,start:-1,progress:1,selected:false}
 });

 let width=0,height=0,flat=false,fly=null,lastHover=null,focus=null,dirty=true,down=null,animating=false;
 let state=null,frameRequest=0,previous=0,viewDirty=true,progressTime=0,placeFocus=null;
 const northArrow=host.parentNode.querySelector('.compass'),scale=el('scale');
 const ease=t=>t*t*(3-2*t), defaultTilt=40*rad,defaultYaw=-.065;
 const origin=new V(-.12,0,.46);
 function invalidate(view=false){
  dirty=true;if(view)viewDirty=true;
  if(!frameRequest)frameRequest=requestAnimationFrame(frame)
 }
 function distance(top){
  const half=Math.max((top?D*.53:5.02), (top?W*.52:9.97)/camera.aspect);
  return half/Math.tan(camera.fov*.5*rad)
 }
 function setPose(target,phi,theta,r){
  controls.target.copy(target);camera.position.setFromSphericalCoords(r,phi,theta).add(target);
  camera.lookAt(target);camera.updateMatrixWorld();invalidate(true)
 }
 function resize(){
  if(width===host.clientWidth&&height===host.clientHeight)return;
  const old=width?distance(flat):0;
  width=Math.max(1,host.clientWidth);height=Math.max(1,host.clientHeight);
  camera.aspect=width/height;camera.updateProjectionMatrix();renderer.setSize(width,height,false);
  const size=distance(flat);controls.minDistance=size*.185;controls.maxDistance=size*1.7;
  if(!old)setPose(origin,defaultTilt,defaultYaw,size);
  else{fly=null;setPose(controls.target,controls.getPolarAngle(),controls.getAzimuthalAngle(),controls.getDistance()*size/old)}
  controls.update();invalidate(true)
 }
 function go(target,phi,theta,r,ms=980){
  const from=camera.position.clone().sub(controls.target),s=new T.Spherical().setFromVector3(from);
  theta=s.theta+Math.atan2(Math.sin(theta-s.theta),Math.cos(theta-s.theta));
  fly={start:performance.now(),ms,from:controls.target.clone(),to:target.clone(),s,phi,theta,r:clamp(r,controls.minDistance,controls.maxDistance)};
  invalidate(true)
 }
 function flyTo(action){
  hover(null);const p=action&&points.get(action.focusLocationId);
  const dest=p?p.clone():(flat?new V():origin.clone());
  dest.z+=p&&!flat?.1:0;
  const factor=p?clamp((action.zoom||1)*(flat?1.28:1.54),1.25,2.55):1;
  go(dest,flat?.00001:defaultTilt,flat?0:defaultYaw,distance(flat)/factor)
 }
 function fitPose(id,relatedIds){
  const p=points.get(id);if(!p)return null;
  const spherical=new T.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
  const phi=clamp(spherical.phi,0.00001,73*rad);
  const theta=flat?0:spherical.theta;
  const size=distance(flat);
  const pts=(relatedIds||[]).map(rid=>points.get(rid)).filter(Boolean);
  let r;
  if(!pts.length){
   // Isolated place: a clear local view, still clamped inside the overview bounds.
   r=size/2.35;
  }else{
   const tan=Math.tan(camera.fov*.5*rad),aspect=camera.aspect||1;
   const narrow=width<600,safeX=narrow?.60:.68,safeY=narrow?.54:.58;
   const right=new T.Vector3(Math.cos(theta),0,-Math.sin(theta));
   const forward=new T.Vector3().setFromSphericalCoords(1,phi,theta).negate();
   const up=new T.Vector3().crossVectors(right,forward).normalize();
   let need=0;
   for(const q of [p,...pts]){
    const v=q.clone().sub(p);
    const z=v.dot(forward),x=Math.abs(v.dot(right)),y=Math.abs(v.dot(up));
    need=Math.max(need,x/(safeX*tan*aspect)-z,y/(safeY*tan)-z)
   }
   r=Math.max(need*1.14,size*.30)
  }
  r=clamp(r,controls.minDistance*1.02,controls.maxDistance*.98);
  return {target:p.clone(),phi,theta,r}
 }
 function focusPlace(id,relatedIds=[]){
  hover(null);
  const pose=fitPose(id,relatedIds);if(!pose)return null;
  placeFocus={id,related:[...relatedIds]};
  styleBeacons();invalidate(true);
  go(pose.target,pose.phi,pose.theta,pose.r,920);
  return {id,related:[...relatedIds],distance:pose.r}
 }
 function clearFocus(){
  if(!placeFocus)return;
  placeFocus=null;styleBeacons();invalidate(true)
 }
 function releaseFocus(){
  if(!placeFocus)return;
  placeFocus=null;styleBeacons();invalidate(true);
  if(onFocusLost)onFocusLost()
 }
 function toggleMode(toFlat){
  if(flat===toFlat)return;hover(null);
  const ratio=controls.getDistance()/distance(flat);flat=toFlat;
  const size=distance(flat);controls.minDistance=size*.185;controls.maxDistance=size*1.7;
  controls.enableRotate=!flat;
  controls.mouseButtons.LEFT=flat?T.MOUSE.PAN:T.MOUSE.ROTATE;
  controls.touches.ONE=flat?T.TOUCH.PAN:T.TOUCH.ROTATE;
  host.dataset.mode=flat?'2d':'3d';
  el('planView').setAttribute('aria-pressed',String(flat));el('tableView').setAttribute('aria-pressed',String(!flat));
  const target=controls.target.clone();if(target.length()<.5)target.copy(flat?new V():origin);
  go(target,flat?.00001:defaultTilt,flat?0:defaultYaw,size*ratio,860)
 }
 function magnify(factor){
  const s=new T.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
  go(controls.target,s.phi,s.theta,s.radius/factor,320)
 }
 let interacting=false;
 controls.addEventListener('start',()=>{
  interacting=true;
  if(fly&&flat)setPose(controls.target,.00001,0,fly.r);
  fly=null;hover(null)
 });
 controls.addEventListener('end',()=>{interacting=false});
 controls.addEventListener('change',()=>{
  if(interacting&&placeFocus)releaseFocus();
  const offset=controls.target.clone();controls.target.clamp(new V(-W*.52,0,-D*.52),new V(W*.52,0,D*.52));
  camera.position.add(controls.target).sub(offset);invalidate(true)
 });
 function update(next){
  resize();
  const newSegment=state?.segment!==next.segment||state?.mode!==next.mode||!state?.playing&&next.playing;
  state=next;animating=next.playing;focus=next.eventIds[0];
  placeFocus=next.focus?{id:next.focus.id,related:[...(next.focus.related||[])]}:null;
  const focusId=placeFocus&&placeFocus.id;
  for(const p of paths){
   p.group.visible=next.visibleRoutes.has(p.r.id);p.arrow.visible=p.group.visible;
   p.selected=next.eventIds.includes(p.r.eventId);
   const connected=!!focusId&&(p.r.from===focusId||p.r.to===focusId);
   p.dimmed=!!focusId&&!connected;
   if(!p.group.visible||!p.selected||next.mode!=='lesson'){p.start=-1;p.progress=1}
   else if(newSegment&&next.playing){p.start=progressTime;p.progress=0}
   p.line.material.opacity=p.dimmed?.12:p.early?.62:next.mode==='lesson'&&!p.selected?.65:1;
  }
  for(const b of beacons){
   b.on=b.history.some(e=>next.eventIds.includes(e.id));
   b.active=next.visibleLocations.has(b.l.id);
   const chosen=b.history.find(e=>e.id===focus)||b.history.find(e=>next.eventIds.includes(e.id));
   const weight=chosen?Math.abs(chosen.index):Math.max(...b.history.map(e=>Math.abs(e.index)),0);
   b.height=.31+weight*.164;
   b.color=(b.l.pulse||chosen?.color==='orange')?colors.orange:chosen?.color==='green'?colors.green:b.l.neutral&&!chosen?'#656d6c':colors.blue;
  }
  styleBeacons();invalidate(true)
 }
 function styleBeacons(){
  const focusedId=placeFocus&&placeFocus.id;
  const relatedSet=placeFocus?new Set(placeFocus.related||[]):null;
  for(const b of beacons){
   const over=lastHover===b.l.id,lit=b.on||over,enabled=b.active||over;
   const isFocus=!!focusedId&&b.l.id===focusedId;
   const isRelated=!!relatedSet&&relatedSet.has(b.l.id)&&!isFocus;
   const dim=!!focusedId&&!isFocus&&!isRelated;
   const col=enabled?b.color:'#96978e';
   const shown=dim?'#a9a79b':col;
   for(const o of [b.rim,b.stem,b.aura,b.jewel,b.wave,b.flare])o.material.color.set(shown);
   b.flare.material.opacity=dim?.16:isFocus?1:isRelated?.8:lit?.85:.55;
   b.flare.scale.setScalar(isFocus?1.35:isRelated?1.12:lit?1.07:.75);
   b.wave.visible=enabled&&!dim&&(lit||b.l.pulse||isFocus);
   b.aura.material.opacity=dim?.05:isFocus?.6:isRelated?.4:lit?.42:.18;
   b.label.classList.toggle('marked',lit&&!dim);
   b.label.classList.toggle('focus',isFocus);
   b.label.classList.toggle('related',isRelated);
   b.label.style.setProperty('--city',isFocus?'#244c44':isRelated?'#a98245':col);
   b.label.style.opacity=dim?.3:enabled?1:.52;
   b.crown.scale.setScalar(isFocus?1.55:isRelated?1.24:lit?1.23:1);
   b.g.scale.x=b.g.scale.z=dim?.78:1;
   b.stem.visible=b.aura.visible=enabled;
   b.focusRing.visible=isFocus;b.focusRing.material.opacity=isFocus?.9:0;
   b.relatedRing.visible=isRelated;b.relatedRing.material.opacity=isRelated?.85:0;
   b.rim.material.opacity=dim?.35:1;
   b.jewel.material.opacity=dim?.35:1;
  }
 }
 function screen(p){
  const v=p.clone().project(camera);return {x:(v.x+1)*width/2,y:(1-v.y)*height/2,z:v.z}
 }
 function arrange(phi,theta,k){
  camera.updateMatrixWorld();table.updateMatrixWorld(true);
  northArrow.style.transform='rotate('+(-theta)+'rad)';
  
  const local=screen(controls.target),eastPt=screen(controls.target.clone().add(new V(Math.cos(theta),0,-Math.sin(theta))));
  const pixels=Math.abs(eastPt.x-local.x),km=pixels>94?50:pixels>50?100:200;
  scale.textContent=(flat?'':'约 ')+km+' km';scale.style.width=pixels*km/93+'px';
  const boxes=[[-2,-2,60,76],[width-49,height-118,width,height],[0,height-38,scale.offsetWidth+22,height]];
  const tags=beacons.map(b=>{
   const a=screen(b.g.position),top=screen(b.g.position.clone().add(b.crown.position));
   const shown=a.z<1&&a.z>-1&&top.x>=0&&top.x<width&&top.y>=0&&top.y<=height;
   b.label.hidden=!shown;b.link.hidden=true;
   if(shown)boxes.push([top.x-7,top.y-6,top.x+7,top.y+6],[a.x-6,a.y-4,a.x+6,a.y+4]);
   return {b,top,a,shown}
  });
  const intersects=(r,s)=>r[0]<s[2]+2&&r[2]>s[0]-2&&r[1]<s[3]+2&&r[3]>s[1]-2;
  const fit=(t,w,h,px,py)=>{
   const [dx,dy]=t.b.l.labelOffset,sign=dx>0?1:-1;
   const options=[[sign*(w/2+12),clamp(dy,-10,10)],[sign*(w/2+12),0],[sign*(w/2+12),-10],[-sign*(w/2+12),0],[0,-h/2-11],[sign*(w/2+12),h],[-sign*(w/2+12),h],[0,t.a.y-py+h/2+10]];
   for(let s=1;s<=4;s++)for(const dir of [sign,-sign])for(let j=-2;j<=2;j++)options.push([dir*(w/2+9+s*7),j*h]);
   let best,low=Infinity;
   for(const [ox,oy] of options){
    const x=clamp(px+ox,w/2+4,width-w/2-4),y=clamp(py+oy,h/2+3,height-h/2-3);
    const rect=[x-w/2,y-h/2,x+w/2,y+h/2],score=boxes.reduce((v,r)=>v+(intersects(rect,r)?1000:0),0)+Math.hypot(ox,oy);
    if(score<low){low=score;best={x,y,rect}}
    if(score<1000)break
   }
   boxes.push(best.rect);return best
  };
  for(const t of tags.filter(o=>o.shown).sort((a,b)=>+b.b.on-+a.b.on)){
   const node=t.b.label,w=node.offsetWidth,h=node.offsetHeight;
   const {x,y}=fit(t,w,h,t.top.x,t.top.y);
   const dx=x-t.top.x,dy=y-t.top.y,len=Math.hypot(dx,dy),line=t.b.link;
   const gap=len-Math.min(w*.48/(Math.abs(dx/len)||.01),h*.45/(Math.abs(dy/len)||.01));
   line.hidden=gap<=14;
   if(!line.hidden){
    line.style.width=gap-5+'px';
    line.style.transform='translate('+t.top.x+'px,'+t.top.y+'px) rotate('+Math.atan2(dy,dx)+'rad) translateX(5px)'
   }
   node.style.transform='translate('+Math.round(x-w/2)+'px,'+Math.round(y-h/2)+'px)';
   node.dataset.x=t.top.x.toFixed(2);node.dataset.y=t.top.y.toFixed(2)
  }
  for(const {tag,p,r} of landmarks){
   const {x,y,z}=screen(p);tag.hidden=false;
   const w=tag.offsetWidth,h=tag.offsetHeight;
   const positions=[[0,0],[0,-12],[0,13],[-18,0],[19,0],[-32,0],[0,-25],[0,25],[32,0],[-26,-14],[25,16]];
   const fit=positions.find(([dx,dy])=>x+dx>w/2&&y+dy>h/2&&x+dx<width-w/2&&y+dy<height-h/2&&!boxes.some(b=>intersects([x+dx-w/2,y+dy-h/2,x+dx+w/2,y+dy+h/2],b)));
   tag.hidden=z>=1||!fit||x<0||x>width||y<0||y>height;
   if(!tag.hidden){
    const [dx,dy]=fit;
    tag.style.transform='translate('+Math.round(x+dx-w/2)+'px,'+Math.round(y+dy-h/2)+'px) rotate('+r+'deg)';
    boxes.push([x+dx-w/2,y+dy-h/2,x+dx+w/2,y+dy+h/2])
   }
  }
 }
 function frame(now){
  frameRequest=0;
  if(document.hidden){previous=now;return}
  if(!dirty&&!fly&&!animating&&now-previous<50){frameRequest=requestAnimationFrame(frame);return}
  const dt=Math.min(now-previous,120);previous=now;
  if(animating)progressTime+=dt*(state.rate||1);
  if(fly){
   const t=clamp((now-fly.start)/fly.ms,0,1),s=ease(t),f=fly;
   setPose(f.from.clone().lerp(f.to,s),lerp(f.s.phi,f.phi,s),lerp(f.s.theta,f.theta,s),lerp(f.s.radius,f.r,s)*(1+.045*Math.sin(t*Math.PI)));
   if(t===1){fly=null;controls.update()}
  }
  const polar=new T.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
  const k=ease(clamp(polar.phi/(32*rad),0,1));
  if(viewDirty){
   relief.scale.y=.001+.999*k;relief.material.opacity=.8*k;relief.visible=k>.01;
   for(const b of beacons){
    const h=lerp(.09,b.height,k);
    // Separate projected capitals at overview scale while retaining their geodetic anchor.
    let delta=0;
    const base=screen(b.g.position);
    for(const other of beacons){
     if(b===other||b.g.position.distanceTo(other.g.position)>.52)continue;
     const q=screen(other.g.position);
     const pixelsPerUnit=height/(2*Math.tan(camera.fov*.5*rad)*polar.radius);
     delta+=Math.sign(b.g.position.z-other.g.position.z)*clamp((21-Math.hypot(base.x-q.x,base.y-q.y))/pixelsPerUnit*.88,0,.37)*k;
    }
    const sx=delta*Math.cos(polar.theta),sz=-delta*Math.sin(polar.theta);
    b.group.matrix.set(1,sx,0,0,0,h,0,0,0,sz,1,0,0,0,0,1);
    b.group.matrixWorldNeedsUpdate=true;b.crown.position.set(sx,h,sz);
    b.jewel.position.copy(camera.position).sub(controls.target).normalize().multiplyScalar(.072);
   }
   for(const p of paths){p.group.scale.y=.026+.974*k;p.castShadow.visible=k>.5&&!p.dimmed;
    const a=p.curve.getPointAt(.62),d=p.curve.getTangentAt(.62);
    a.y*=p.group.scale.y;d.y*=p.group.scale.y;
    const look=camera.position.clone().sub(a).normalize();
    p.arrow.position.copy(a).addScaledVector(look,.075);
    d.addScaledVector(look,-d.dot(look)).normalize();
    p.arrow.quaternion.setFromUnitVectors(new V(0,1,0),d)}
   arrange(polar.phi,polar.theta,k);viewDirty=false
  }
  for(const b of beacons)if(b.wave.visible){
   const t=(now%2100)/2100;b.wave.scale.setScalar(.95+t*.94);b.wave.material.opacity=.85*(1-t)
  }
  for(const p of paths)if(p.group.visible){
   if(p.start>=0)p.progress=clamp((progressTime-p.start)/1850,0,1);
   p.tube.setDrawRange(0,Math.floor(p.tube.index.count*p.progress/3)*3);
   p.arrow.visible=p.len>.7&&p.progress>.64&&!p.dimmed;
   p.spark.visible=animating&&!p.early&&!p.dimmed&&(p.selected||!paths.some(p=>p.selected));
   if(p.spark.visible){
    const t=p.progress<1?p.progress:((progressTime-(p.start<0?0:p.start+1850))/2200)%1;
    p.spark.position.copy(p.curve.getPointAt(clamp(t,0,1)))
   }
  }
  renderer.render(scene,camera);dirty=false;
  if(!frameRequest&&(animating||fly||beacons.some(b=>b.wave.visible)))frameRequest=requestAnimationFrame(frame)
 }
 // Canvas picks use 3D rays. Text labels offer a second, keyboard-accessible input target.
 const ray=new T.Raycaster(),mouse=new T.Vector2();
 function cast(e){
  const b=canvas.getBoundingClientRect();
  mouse.set((e.clientX-b.left)/b.width*2-1,1-(e.clientY-b.top)/b.height*2);
  ray.setFromCamera(mouse,camera);
  const hits=ray.intersectObjects(targets,false);
  if(!hits.length)return null;
  let id=hits[0].object.userData.id,nearest=9;
  for(const hit of hits){
   const bcn=beacons.find(b=>b.l.id===hit.object.userData.id);
   const t=screen(bcn.g.position.clone().add(bcn.crown.position));
   const d=Math.hypot(e.clientX-b.left-t.x,e.clientY-b.top-t.y);
   if(d<nearest){nearest=d;id=bcn.l.id}
  }
  return id
 }
 function hover(id,e){
  if(lastHover!==id){
   lastHover=id;canvas.style.cursor=id?'pointer':'grab';styleBeacons();preview(id);invalidate()
  }
  if(id&&e)tip(id,e);else el('tip').hidden=true
 }
 host.addEventListener('pointermove',e=>{
  if(down){if(Math.hypot(e.clientX-down.x,e.clientY-down.y)>4)down.moved=true;return}
  if(e.pointerType==='touch')return;
  hover(e.target.closest('[data-place]')?.dataset.place||(e.target===canvas?cast(e):null),e)
 });
 host.addEventListener('pointerleave',()=>hover(null));
 host.addEventListener('pointerdown',e=>{down={label:e.target.closest('[data-place]')?.dataset.place,x:e.clientX,y:e.clientY,button:e.button,moved:false,hadFocus:!!placeFocus};hover(null)});
 host.addEventListener('pointerup',e=>{
  if(down&&!down.moved&&down.button===0&&Math.hypot(e.clientX-down.x,e.clientY-down.y)<5){
   const id=down.label||cast(e);
   if(id)pick(id);
   else if((e.target===canvas||e.target===host)&&onBlank)onBlank(!!down.hadFocus)
  }
  down=null
 });
 host.addEventListener('pointercancel',()=>{down=null});
 host.addEventListener('click',e=>{if(e.detail>0)e.stopPropagation()});
 document.addEventListener('visibilitychange',()=>invalidate(true));
 host.dataset.mode='3d';resize();art.src=textureURL;
 return {update,flyTo,magnify,toggleMode,resize,focusPlace,clearFocus,
  project(id){const p=points.get(id);if(!p)return null;const q=screen(p);return {x:q.x,y:q.y,z:q.z,width,height}},
  debug(){return {focus:placeFocus?{id:placeFocus.id,related:placeFocus.related}:null,distance:controls.getDistance(),
   minDistance:controls.minDistance,maxDistance:controls.maxDistance,target:controls.target.toArray(),
   flying:!!fly,flat}},
  play(value,speed){animating=value;if(state){state.playing=value;state.rate=speed}invalidate()}}
}

