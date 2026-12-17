import { useLayoutEffect, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { project } from "../lib/geo";
import type { Heightfield } from "../lib/heightfield";
import type { CameraCue } from "../score/types";
import { groundY } from "./Terrain";

export const CAM_K = 0.035;
const TILT = 0.78; // horizontal offset per unit of altitude, gives a ~38° look-down // metres -> world units, same exaggeration as the terrain

export function CameraRig({
  cue,
  cueKey,
  hf,
  controls,
}: {
  cue?: CameraCue;
  cueKey: number;
  hf: Heightfield;
  controls: React.RefObject<{ target: THREE.Vector3; update: () => void } | null>;
}) {
  const { camera,frameloop } = useThree();
  const fromPos = useRef(new THREE.Vector3());
  const fromTarget = useRef(new THREE.Vector3());
  const toPos = useRef(new THREE.Vector3());
  const toTarget = useRef(new THREE.Vector3());
  const startAt = useRef(0);
  const duration = useRef(1);
  const primed = useRef(false);

  useLayoutEffect(() => {
    if (!cue) return;
    const [lx, lz] = project(cue.lookLon ?? cue.lon, cue.lookLat ?? cue.lat);
    const y = cue.alt * CAM_K;
    // always frame from the south-west: a consistent, readable oblique
    toPos.current.set(lx - y * TILT * 0.22, y, lz + y * TILT);
    toTarget.current.set(lx, groundY(hf, cue.lookLon ?? cue.lon, cue.lookLat ?? cue.lat) + 8, lz);

    if (!primed.current) {
      fromPos.current.copy(toPos.current);fromTarget.current.copy(toTarget.current);
      camera.position.copy(toPos.current);
      if (controls.current) controls.current.target.copy(toTarget.current);
      primed.current = true;
      return;
    }
    fromPos.current.copy(camera.position);
    fromTarget.current.copy(controls.current?.target ?? toTarget.current.clone());
    startAt.current = performance.now();
    duration.current = Math.max(0.6, cue.duration ?? 2.4) * 1000;
  }, [cueKey, cue, camera, controls, hf]);

  useFrame(() => {
    if (!primed.current || !controls.current) return;
    const k = frameloop==='demand' ? 1 : Math.min(1, (performance.now() - startAt.current) / duration.current);
    const e = k * k * (3 - 2 * k);
    camera.position.lerpVectors(fromPos.current, toPos.current, e);
    controls.current.target.lerpVectors(fromTarget.current, toTarget.current, e);
    controls.current.update();
  });

  return null;
}
