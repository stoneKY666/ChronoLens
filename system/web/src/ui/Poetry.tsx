import {useRef,useState} from "react";
import {ArrowLeft, BookOpen, Play, Pause, RotateCcw} from "lucide-react";
import {poems,motifs,cues} from "../verse.json";

const groups=Object.entries(motifs);
export function Poetry({act,close,jump}:{act:number;close:()=>void;jump:(act:number)=>void}){
 const [index,setIndex]=useState(Number(cues[act][0]));
 const [topic,setTopic]=useState<number|null>(null);
 const [speaking,setSpeaking]=useState(false);
 const [error,fail]=useState(false);
 const audio=useRef<HTMLAudioElement>(null);
 const poem=poems[index];
 const words=topic===null?[]:groups[topic][1];
 const match=(line:string)=>words.some(w=>line.includes(w));
 const reset=(i:number,k:number|null)=>{
   if(index!==i){audio.current?.pause();setSpeaking(false);fail(false)}
   setIndex(i);setTopic(k);
 };
 return <section className="verse" role="dialog" aria-label="诗词研读" aria-modal="true">
  <header><button onClick={close}><ArrowLeft size={18}/>返回讲堂</button><h2>诗词研读</h2><span>宋 · 岳飞</span></header>
  <div className="reading">
   <article>
    <h3>{poem.title}</h3><small>{poem.source}</small>
    <div className="poem">{poem.lines.map((line,i)=><p key={i} className={topic===null?"":match(line)?"hit":"miss"}>
      {words.length?line.split(new RegExp("("+words.join("|")+")")).map((w,j)=>words.includes(w)?<mark key={j}>{w}</mark>:w):line}</p>)}</div>
    <audio key={index} ref={audio} src={"./audio/poem-"+index+".m4a?v=2"} onPlay={()=>setSpeaking(true)} onPause={()=>setSpeaking(false)} onEnded={()=>setSpeaking(false)}/>
    <button onClick={()=>{const a=audio.current!;if(a.paused)a.play().catch(()=>fail(true));else a.pause()}}>
      {speaking?<Pause size={17}/>:<Play size={17}/>}{speaking?"暂停朗读":"朗读全篇"}</button>
    {error&&<span>语音加载失败</span>}
   </article>
   <aside>
    <h3>哪些意象反复出现？</h3>
    <div className="matrix">
      <small>命中行 / 全篇</small>
      {poems.map((p,i)=><button key={i} aria-pressed={i===index} onClick={()=>reset(i,null)}>{p.title.split(" · ")[0]}</button>)}
      {groups.map(([name,keys],k)=><div className="matrix-row" key={name}>
       <span>{name}</span>
       {poems.map((p,i)=>{
         const n=p.lines.filter(l=>keys.some(w=>l.includes(w))).length;
         const rate=n/p.lines.length;
         return <button key={i} aria-label={p.title+" "+name+" "+n+"行"} aria-pressed={index===i&&topic===k} onClick={()=>reset(i,k)}>
           <b>{n} / {p.lines.length}</b><i style={{width:rate*100+"%"}}/>
         </button>;
       })}
      </div>)}
    </div>
    <div className="dictionary">
     {topic===null?"每行同类词只计一次，不同类可以重叠。":groups[topic][0]+" · "+words.join("、")+"　"+poem.lines.filter(match).length+" 行命中"}
     <button onClick={()=>setTopic(null)} title="取消筛选"><RotateCcw size={16}/></button>
    </div>
    <p>{poem.note}</p>
    <small>横条表示命中行占比。分行与词表为课堂编选，只比较这三篇。作品与幕次按主题相联，未据此推断写作时间。</small>
    <button onClick={()=>jump(poem.act)}><BookOpen size={18}/>回看第 {poem.act+1} 幕 · {cues[poem.act][2]}</button>
   </aside>
  </div>
 </section>
}
