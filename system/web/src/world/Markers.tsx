import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { project } from "../lib/geo";
import type { Heightfield } from "../lib/heightfield";
import type { Lesson } from "../score/types";
import { groundY } from "./Terrain";

type Props = {
  hf: Heightfield;
  lesson: Lesson;
  focus: Set<string>;
  onSelect?: (key: string) => void;
};

export function Markers({ hf, lesson, focus, onSelect }: Props) {
  return (
    <group>
      {Object.entries(lesson.places).map(([key, p]) => (
        <Marker
          key={key}
          id={key}
          lon={p.lon}
          lat={p.lat}
          hf={hf}
          active={focus.has(key)}
          onSelect={onSelect}
        />
      ))}
    </group>
  );
}

function Marker({
  id,
  lon,
  lat,
  hf,
  active,
  onSelect,
}: {
  id: string;
  lon: number;
  lat: number;
  hf: Heightfield;
  active: boolean;
  onSelect?: (key: string) => void;
}) {
  const [x, z] = project(lon, lat);
  const y = groundY(hf, lon, lat);
  const ring = useRef<THREE.Sprite>(null);
  const glow = useRef<THREE.Sprite>(null);
  const scale = useRef(0);

  const sprite = useMemo(() => makeGlowTexture(), []);
  const ringTex = useMemo(() => makeRingTexture(), []);

  useFrame((state, dt) => {
    const target = active ? 1 : 0.28;
    scale.current += (target - scale.current) * Math.min(1, dt * 6);
    const s = scale.current;
    if (glow.current) glow.current.scale.setScalar(0.03 + 0.05 * s);
    if (ring.current) {
      const pulse = 0.034 + 0.008 * Math.sin(state.clock.elapsedTime * 1.6);
      ring.current.scale.setScalar(pulse);
      (ring.current.material as THREE.SpriteMaterial).opacity = 0.18 + 0.5 * s;
    }
  });

  return (
    <group position={[x, y, z]}>
      <sprite ref={glow} scale={[0.055, 0.055, 1]} onClick={() => onSelect?.(id)}>
        <spriteMaterial map={sprite} color={active ? "#ffd98a" : "#7fd6d0"} transparent depthWrite={false} blending={THREE.AdditiveBlending} opacity={0.95} sizeAttenuation={false} />
      </sprite>
      <sprite ref={ring} scale={[0.03, 0.03, 1]}>
        <spriteMaterial map={ringTex} color={active ? "#ffd98a" : "#7fd6d0"} transparent opacity={0.55} depthWrite={false} blending={THREE.AdditiveBlending} sizeAttenuation={false} />
      </sprite>

    </group>
  );
}

function makeGlowTexture() {
  const size = 128;
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const ctx = c.getContext("2d")!;
  const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  g.addColorStop(0, "rgba(255,255,255,1)");
  g.addColorStop(0.25, "rgba(255,235,180,0.55)");
  g.addColorStop(1, "rgba(255,220,150,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeRingTexture() {
  const size = 128;
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const ctx = c.getContext("2d")!;
  ctx.strokeStyle = "rgba(255,255,255,0.9)";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.arc(size / 2, size / 2, size / 2 - 6, 0, Math.PI * 2);
  ctx.stroke();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}
