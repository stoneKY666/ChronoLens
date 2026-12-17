import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as T from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import type { Clock } from "../player/clock";

const skies=[
 ["#448a93","#ffe0a6","#ffd792","#194f51"],
 ["#263d54","#b1cace","#eee8dd","#123748"],
 ["#17737e","#ffe4ba","#fff1ae","#164244"],
 ["#642e45","#ffa75c","#ffdc90","#4b2431"],
 ["#593339","#e78a5a","#fff9ae","#36302c"],
 ["#071329","#497290","#dfedff","#0c2335"]
];

function landscape(act:number){
 let seed=8175+act;
 const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
 const parts:T.BufferGeometry[]=[];
 function put(g:T.BufferGeometry,x:number,y:number,z:number,color:string,turn=0){
   const geo=g.index?g.toNonIndexed():g;
   geo.deleteAttribute("uv");geo.rotateY(turn);geo.translate(x,y,z);geo.computeVertexNormals();
   const tint=new T.Color(color), a=[];
   for(let i=0;i<geo.attributes.position.count;i++) a.push(tint.r,tint.g,tint.b);
   geo.setAttribute("color",new T.Float32BufferAttribute(a,3));
   parts.push(geo);
 }
 function box(x:number,y:number,z:number,w:number,h:number,d:number,c:string){
   put(new T.BoxGeometry(w,h,d),x,y,z,c);
 }
 function pine(x:number,y:number,z:number,h:number){
   box(x,y+h*.42,z,h*.036,h*.84,h*.036,"#322a27");
   for(let j=0;j<4;j++){
     const w=h*(.23-.035*j);
     put(new T.ConeGeometry(w,h*.39,8),x+Math.sin(j)*w*.1,y+h*(.41+j*.148),z,random()>.5?"#123336":"#1f4944");
   }
 }
 function pavilion(x:number,y:number,z:number,levels:number,s:number){
   for(let l=0;l<levels;l++){
     const w=s*(1-.105*l),b=y+l*s*.56;
     box(x,b+.02,z,w*1.32,.12,w,"#422925");
     box(x,b+.25*s,z,w*.91,s*.43,w*.7,"#672721");
     for(let j=-4;j<=4;j++){
       box(x+j*w*.095,b+.27*s,z+w*.36,.065*w,.26*s,.04,"#ffaf51");
       if(!(j%2))box(x+j*w*.138,b+s*.25,z+w*.45,.036*w,s*.5,.04,"#82251a");
     }
     for(let side=0;side<4;side++){
       const roof=new T.PlaneGeometry(1,1,16,6);
       const p=roof.attributes.position;
       for(let i=0;i<p.count;i++){
         const u=p.getX(i)*2,v=p.getY(i)+.5;
         p.setXYZ(i,u*w*(.76-.64*v),s*(.46+.42*v*v+.12*u**4*(1-v)),w*(.76-.64*v));
       }
       put(roof,x,b,z,"#203137",side*Math.PI/2);
     }
     box(x,b+.475*s,z,w*1.4,.034*s,w*1.4,"#c9823c");
   }
   put(new T.ConeGeometry(.06*s,.66*s,8),x,y+(levels*.56+.52)*s,z,"#a05924");
 }
 // Layered ridgelines use independent seeded height profiles and atmospheric fog.
 for(let k=0;k<5;k++){
   const strip=new T.PlaneGeometry(140,1,310,13),p=strip.attributes.position;
   for(let i=0;i<p.count;i++){
     const x=p.getX(i),v=p.getY(i)+.5;
     const ridge=Math.sin(x*.42+k*25)+.48*Math.cos(x*1.18+k)+.24*Math.sin(x*2.8+3*k)+.1*Math.cos(x*6);
     const gap=Math.min(1,Math.abs(x+4)/22);
     const h=Math.max(1,2+2*k+gap*(6+2*k)+ridge*(1.7+k*.39));
     p.setXYZ(i,x, v*h-1+random()*.28,Math.cos(x*.44)*2-v*4+random()*.8);
   }
   put(strip,0,0,-9-11*k,skies[act][3]);
 }
 for(let bank=0;bank<2;bank++){
   const side=bank?1:-1;
   const center=side*(bank?10:15);
   for(let i=0;i<66;i++){
     const x=center+(random()-.5)*14,z=random()*4-2;
     const h=.45+Math.min(3,Math.abs(x)*.16)+random()*.54;
     put(new T.DodecahedronGeometry(1,0).scale(2,h,1.6),x,-.22,z,"#213e3e",random()*4);
     if(i%2 && (x>10||x<5))pine(x,h*.67,z,1+random()*4);
   }
 }
 if(act===3){
   box(7,1.8,1,14,3.6,3,"#63433b");
   for(let i=0;i<24;i++)box(.6*i,3.78,2,.37,.48,.54,"#55312a");
   pavilion(6,3.7,1,2,3.5);
 }else if(act===0){
   for(let i=0;i<4;i++)pavilion(4+i*2.8,1.2+i*.25,1+Math.cos(i),1,2.2);
   pine(8,2,-1,5);
 }else pavilion(7.4,1.55,0,act===2?4:act===5?2:1,3.1);
 for(let j=0;j<35;j++){
   const x=(j%2?1:-1)*(11+random()*4);
   pine(x,-.25,8+random()*2,random()*6+2);
 }
 const merged=mergeGeometries(parts);
 parts.forEach(p=>p.dispose());
 return merged;
}

