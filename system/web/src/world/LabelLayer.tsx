import { useEffect, useMemo } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { project } from "../lib/geo";
import type { Heightfield } from "../lib/heightfield";
import type { Lesson } from "../score/types";
import { groundY } from "./Terrain";

type Props = {
  hf: Heightfield;
  lesson: Lesson;
  focus: Set<string>;
  container: HTMLDivElement | null;
};

/** Places get their labels written straight into a DOM layer so Chinese type
 *  stays crisp and we can stagger overlaps by hand. */
export function LabelLayer({ hf, lesson, focus, container }: Props) {
  const { camera, size } = useThree();
  const v = useMemo(() => new THREE.Vector3(), []);
  const nodes = useMemo(() => {
    if (!container) return new Map<string, HTMLDivElement>();
    const map = new Map<string, HTMLDivElement>();
    for (const [key, p] of Object.entries(lesson.places)) {
      const el = document.createElement("div");
      el.className = "place-label";
      el.textContent = p.name;
      container.appendChild(el);
      map.set(key, el);
    }
    return map;
  }, [container, lesson]);

  useEffect(() => {
    return () => {
      nodes.forEach((el) => el.remove());
    };
  }, [nodes]);

  useFrame(() => {
    const used: { x: number; y: number }[] = [];
    for (const [key, el] of nodes) {
      const p = lesson.places[key];
      const active = focus.has(key);
      if (!active) {
        el.style.opacity = "0";
        continue;
      }
      const [x, z] = project(p.lon, p.lat);
      v.set(x, groundY(hf, p.lon, p.lat) + 10, z).project(camera);
      const sx = ((v.x + 1) / 2) * size.width;
      const sy = ((1 - v.y) / 2) * size.height;
      let dy = 0;
      for (const u of used) {
        if (Math.abs(u.x - sx) < 54 && Math.abs(u.y + dy - sy) < 22) dy += 20;
      }
      used.push({ x: sx, y: sy + dy });
      el.style.opacity = "1";
      el.style.transform = `translate(-50%, -50%) translate(${sx}px, ${sy + dy}px)`;
    }
  });

  return null;
}
