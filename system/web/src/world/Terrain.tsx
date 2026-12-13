import { useMemo } from "react";
import * as THREE from "three";
import { WORLD, project, unproject } from "../lib/geo";
import type { Heightfield } from "../lib/heightfield";

/** metres -> world units. Regional maps need a big vertical exaggeration or
 *  the relief reads as a flat sheet. 0.03 means 1000 m becomes 30 km. */
export const VEX = 0.03;

const vertexShader = /* glsl */ `
  attribute float aElev;
  varying float vElev;
  varying vec3 vNormalW;
  varying vec3 vPosW;
  varying vec2 vUv;
  void main() {
    vElev = aElev;
    vUv = uv;
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vPosW = wp.xyz;
    vNormalW = normalize(mat3(modelMatrix) * normal);
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

const fragmentShader = /* glsl */ `
  precision highp float;
  uniform vec3 uLightDir;
  uniform vec3 uFogColor;
  uniform float uFogDensity;
  varying float vElev;
  varying vec3 vNormalW;
  varying vec3 vPosW;
  varying vec2 vUv;

  float hash(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
  }

  void main() {
    float e = vElev;

    vec3 deep    = vec3(0.055, 0.115, 0.130);
    vec3 shallow = vec3(0.115, 0.235, 0.240);
    vec3 plain   = vec3(0.560, 0.500, 0.372);
    vec3 hill    = vec3(0.430, 0.545, 0.415);
    vec3 rock    = vec3(0.330, 0.390, 0.375);
    vec3 snow    = vec3(0.880, 0.855, 0.775);

    vec3 col;
    if (e < 0.0) {
      col = mix(deep, shallow, smoothstep(-4200.0, 0.0, e));
    } else {
      col = mix(plain, hill, smoothstep(120.0, 900.0, e));
      col = mix(col, rock, smoothstep(1100.0, 2400.0, e));
      col = mix(col, snow, smoothstep(3400.0, 5200.0, e));
    }

    float band = fract(e / 480.0);
    float line = smoothstep(0.0, 0.045, band) * smoothstep(1.0, 0.955, band);
    col *= mix(0.93, 1.0, line);

    float grain = hash(vUv * vec2(900.0, 1200.0));
    col *= 0.95 + 0.05 * grain;

    // 细节法线：用两层噪声扰动，避免低分辨率高程被放大成一坨塑料
    float n1 = hash(floor(vPosW.xz * 0.35));
    float n2 = hash(floor(vPosW.xz * 1.7) + 13.0);
    vec3 N = normalize(vNormalW + vec3(n1 - 0.5, 0.0, n2 - 0.5) * 0.28);
    float ndl = clamp(dot(N, normalize(uLightDir)), 0.0, 1.0);
    float slope = 1.0 - N.y;
    col *= 1.0 - slope * 0.18;
    vec3 V = normalize(cameraPosition - vPosW);
    float rim = pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 2.4);

    col *= 0.62 + 0.52 * ndl;
    col += rim * vec3(0.16, 0.20, 0.16);

    float d = length(cameraPosition - vPosW);
    float f = 1.0 - exp(-pow(d * uFogDensity, 2.0));
    col = mix(col, uFogColor, clamp(f, 0.0, 0.85));

    // 边缘化进背景，像手卷的两端淡出
    float edge = smoothstep(0.0, 0.10, vUv.x) * smoothstep(1.0, 0.90, vUv.x)
               * smoothstep(0.0, 0.09, vUv.y) * smoothstep(1.0, 0.91, vUv.y);
    float alpha = mix(0.0, 1.0, edge);

    gl_FragColor = vec4(col, alpha);
  }
`;

export function Terrain({ hf, segments = 360 }: { hf: Heightfield; segments?: number }) {
  const geometry = useMemo(() => {
    const segX = segments;
    const segZ = Math.round((segments * WORLD.depth) / WORLD.width);
    const geo = new THREE.PlaneGeometry(WORLD.width, WORLD.depth, segX, segZ);
    geo.rotateX(-Math.PI / 2);

    const pos = geo.attributes.position as THREE.BufferAttribute;
    const elev = new Float32Array(pos.count);
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const z = pos.getZ(i);
      const [lon, lat] = unproject(x, z);
      const h = hf.sample(lon, lat);
      elev[i] = h;
      pos.setY(i, Math.max(h, -120) * VEX);
    }
    pos.needsUpdate = true;
    geo.setAttribute("aElev", new THREE.BufferAttribute(elev, 1));
    geo.computeVertexNormals();
    geo.computeBoundingSphere();
    return geo;
  }, [hf, segments]);

  const uniforms = useMemo(
    () => ({
      uLightDir: { value: new THREE.Vector3(-0.55, 0.62, 0.35).normalize() },
      uFogColor: { value: new THREE.Color("#1a1a16") },
      uFogDensity: { value: 0.00019 },
    }),
    [],
  );

  return (
    <mesh geometry={geometry} frustumCulled={false}>
      <shaderMaterial vertexShader={vertexShader} fragmentShader={fragmentShader} uniforms={uniforms} transparent />
    </mesh>
  );
}

/** small helper used by markers and routes: terrain height at a lon/lat, in world units */
export function groundY(hf: Heightfield, lon: number, lat: number): number {
  const [x, z] = project(lon, lat);
  void x;
  void z;
  return Math.max(hf.sample(lon, lat), -120) * VEX;
}