function Junk({time,index}:{time:React.RefObject<number>;index:number}){
 const boat=useRef<T.Group>(null);
 useFrame(()=>{
   const t=time.current;
   const g=boat.current!;
   g.position.set(-7+index*4.5+(t*.32)%15,.24+.045*Math.sin(t*1.7+index),5-index*3);
   g.rotation.set(.02*Math.sin(t*1.8),-.32,.022*Math.cos(t+index));
 });
 return <group ref={boat} scale={index? .62:1}>
   <mesh scale={[1,1,.28]}><cylinderGeometry args={[1.7,1.35,.46,8]}/><meshStandardMaterial color="#502821"/></mesh>
   <mesh position={[0,1.75,0]}><cylinderGeometry args={[.027,.05,3.65,6]}/><meshBasicMaterial color="#342624"/></mesh>
   {[0,1,2,3,4,5].map(j=><mesh key={j} position={[.14+j*.025,.75+j*.46,.05]} rotation={[0,-.22,.06]}>
     <cylinderGeometry args={[.89-j*.077,.96-j*.077,.436,12,1,true,-1.36,2.72]}/>
     <meshBasicMaterial side={T.DoubleSide} color={index?"#eed2a4":j%2?"#c74525":"#df6030"}/>
   </mesh>)}
 </group>;
}

const vertex="varying vec3 pos; void main(){pos=(modelMatrix*vec4(position,1.)).xyz;gl_Position=projectionMatrix*viewMatrix*vec4(pos,1.);}";
const fragment=`
 varying vec3 pos;
 uniform float time;
 uniform vec3 sun,high,low;
 uniform bool water;
 float rand(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
 float noise(vec2 p){
   vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
   return mix(mix(rand(i),rand(i+vec2(1,0)),f.x),mix(rand(i+vec2(0,1)),rand(i+1.),f.x),f.y);
 }
 void main(){
  vec3 d=normalize(pos-cameraPosition);
  vec2 p=vec2(d.x,abs(d.y));
  float r=distance(p,vec2(-.105,.215));
  float h=smoothstep(.03,.49,p.y);
  vec3 c=mix(low,high,h);
  if(!water){
    vec2 q=p*vec2(4.,29.)+vec2(.018*time,0.);
    float cloud=noise(q)*.6+noise(q*2.3)*.3+noise(q*5.2)*.1;
    c=mix(c,sun,.34*smoothstep(.44,.79,cloud));
    c=mix(c,sun,exp(-r*9.)*.68);
    c=mix(c,sun*1.36,1.-smoothstep(.068,.069,r));
    gl_FragColor=vec4(c,1.);
  }else{
    float wave=noise(vec2(pos.x*2.,pos.z*30.+time*1.6))*.72+noise(vec2(pos.x*5.-time,pos.z*80.))*.28;
    float glint=smoothstep(.39,.78,wave)*exp(-abs(p.x+.105+(wave-.5)*.1)*16.);
    c=mix(c*.54,high*.35,.35)+sun*(glint*1.9+.09*wave);
    gl_FragColor=vec4(c,.56+.38*glint);
  }
  #include <colorspace_fragment>
 }`;

