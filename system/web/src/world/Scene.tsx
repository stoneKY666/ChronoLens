import { useRef } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import { Terrain } from "./Terrain";
import { Markers } from "./Markers";
import { Routes } from "./Routes";
import { Rivers } from "./Rivers";
import { CameraRig } from "./CameraRig";
import { LabelLayer } from "./LabelLayer";
import { CourtScene } from "./CourtScene";
import type { Heightfield } from "../lib/heightfield";
import type { BeatRef, Lesson } from "../score/types";

export function Scene({
  hf,
  lesson,
  beat,
  labels,
  viewpoint,clock,
}: {
  clock:import("../player/clock").Clock;
  hf: Heightfield;
  lesson: Lesson;
  beat: BeatRef;
  labels: HTMLDivElement | null;
  viewpoint: "court" | "camp" | null;
}) {
  const controls = useRef<any>(null);
  const focus = new Set(beat.beat.focus?.places ?? []);
  const routes = beat.beat.focus?.routes ?? [];
  const isCourt = beat.act.scene === "court";

  return (
    <Canvas
      frameloop={clock.playing&& !matchMedia("(prefers-reduced-motion: reduce)").matches?"always":"demand"}
      dpr={[1, 1.75]}
      camera={{ fov: 42, near: 1, far: 30000, position: [0, 2600, 2950] }}
      gl={{ antialias: true, powerPreference: "high-performance" }}
      onCreated={({ gl, scene }) => {
        gl.setClearColor("#100e0c");
        scene.fog = null;
      }}
    >
      {!isCourt && <ambientLight intensity={0.5} />}
      {!isCourt && <directionalLight position={[-1400, 2200, 900]} intensity={1.4} color="#ffe9c9" />}
      {isCourt ? (
        <>
          <ambientLight intensity={0.35} />
          <CourtScene clock={clock} start={beat.t0-beat.beat.t} beatIndex={beat.beatIndex} viewpoint={viewpoint ?? "court"} />
        </>
      ) : (
        <>
          <Terrain hf={hf} />
          <Rivers hf={hf} />
          <Routes hf={hf} lesson={lesson} active={routes} reveal={beat.beat.reveal ?? 1} />
          <Markers hf={hf} lesson={lesson} focus={focus} />
          <LabelLayer hf={hf} lesson={lesson} focus={focus} container={labels} />
          <CameraRig cue={beat.beat.camera} cueKey={beat.gi} hf={hf} controls={controls} />
        </>
      )}
      {!isCourt && <OrbitControls
        ref={controls as never}
        target={[0, 0, 0]}
        enablePan={false}
        minDistance={40}
        maxDistance={9000}
        maxPolarAngle={Math.PI * 0.49}
        enableDamping
        dampingFactor={0.08}
        rotateSpeed={0.45}
        zoomSpeed={0.7}
      />}
    </Canvas>
  );
}
