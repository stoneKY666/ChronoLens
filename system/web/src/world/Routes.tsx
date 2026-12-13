import { useEffect, useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { project } from "../lib/geo";
import type { Heightfield } from "../lib/heightfield";
import type { Lesson } from "../score/types";
import { groundY } from "./Terrain";

const vertexShader = /* glsl */ `
  attribute float aT;
  varying float vT;
  void main() {
    vT = aT;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const fragmentShader = /* glsl */ `
  precision highp float;
  uniform float uReveal;
  uniform float uTime;
  uniform vec3 uColor;
  uniform float uOpacity;
  varying float vT;
  void main() {
    if (vT > uReveal) discard;
    float pulse = exp(-(uReveal - vT) * 14.0) * 1.1;
    float dash = 0.6 + 0.4 * sin((vT * 300.0) - uTime * 2.4);
    float a = uOpacity * (0.65 + 0.35 * dash) + pulse;
    vec3 col = uColor + pulse * vec3(0.30, 0.24, 0.10);
    gl_FragColor = vec4(col, clamp(a, 0.0, 1.0));
  }
`;

type Route = { id: string; points: THREE.Vector3[]; tone: "ink" | "gold" | "cut" };

export function Routes({ hf, lesson, active, reveal }: { hf: Heightfield; lesson: Lesson; active: string[]; reveal: number }) {
  const routes = useMemo(() => buildRoutes(hf, lesson), [hf, lesson]);
  return (
    <group>
      {Object.entries(routes).map(([id, r]) => (
        <RouteTube key={id} route={r} active={active.includes(id)} target={reveal} />
      ))}
    </group>
  );
}

function RouteTube({ route, active, target }: { route: Route; active: boolean; target: number }) {
  const shown = useRef(0);

  const geometry = useMemo(() => {
    const curve = new THREE.CatmullRomCurve3(route.points, false, "centripetal", 0.35);
    const segs = Math.max(80, route.points.length * 48);
    const geo = new THREE.TubeGeometry(curve, segs, 2.4, 6, false);
    const pos = geo.attributes.position as THREE.BufferAttribute;
    const uv = geo.attributes.uv as THREE.BufferAttribute;
    const t = new Float32Array(pos.count);
    for (let i = 0; i < pos.count; i++) t[i] = uv.getX(i);
    geo.setAttribute("aT", new THREE.BufferAttribute(t, 1));
    return geo;
  }, [route]);

  const material = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader,
        fragmentShader,
        uniforms: {
          uReveal: { value: 0 },
          uTime: { value: 0 },
          uColor: { value: new THREE.Color(route.tone === "gold" ? "#ffb03a" : route.tone === "cut" ? "#d0503a" : "#57c9c0") },
          uOpacity: { value: route.tone === "ink" ? 0.55 : 0.95 },
        },
        transparent: true,
        depthWrite: false,
        depthTest: false,
      }),
    [route],
  );

  useEffect(() => () => {
    geometry.dispose();
    material.dispose();
  }, [geometry, material]);

  useFrame((state, dt) => {
    const goal = active ? Math.max(0.001, target) : 0;
    shown.current += (goal - shown.current) * (state.frameloop==="demand"?1:Math.min(1, dt * 3.0));
    material.uniforms.uReveal.value = shown.current;
    material.uniforms.uTime.value = state.clock.elapsedTime;
  });

  return <mesh geometry={geometry} material={material} frustumCulled={false} renderOrder={4} />;
}

function buildRoutes(hf: Heightfield, lesson: Lesson): Record<string, Route> {
  const out: Record<string, Route> = {};
  for (const [id, r] of Object.entries(lesson.routes ?? {})) {
    const pts = r.places
      .map((k) => lesson.places[k])
      .filter(Boolean)
      .map((p) => {
        const [x, z] = project(p.lon, p.lat);
        return new THREE.Vector3(x, groundY(hf, p.lon, p.lat) + 8, z);
      });
    if (pts.length >= 2) out[id] = { id, points: pts, tone: (r.tone ?? "ink") as Route["tone"] };
  }
  return out;
}