export function Scroll({act,clock,origin=0}:{act:number;clock?:Clock;origin?:number}){
 const world=useMemo(()=>landscape(act),[act]);
 const water=useRef<T.ShaderMaterial>(null),sky=useRef<T.ShaderMaterial>(null);
 const t=useRef(0),flock=useRef<T.Group>(null);
 const [high,low,sun]=skies[act];
 const uniforms=useMemo(()=>({time:{value:0},high:{value:new T.Color(high)},low:{value:new T.Color(low)},sun:{value:new T.Color(sun)}}),[high,low,sun]);
 useFrame(({camera,size,clock:global})=>{
   const s=clock?clock.t-origin:global.elapsedTime;
   t.current=matchMedia("(prefers-reduced-motion: reduce)").matches?2:s;
   const k=t.current,wide=size.width>size.height;
   camera.position.set(Math.sin(k*.092)*2.5+(wide?0:2),3.55+.55*Math.cos(k*.16),24-(wide?1:-6)-Math.sin(k*.07)*2);
   camera.lookAt(wide?0:3.5,2.8,0);
   water.current!.uniforms.time.value=sky.current!.uniforms.time.value=k;
   flock.current!.children.forEach((bird,i)=>{
     bird.position.set((k*.78+i*1.17)%42-15,8+Math.abs(i-4)*.29+Math.sin(k*.7+i)*.3,-3-i*.7);
     bird.children.forEach((w,j)=>w.rotation.z=(j?1:-1)*(.25+.46*Math.sin(k*3.3+i)));
   });
 },-1);
 return <>
   <fog attach="fog" args={[low,20,84]}/>
   <hemisphereLight args={[low,"#749ca3",act===5?.65:1.68]}/>
   <directionalLight position={[-12,16,6]} color={sun} intensity={act===5?1.2:2.3}/>
   <mesh position={[0,16,-89]}><planeGeometry args={[420,180]}/><shaderMaterial ref={sky} vertexShader={vertex} fragmentShader={fragment} uniforms={{...uniforms,water:{value:false}}}/></mesh>
   <mesh geometry={world}><meshStandardMaterial vertexColors flatShading side={T.DoubleSide}/></mesh>
   <mesh geometry={world} scale={[1,-1,1]}><meshBasicMaterial vertexColors side={T.DoubleSide}/></mesh>
   <mesh rotation={[-Math.PI/2,0,0]} position={[0,0,0]}>
     <planeGeometry args={[260,180]}/><shaderMaterial ref={water} transparent vertexShader={vertex} fragmentShader={fragment} uniforms={{...uniforms,water:{value:true}}}/>
   </mesh>
   {(act===1||act===2||act===5)&&<Junk time={t} index={0}/>}
   {act===1&&[1,2,3].map(i=><Junk key={i} time={t} index={i}/>)}
   <group ref={flock}>{Array.from({length:9},(_,i)=><group key={i}>{[-1,1].map(j=><group key={j}><mesh position={[j*.21,0,0]} rotation={[0,.5*j,Math.PI/2]}><coneGeometry args={[.068,.53,4]}/><meshBasicMaterial color="#152229"/></mesh></group>)}</group>)}</group>
 </>;
}
