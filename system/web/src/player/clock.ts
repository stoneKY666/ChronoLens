import type { Timeline } from "../score/load";
import type { BeatRef } from "../score/types";

/**
 * One clock for the whole lesson.
 *
 * It lives outside React on purpose: the frame loop advances `t` every frame,
 * but React only hears about it when the *beat* changes. Views that want smooth
 * motion read `clock.t` inside their own frame loop instead of re-rendering.
 */
export class Clock {
  t = 0;
  playing = false;
  gi = 0; // global beat index, the only thing React subscribes to

  private narration: HTMLAudioElement | null = null;
  private audioBeat = -1;

  followNarration(gi: number, audio: HTMLAudioElement | null) {
    this.audioBeat = gi;
    this.narration = audio;
  }

  private raf = 0;
  private last = 0;
  private listeners = new Set<() => void>();
  private timeline: Timeline;

  constructor(timeline: Timeline) {
    this.timeline = timeline;
  }

  subscribe = (fn: () => void) => {
    this.listeners.add(fn);
    return () => {
      this.listeners.delete(fn);
    };
  };

  getSnapshot = () => this.gi;

  private notify() {
    for (const fn of this.listeners) fn();
  }

  private tick = (now: number) => {
    const dt = Math.min((now - this.last) / 1000, 0.1);
    this.last = now;
    // Hold the next beat until React has attached its clip. Buffering must
    // never advance the lesson ahead of what the listener actually heard.
    const beat = this.beat();
    const next = this.timeline.beats[this.gi + 1]?.t0 ?? this.timeline.total;
    if (this.audioBeat === this.gi) {
      const audio = this.narration;
      if (audio && !audio.ended && !audio.error) {
        this.t = Math.min(beat.t0 + audio.currentTime, next - 0.001);
      } else {
        this.t = Math.min(this.t + dt, next);
      }
    }
    if (this.t >= this.timeline.total) {
      this.t = this.timeline.total;
      this.playing = false;
      this.setGi(this.timeline.beats.length - 1);
      this.notify();
      return;
    }
    this.setGi(this.timeline.at(this.t));
    if (this.playing) this.raf = requestAnimationFrame(this.tick);
  };

  private setGi(gi: number) {
    if (gi !== this.gi) {
      this.audioBeat = -1;
      this.gi = gi;
      this.notify();
    }
  }

  play() {
    if (this.playing) return;
    if (this.t >= this.timeline.total) this.t = 0;
    this.playing = true;
    this.last = performance.now();
    cancelAnimationFrame(this.raf);
    this.raf = requestAnimationFrame(this.tick);
  }

  pause() {
    this.playing = false;
    cancelAnimationFrame(this.raf);
  }

  toggle() {
    this.playing ? this.pause() : this.play();
  }

  seek(t: number) {
    this.t = Math.max(0, Math.min(t, this.timeline.total));
    const gi = this.timeline.at(this.t);
    if (gi === this.gi && this.narration) {
      this.narration.currentTime = this.t - this.beat().t0;
      if (this.playing && this.narration.paused) {
        this.narration.play().catch(() => this.notify());
      }
    }
    this.setGi(gi);
  }

  /** jump to a beat, keeping play state */
  goTo(gi: number) {
    this.seek(this.timeline.startOf(gi));
  }

  next() {
    this.goTo(Math.min(this.gi + 1, this.timeline.beats.length - 1));
  }

  prev() {
    const b = this.timeline.beatAt(this.t);
    // if we are mid-beat, rewind to its start first
    if (this.t - b.t0 > 1.2) this.seek(b.t0);
    else this.goTo(Math.max(0, b.gi - 1));
  }

  goToAct(ai: number) {
    const first = this.timeline.beats.findIndex((b) => b.actIndex === ai);
    if (first >= 0) this.goTo(first);
  }

  beat(): BeatRef {
    return this.timeline.beats[this.gi];
  }
}
