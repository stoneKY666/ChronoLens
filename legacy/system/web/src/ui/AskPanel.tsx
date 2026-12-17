import { useMemo, useState } from "react";
import type { Lesson } from "../score/types";

type Answer = { text: string; quote?: string; claim?: string; goBeat?: number; score: number };

const STOP = /[的是了吗呢啊吧我你他她它在有和与及对把被哪个什么怎么为什么]/g;

function norm(s: string) {
  return s.replace(STOP, "").replace(/\s/g, "");
}

/** Offline answerer: scores every claim by entity + character overlap.
 *  It is deliberately dumb — a live model sits behind /api/ask in live mode,
 *  and this is the fallback that keeps the booth working with no network. */
export function answer(question: string, lesson: Lesson, beatOfClaim: (key: string) => number): Answer | null {
  const q = norm(question);
  if (!q) return null;

  const placeHits: string[] = [];
  for (const [key, p] of Object.entries(lesson.places)) {
    if (q.includes(norm(p.name)) || (p.modern && q.includes(norm(p.modern)))) placeHits.push(key);
  }

  let best: Answer | null = null;
  for (const c of Object.values(lesson.claims)) {
    const t = norm(c.text);
    let score = 0;
    for (const ch of new Set(q)) if (t.includes(ch)) score += 1;
    if (q.includes(norm(lesson.meta.person)) && t.includes(norm(lesson.meta.person))) score += 3;
    for (const ph of placeHits) {
      if (t.includes(norm(lesson.places[ph].name))) score += 4;
    }
    const textual = c.cites.find((x) => x.kind === "textual") as
      | { quote?: string; quote_anchor?: string; source?: string }
      | undefined;
    const a: Answer = {
      text: c.text,
      quote: textual?.quote || textual?.quote_anchor,
      claim: c.id,
      score,
    };
    const b = beatOfClaim(c.id);
    if (b >= 0) a.goBeat = b;
    if (!best || a.score > best.score) best = a;
  }

  if (!best || best.score < 2) return null;
  return best;
}

export function AskPanel({
  lesson,
  beatOfClaim,
  onOpen,
  onJump,
  onCite,
}: {
  lesson: Lesson;
  onOpen: () => void;
  beatOfClaim: (key: string) => number;
  onJump: (gi: number) => void;
  onCite: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [log, setLog] = useState<{ q: string; a: Answer | null }[]>([]);

  const suggestions = useMemo(
    () => ["岳飞的籍贯是哪里？", "他哪一年收复襄阳？", "朱仙镇离汴京多远？", "谁主和？", "岳飞的谥号是什么？"],
    [],
  );

  function ask(text: string) {
    if (!text.trim()) return;
    setLog((l) => [...l, { q: text, a: answer(text, lesson, beatOfClaim) }]);
    setQ("");
  }

  return (
    <div className={"ask" + (open ? " is-open" : "")}>
      <button className="ask__toggle" onClick={() => { if (!open) onOpen(); setOpen(!open); }}>
        <span>史官</span>
      </button>

      <div className="ask__panel">
        <header>
          <h4>问史官</h4>
          <p>离线检索 · 每条回答都能回查原文</p>
        </header>

        <div className="ask__log">
          {log.length === 0 && (
            <div className="ask__hint">
              {suggestions.map((s) => (
                <button key={s} onClick={() => ask(s)}>
                  {s}
                </button>
              ))}
            </div>
          )}
          {log.map((entry, i) => (
            <div className="ask__entry" key={i}>
              <p className="ask__q">{entry.q}</p>
              {entry.a ? (
                <>
                  <p className="ask__a">{entry.a.text}</p>
                  {entry.a.quote && <blockquote>{entry.a.quote}</blockquote>}
                  <div className="ask__actions">
                    {entry.a.goBeat !== undefined && (
                      <button onClick={() => { setOpen(false); onJump(entry.a!.goBeat!); }}>带我去看</button>
                    )}
                    {entry.a.claim && <button onClick={() => onCite(entry.a!.claim!)}>出處</button>}
                  </div>
                </>
              ) : (
                <p className="ask__a ask__a--none">史官翻了翻卷宗：这一条不在本课的引用里。</p>
              )}
            </div>
          ))}
        </div>

        <form
          className="ask__form"
          onSubmit={(e) => {
            e.preventDefault();
            ask(q);
          }}
        >
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="问点什么…" aria-label="提问" />
          <button type="submit">问</button>
        </form>
      </div>
    </div>
  );
}
