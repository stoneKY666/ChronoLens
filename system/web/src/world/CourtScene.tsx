import { useMemo, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";

/**
 * 第五幕的“权力场”：四座石碑，四条丝线。
 * 朝廷与军中看到的是同一组事实，只是镜头不同——石碑不会因为视角而改变。
 */
const FIGURES = [
  { id: "gaozong", name: "宋高宗", pos: [-146, 0, -186], w: 42, h: 206, tone: "#c3b48f" },
  { id: "qinhui", name: "秦桧", pos: [-62, 0, 18], w: 30, h: 128, tone: "#8d6f5e" },
  { id: "zhangjun", name: "张俊", pos: [62, 0, 18], w: 30, h: 120, tone: "#7d7a6a" },
  { id: "yuefei", name: "岳飞", pos: [0, 0, 86], w: 38, h: 168, tone: "#d8b25a" },
];

const THREADS: [string, string, number][] = [
  ["gaozong", "qinhui", 0],
  ["gaozong", "yuefei", 0.35],
  ["qinhui", "zhangjun", 0.5],
  ["zhangjun", "yuefei", 0.7],
];

type Viewpoint = "court" | "camp";

// 军中视角多两个人：岳云、张宪。他们不在“朝廷”那一幕里出场。
const CAMP_FIGURES = [
  { id: "yueyun", name: "岳云", pos: [-92, 0, 126], w: 22, h: 96, tone: "#b89a62" },
  { id: "zhangxian", name: "张宪", pos: [92, 0, 126], w: 22, h: 92, tone: "#a8935f" },
];

const CAMP_THREADS: [string, string, number][] = [
  ["yuefei", "yueyun", 0.1],
  ["yuefei", "zhangxian", 0.2],
];

const BY_ID: Record<string, (typeof FIGURES)[number]> = Object.fromEntries(
  [...FIGURES, ...CAMP_FIGURES].map((f) => [f.id, f]),
);

export function CourtScene({ beatIndex, viewpoint, clock, start }: { clock:import("../player/clock").Clock; start:number; beatIndex: number; viewpoint: Viewpoint }) {
  const { camera } = useThree();
  const group = useRef<THREE.Group>(null);
  const tokens = useRef<THREE.Group>(null);


  const steleGeo = useMemo(() => new THREE.BoxGeometry(1, 1, 1), []);
  const figures = viewpoint === "camp" ? [...FIGURES, ...CAMP_FIGURES] : FIGURES;
  const threads = viewpoint === "camp" ? [...THREADS.slice(0, 3), ...CAMP_THREADS] : THREADS;

  useFrame(() => {
    const t = clock.t-start;
    // 两个机位：宫城俯瞰权力三角，或贴近鄂州营帐
    const k = Math.min(1, t / 10);
    if (viewpoint === "court") {
      camera.position.set(96 - k * 14, 212 - k * 22, 468 - k * 46);
      camera.lookAt(-44, 96, -46);
    } else {
      camera.position.set(-8 + Math.sin(t * 0.07) * 10, 132 - k * 14, 352 - k * 30);
      camera.lookAt(0, 84, 78);
    }

    if (tokens.current) {
      tokens.current.children.forEach((child, i) => {
        const drop = (t * 0.9 - i * 0.22) % 6.5;
        const y = drop < 0 ? 320 : 320 - drop * 48;
        child.position.y = beatIndex === 0 ? y : -400;
        child.rotation.z = Math.sin(t * 1.4 + i) * 0.35;
        child.rotation.y = Math.sin(t * 0.9 + i) * 0.3;
      });
    }

    if (group.current) {
      group.current.rotation.y = Math.sin(t * 0.05) * 0.04;
    }
  });

  return (
    <group ref={group}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1, 0]}>
        <circleGeometry args={[380, 72]} />
        <meshBasicMaterial color="#0b0e0f" />
      </mesh>
      {[120, 190, 265].map((r) => (
        <mesh key={r} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.4, 0]}>
          <ringGeometry args={[r, r + 1.1, 96]} />
          <meshBasicMaterial color="#d8b25a" transparent opacity={0.10} side={THREE.DoubleSide} />
        </mesh>
      ))}
      <pointLight position={[0, 260, 120]} intensity={3.2} distance={700} color="#ffe6b8" />

      {figures.map((f, i) => {
        const dark = (f.id === "yuefei" && beatIndex >= 4) || (f.id === "qinhui" && beatIndex >= 4);
        return (
          <group key={f.id} position={f.pos as [number, number, number]}>
            <mesh geometry={steleGeo} scale={[f.w, f.h, 12]} position={[0, f.h / 2, 0]}>
              <meshStandardMaterial
                color={dark ? "#1b1f20" : f.tone}
                roughness={0.82}
                metalness={0.12}
                emissive={dark ? "#000000" : f.tone}
                emissiveIntensity={0.03 + (beatIndex === i + 1 ? 0.10 : 0)}
              />
            </mesh>
            <mesh position={[0, f.h * 0.62, 7.2]}>
              <planeGeometry args={[f.w * 0.62, f.h * 0.42]} />
              <meshBasicMaterial map={nameTexture(f.name)} transparent opacity={dark ? 0.25 : 0.92} />
            </mesh>
            <pointLight position={[0, f.h + 12, 26]} intensity={dark ? 0 : 2.2} distance={120} color={f.tone} />
          </group>
        );
      })}

      {threads.map(([a, b, at], i) => (
        <Thread key={i} from={a} to={b} appearAt={at} beatIndex={beatIndex} index={i} time={()=>clock.t-start} />
      ))}

      <group ref={tokens}>
        {Array.from({ length: 12 }).map((_, i) => (
          <mesh key={i} position={[(i - 5.5) * 11, 0, 150]} rotation={[0, 0, 0]}>
            <planeGeometry args={[3.4, 4.6]} />
            <meshBasicMaterial color={i % 3 === 0 ? "#ffe6a8" : "#d8b25a"} side={THREE.DoubleSide} transparent opacity={0.95} />
          </mesh>
        ))}
      </group>
    </group>
  );
}

