import { useEffect, useRef, useState } from "react";
import type { BeatRef, Lesson } from "../score/types";

export function Dialogue({
  beat,
  lesson,
  playing,
  onNext,
  onPrev,
  onToggle,
  onCite,
  progressRef,
}: {
  beat: BeatRef;
  lesson: Lesson;
  playing: boolean;
  onNext: () => void;
  onPrev: () => void;
  onToggle: () => void;
  onCite: (id: string) => void;
  progressRef: React.RefObject<HTMLDivElement | null>;
}) {
  const [shown, setShown] = useState("");
  const [done, setDone] = useState(false);
  const timer = useRef<number | null>(null);

  const full = beat.beat.say;

  useEffect(() => {
    setShown("");
    setDone(false);
    if(!playing || matchMedia("(prefers-reduced-motion: reduce)").matches){setShown(full);setDone(true);return;}
    let i = 0;
    if (timer.current) window.clearInterval(timer.current);
    timer.current = window.setInterval(() => {
      i += 2;
      setShown(full.slice(0, i));
      if (i >= full.length) {
        if (timer.current) window.clearInterval(timer.current);
        setDone(true);
      }
    }, 26);
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
  }, [full, beat.gi, playing]);

  const skip = () => {
    if (timer.current) window.clearInterval(timer.current);
    setShown(full);
    setDone(true);
  };

  return (
    <div className="dialogue" onClick={() => (done ? onNext() : skip())}>
      <div className="dialogue__rule" />
      <div className="dialogue__speaker">{beat.beat.speaker}</div>
      <p className="dialogue__say">
        {shown}
        {!done && <span className="caret" />}
      </p>

      <div className="dialogue__cites">
        {beat.beat.cite.map((id, i) => {
          const c = lesson.claims[id];
          if (!c) return null;
          return (
            <button
              key={id}
              className="cite-chip"
              onClick={(e) => {
                e.stopPropagation();
                onCite(id);
              }}
              title={c.text}
            >
              出處 {i + 1}
            </button>
          );
        })}
      </div>

      <div className="dialogue__controls" onClick={(e) => e.stopPropagation()}>
        <button onClick={onPrev} aria-label="上一句">‹</button>
        <button onClick={onToggle} aria-label={playing ? "暂停" : "播放"} className="play">
          {playing ? "❚❚" : "▶"}
        </button>
        <button onClick={onNext} aria-label="下一句">›</button>
      </div>

      <div className="dialogue__progress">
        <div ref={progressRef} className="dialogue__progress-bar" />
      </div>
      <div className="dialogue__act">
        {beat.act.title} · {beat.act.years[0]}
        {beat.act.years[0] !== beat.act.years[1] ? `—${beat.act.years[1]}` : ""}
      </div>
    </div>
  );
}
