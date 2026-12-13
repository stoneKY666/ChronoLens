import { useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import "./App.css";
import { Canvas } from "@react-three/fiber";
import { Scroll } from "./world/Scroll";
import { Poetry } from "./ui/Poetry";
import { cues, poems } from "./verse.json";
import "./theatre.css";
import { ChartColumn, ScrollText, Map, Mountain, Volume2, VolumeX, RotateCcw, Play, Gauge } from "lucide-react";
import { PostingAtlas } from "./ui/PostingAtlas";
import { Scene } from "./world/Scene";
import { loadHeightfield, type Heightfield } from "./lib/heightfield";
import { buildTimeline, loadLesson } from "./score/load";
import { Clock } from "./player/clock";
import { Dialogue } from "./ui/Dialogue";
import { CiteCard } from "./ui/CiteCard";
import { ActRail } from "./ui/ActRail";
import { ActTitle } from "./ui/ActTitle";
import { AskPanel } from "./ui/AskPanel";
import { Dashboard } from "./ui/Dashboard";
import { Branch } from "./ui/Branch";
import { EndCard } from "./ui/EndCard";
import type { Lesson } from "./score/types";

export default function App() {
  const [hf, setHf] = useState<Heightfield | null>(null);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [started, setStarted] = useState(false);

  useEffect(() => {
    let alive = true;
    Promise.all([loadHeightfield(), loadLesson()])
      .then(([h, l]) => {
        if (!alive) return;
        setHf(h);
        setLesson(l);
      })
      .catch((e) => alive && setError(String(e)));
    return () => {
      alive = false;
    };
  }, []);

  if (error) return <div className="boot boot--error">载入失败：{error}</div>;
  if (!hf || !lesson) return <div className="boot">正在铺开绢面…</div>;

  return started ? (
    <Player hf={hf} lesson={lesson} />
  ) : (
    <Cover lesson={lesson} onStart={() => setStarted(true)} />
  );
}

function Cover({ lesson, onStart }: { lesson: Lesson; onStart: () => void }) {
  return (
    <div className="cover">
      <div className="panorama"><Canvas camera={{fov:45,near:.1,far:220}} dpr={[1,1.5]}><Scroll act={2}/></Canvas></div>
      <div className="book">
      <div className="cover__seal">岳</div>
      <h1 className="cover__title">一卷山河</h1>
      <p className="cover__sub">岳飞 · 诗与行迹</p>
      <p className="cover__meta">
        {lesson.meta.audience} · {Math.round(buildTimeline(lesson).total / 60)} 分钟 · 六幕
      </p>
      <button className="cover__start" onClick={onStart}>
        <Play size={18}/>起卷
      </button>
      </div>
    </div>
  );
}

function Player({ hf, lesson }: { hf: Heightfield; lesson: Lesson }) {
  const timeline = useMemo(() => buildTimeline(lesson), [lesson]);
  const clock = useMemo(() => new Clock(timeline), [timeline]);
  const gi = useSyncExternalStore(clock.subscribe, clock.getSnapshot);
  const beat = timeline.beats[gi];

  const [playing, setPlaying] = useState(true);
  const [poetry,read] = useState(false);
  const [view,choose] = useState<{gi:number;story:boolean}|null>(null);
  const [muted,mute]=useState(false);
  const [failed,fail]=useState(false);
  const audio=useRef<HTMLAudioElement>(null);
  const ai=beat.actIndex, bi=beat.beatIndex;
  const story=ai!==4&&(view?.gi===gi?view.story:bi===0||(ai===5&&bi===3)||(ai===1&&bi===2));
  const [poem,line,title]=cues[ai];
  const verse=poems[Number(poem)];
  const [retry, setRetry] = useState(0);
  useLayoutEffect(() => {
    const clip = audio.current!;
    let live = true;
    clock.followNarration(gi, failed ? null : clip);
    if (playing && !failed && !clip.ended) {
      clip.play().catch(() => {
        if (live) fail(true);
      });
    }
    return () => {
      live = false;
      clip.pause();
    };
  }, [clock, gi, playing, failed, retry]);

  const replay = () => {
    if (audio.current?.error) audio.current.load();
    clock.goTo(gi);
    fail(false);
    mute(false);
    setRetry(n => n + 1);
    clock.play();
    setPlaying(true);
  };
  const [cite, setCite] = useState<string | null>(null);
  const [labels, setLabels] = useState<HTMLDivElement | null>(null);
  const [atlas, setAtlas] = useState(false);
  const pause = () => { clock.pause(); setPlaying(false); };
  const citeClaim = (id: string) => { pause(); setCite(id); };
  const [showEval, setShowEval] = useState(false);
  const [viewpoint, setViewpoint] = useState<"court" | "camp" | null>(null);
  const [askBranch, setAskBranch] = useState(false);
  const [ended, setEnded] = useState(false);
  const progress = useRef<HTMLDivElement>(null);

  // smooth progress bar without re-rendering React
  useEffect(() => {
    let raf = 0;
    const tick = () => {
      if (progress.current) {
        progress.current.style.width = `${(clock.t / timeline.total) * 100}%`;
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [clock, timeline.total]);

  useEffect(() => {
    const unsub = clock.subscribe(() => {
      setPlaying(clock.playing);
      setEnded(!clock.playing && clock.t >= timeline.total - 0.2);
    });
    return unsub;
  }, [clock, timeline.total]);

  // 进入第五幕先停一下：这一幕的视角由观众决定
  useEffect(() => {
    const unsub = clock.subscribe(() => {
      if (clock.beat().act.id === "A5" && !viewpoint) {
        clock.pause();
        setPlaying(false);
        setAskBranch(true);
      }
    });
    return unsub;
  }, [clock, viewpoint]);

  const next = () => clock.next();
  const prev = () => clock.prev();
  const toggle = () => {
    clock.toggle();
    setPlaying(clock.playing);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { read(false); setAtlas(false); setShowEval(false); setCite(null); return; }
      if (poetry || atlas || showEval || askBranch || cite || ended || e.target instanceof HTMLInputElement) return;
      if (e.key === " " || e.key === "ArrowRight") {
        e.preventDefault();
        next();
      } else if (e.key === "ArrowLeft") prev();
      
      else if (/^[1-6]$/.test(e.key)) clock.goToAct(Number(e.key) - 1);
      else if (e.key.toLowerCase() === "a") toggle();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  useEffect(() => {
    clock.play();
    return () => clock.pause();
  }, [clock]);

  return (
    <div className="stage">
      <audio ref={audio} muted={muted} src={"./audio/"+ai+"-"+bi+".m4a?v=2"} preload="auto"/>
      {story?<div className="panorama" key={ai}>
        <Canvas camera={{fov:45,near:.1,far:220}} dpr={[1,1.5]}><Scroll act={ai} clock={clock} origin={timeline.actStarts[ai]}/></Canvas>
      </div>:<Scene hf={hf} lesson={lesson} beat={beat} labels={labels} viewpoint={viewpoint} clock={clock}/>}
      {story&&<section className="inscription" key={gi}><span>第 {ai+1} 幕 · {beat.act.title}　写意</span>
        <h2>{title}</h2><button onClick={()=>{pause();read(true)}}>{verse.lines[Number(line)]}<small>《{verse.title}》 <ScrollText size={16}/></small></button>
      </section>}
      <div className="label-layer" ref={setLabels} />

      <div className="paper" />
      <div className="vignette" />
      {!story&&<ActTitle act={beat.act} index={beat.actIndex} />}

      <header className="topbar">
        <span className="topbar__title">一卷山河</span>
        <span className="topbar__act">
          {String(beat.actIndex + 1).padStart(2, "0")} · {beat.act.title}
        </span>
        <span className="topbar__year">{[...new Set(beat.act.years)].join(" 至 ")}</span>
        <button title={muted||failed?"开启配音":"静音"} className="topbar__btn" onClick={()=>failed ? replay() : mute(!muted)}>
          {muted||failed?<VolumeX size={18}/>:<Volume2 size={18}/>}{failed?"重试":""}</button>
        <button title="重听本句" className="topbar__btn" onClick={replay}><RotateCcw size={17}/></button>
        {ai!==4&&<button className="topbar__btn" onClick={()=>choose({gi,story:!story})} title={story?"地理地图":"写意场景"}>{story?<Map size={17}/>:<Mountain size={17}/>}{story?"地图":"写意"}</button>}
        <button className="topbar__btn" onClick={()=>{pause();read(true)}}><ScrollText size={17}/>诗词</button>
        {viewpoint && beat.act.id === "A5" && (
          <button
            className="topbar__btn"
            onClick={() => {
              pause();
              setAskBranch(true);
            }}
          >
            视角：{viewpoint === "camp" ? "军中" : "朝廷"} · 换
          </button>
        )}
        <button className="topbar__btn" onClick={() => { pause(); setAtlas(true); }}><ChartColumn size={17}/>任官图谱</button>
        <button className="topbar__btn" onClick={() => { pause(); setShowEval(true); }}><Gauge size={17}/>评测</button>
      </header>

      <ActRail
        acts={lesson.acts}
        current={beat.actIndex}
        onPick={(i) => {
          clock.play();
          clock.goToAct(i);
          setPlaying(clock.playing);
        }}
      />

      <AskPanel
        lesson={lesson}
        onOpen={pause}
        beatOfClaim={(key) => timeline.beats.findIndex((b) => b.beat.cite.includes(key))}
        onJump={(gi) => {
          pause();
          clock.goTo(gi);
        }}
        onCite={citeClaim}
      />

      <Dialogue
        beat={beat}
        lesson={lesson}
        playing={playing}
        onNext={next}
        onPrev={prev}
        onToggle={toggle}
        onCite={citeClaim}
        progressRef={progress}
      />

      {askBranch && (
        <Branch
          act={beat.act}
          onPick={(id) => {
            setViewpoint(id as "court" | "camp");
            setAskBranch(false);
            setPlaying(true);
            clock.play();
          }}
        />
      )}

      {ended && (
        <EndCard
          lesson={lesson}
          viewpoint={viewpoint}
          onReplay={() => {
            setEnded(false);
            setPlaying(true);
            setViewpoint(null);
            clock.seek(0);
            clock.play();
          }}
          onList={() => {
            setEnded(false);
            setCite(Object.keys(lesson.claims)[0]);
          }}
        />
      )}

      {cite && lesson.claims[cite] && <CiteCard claim={lesson.claims[cite]} onClose={() => setCite(null)} />}
      {poetry&&<Poetry act={ai} close={()=>read(false)} jump={i=>{read(false);choose(null);clock.goToAct(i);clock.play();setPlaying(true)}}/>}
      {atlas && <PostingAtlas acts={lesson.acts} current={beat.actIndex} close={() => setAtlas(false)}
        jump={i => { setAtlas(false); clock.goToAct(i); }} />}
      {showEval && <Dashboard onClose={() => setShowEval(false)} />}
    </div>
  );
}
