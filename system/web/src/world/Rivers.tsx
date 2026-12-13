import { useEffect, useMemo, useState } from "react";
import * as THREE from "three";
import { project } from "../lib/geo";
import type { Heightfield } from "../lib/heightfield";
import { groundY } from "./Terrain";

type RiverData = { lines: [number, number][][]; source?: string };

export function Rivers({ hf }: { hf: Heightfield }) {
  const [data, setData] = useState<RiverData | null>(null);

  useEffect(() => {
    let alive = true;
    fetch("./data/geo/rivers.json")
      .then((r) => r.json())
      .then((d) => alive && setData(d))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  const geometry = useMemo(() => {
    if (!data) return null;
    const pos: number[] = [];
    const alpha: number[] = [];
    for (const line of data.lines) {
      for (let i = 0; i < line.length - 1; i++) {
        for (const p of [line[i], line[i + 1]]) {
          const [x, z] = project(p[0], p[1]);
          pos.push(x, groundY(hf, p[0], p[1]) + 2.5, z);
          alpha.push(1);
        }
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    return g;
  }, [data, hf]);

  if (!geometry) return null;

  return (
    <lineSegments geometry={geometry} frustumCulled={false} renderOrder={3}>
      <lineBasicMaterial color="#1d3d45" transparent opacity={0.8} depthWrite={false} depthTest={false} />
    </lineSegments>
  );
}