function Thread({ from, to, appearAt, beatIndex, index,time }: { time:()=>number; from: string; to: string; appearAt: number; beatIndex: number; index: number }) {
  const a = BY_ID[from];
  const b = BY_ID[to];
  const cut = (from === "yuefei" || to === "yuefei") && beatIndex >= 4;

  const { geometry, material } = useMemo(() => {
    const p0 = new THREE.Vector3(a.pos[0], a.h * 0.78, a.pos[2]);
    const p1 = new THREE.Vector3(b.pos[0], b.h * 0.78, b.pos[2]);
    const mid = p0.clone().add(p1).multiplyScalar(0.5);
    mid.y -= 26;
    const curve = new THREE.QuadraticBezierCurve3(p0, mid, p1);
    const geo = new THREE.TubeGeometry(curve, 40, 1.5, 5, false);
    const mat = new THREE.MeshBasicMaterial({ color: "#d8b25a", transparent: true, opacity: 0.12, blending: THREE.AdditiveBlending, depthWrite: false });
    return { geometry: geo, material: mat };
  }, [a, b]);

  useFrame(() => {
    const t = time();
    if (cut) {
      material.opacity = 0;
      return;
    }
    const base = appearAt > 0 && beatIndex < 2 ? 0.14 : 0.62;
    material.opacity = Math.min(0.9, base + Math.sin(t * 1.2 + index) * 0.14);
    material.color.set(beatIndex >= 3 && index >= 2 ? "#c9553f" : "#d8b25a");
  });

  return <mesh geometry={geometry} material={material} />;
}

const texCache = new Map<string, THREE.Texture>();
function nameTexture(name: string) {
  const hit = texCache.get(name);
  if (hit) return hit;
  const c = document.createElement("canvas");
  c.width = 128;
  c.height = 512;
  const ctx = c.getContext("2d")!;
  ctx.clearRect(0, 0, c.width, c.height);
  ctx.fillStyle = "#f2e6c8";
  ctx.font = "64px 'Songti SC', 'STSong', serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  const step = Math.min(84, 420 / name.length);
  const y0 = 256 - ((name.length - 1) * step) / 2;
  [...name].forEach((ch, i) => ctx.fillText(ch, 64, y0 + i * step));
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  texCache.set(name, tex);
  return tex;
}
