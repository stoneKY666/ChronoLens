import type { Act, BeatRef, Lesson } from "./types";

export const ACT_TAIL = 9; // seconds of hold time after the last beat of an act

export type Timeline = {
  lesson: Lesson;
  beats: BeatRef[];
  actStarts: number[];
  actDurations: number[];
  total: number;
  /** largest index with t0 <= t, clamped */
  at(t: number): number;
  beatAt(t: number): BeatRef;
  startOf(gi: number): number;
};

export function buildTimeline(lesson: Lesson): Timeline {
  const beats: BeatRef[] = [];
  const actStarts: number[] = [];
  const actDurations: number[] = [];
  let cursor = 0;

  lesson.acts.forEach((act: Act, ai: number) => {
    actStarts.push(cursor);
    const last = act.beats.length ? act.beats[act.beats.length - 1].t : 0;
    actDurations.push(last + ACT_TAIL);
    act.beats.forEach((beat, bi) => {
      beats.push({ gi: beats.length, actIndex: ai, beatIndex: bi, act, beat, t0: cursor + beat.t });
    });
    cursor += last + ACT_TAIL;
  });

  const starts = beats.map((b) => b.t0);

  function at(t: number): number {
    // binary search: rightmost start <= t
    let lo = 0;
    let hi = starts.length - 1;
    if (t <= starts[0]) return 0;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (starts[mid] <= t) lo = mid;
      else hi = mid - 1;
    }
    return lo;
  }

  return {
    lesson,
    beats,
    actStarts,
    actDurations,
    total: cursor,
    at,
    beatAt: (t: number) => beats[at(t)],
    startOf: (gi: number) => starts[Math.max(0, Math.min(gi, starts.length - 1))],
  };
}

export async function loadLesson(url = "./data/yuefei.json"): Promise<Lesson> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`lesson ${res.status}`);
  return (await res.json()) as Lesson;
}
