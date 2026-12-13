import type { BeatRef } from "../score/types";

const url = (ref: BeatRef) => `./audio/${ref.actIndex}-${ref.beatIndex}.m4a?v=2`;

// Keep a single output alive between scenes. Decode ahead and retain only
// the current and next clips so mobile memory use stays bounded.
export class Narration {
  private context: AudioContext;
  private out: GainNode;
  private buffers = new Map<number, Promise<AudioBuffer>>();
  private node?: AudioBufferSourceNode;
  private start = 0;
  private offset = 0;
  private duration = Infinity;
  private serial = 0;
  private id = -1;
  private frames = 0;
  ended = false;
  error = false;

  constructor() {
    this.context = new AudioContext({ latencyHint: "playback" });
    this.out = this.context.createGain();
    this.out.connect(this.context.destination);
    // Keep the render timeline continuous even while the next shot mounts.
    const silence = this.context.createConstantSource();
    silence.offset.value = 0;
    silence.connect(this.out);
    silence.start();
    this.unlock();
  }

  unlock() {
    if (this.context.state !== "running") void this.context.resume().catch(() => {});
  }

  set muted(on: boolean) {
    this.out.gain.value = on ? 0 : 1;
  }

  get currentTime() {
    if (!this.node) return this.offset;
    return Math.min(this.duration, this.offset + Math.max(0, this.context.currentTime - this.start));
  }

  pause() {
    this.serial++;
    cancelAnimationFrame(this.frames);
    this.offset = this.currentTime;
    if (this.node) {
      this.node.onended = null;
      this.node.stop();
      this.node.disconnect();
      this.node = undefined;
    }
  }

  rewind() {
    this.pause();
    this.offset = 0;
    this.ended = false;
    this.error = false;
  }

  private decode(beat: BeatRef) {
    let pending = this.buffers.get(beat.gi);
    if (!pending) {
      pending = fetch(url(beat), {signal: AbortSignal.timeout(20000)})
        .then(response => {
          if (!response.ok) throw new Error("Audio " + response.status);
          return response.arrayBuffer();
        })
        .then(bytes => this.context.decodeAudioData(bytes));
      this.buffers.set(beat.gi, pending);
      pending.catch(() => this.buffers.delete(beat.gi));
    }
    return pending;
  }

  select(beat: BeatRef, next?: BeatRef) {
    if (this.id === beat.gi) return;
    this.rewind();
    this.id = beat.gi;
    this.duration = Infinity;
    for (const id of this.buffers.keys()) {
      if (id !== beat.gi && id !== next?.gi) this.buffers.delete(id);
    }
    void this.decode(beat);
    if (next) void this.decode(next);
  }

  async play(beat: BeatRef, onFailure: () => void) {
    if (this.ended || this.node) return;
    this.error = false;
    const ticket = ++this.serial;
    try {
      await this.context.resume();
      const buffer = await this.decode(beat);
      if (ticket !== this.serial) return;
      this.duration = buffer.duration;
      const begin = () => {
        if (ticket !== this.serial) return;
        const source = this.context.createBufferSource();
        source.buffer = buffer;
        source.connect(this.out);
        this.start = this.context.currentTime + (this.offset ? 0.04 : 0.35);
        source.onended = () => {
          if (ticket !== this.serial) return;
          this.offset = buffer.duration;
          this.ended = true;
          this.node = undefined;
          source.disconnect();
        };
        this.node = source;
        source.start(this.start, this.offset);
      };
      // Wait for the first scene paint before scheduling new speech.
      this.frames = requestAnimationFrame(() => {
        this.frames = requestAnimationFrame(begin);
      });
    } catch {
      if (ticket !== this.serial) return;
      this.error = true;
      onFailure();
    }
  }
}
