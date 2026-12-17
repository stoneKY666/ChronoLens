import { BBOX, mercY } from "./geo";

export type DemMeta = {
  encoding: string;
  bbox: { west: number; east: number; south: number; north: number };
  size: [number, number];
  min_m: number;
  max_m: number;
  source: string;
  note: string;
};

export type Heightfield = {
  meta: DemMeta;
  /** elevations in metres, row-major, north at row 0 */
  data: Float32Array;
  w: number;
  h: number;
  sample(lon: number, lat: number): number;
};

/** Terrarium decode: h = (r*256 + g + b/256) - 32768 */
export async function loadHeightfield(url = "./data/dem/theatre.png", metaUrl = "./data/dem/theatre.json"): Promise<Heightfield> {
  const meta: DemMeta = await fetch(metaUrl).then((r) => r.json());
  const img = await new Promise<HTMLImageElement>((resolve, reject) => {
    const el = new Image();
    el.onload = () => resolve(el);
    el.onerror = reject;
    el.src = url;
  });
  const canvas = document.createElement("canvas");
  canvas.width = img.width;
  canvas.height = img.height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(img, 0, 0);
  const { data: px } = ctx.getImageData(0, 0, img.width, img.height);

  const w = img.width;
  const h = img.height;
  const data = new Float32Array(w * h);
  for (let i = 0, p = 0; i < data.length; i++, p += 4) {
    data[i] = px[p] * 256 + px[p + 1] + px[p + 2] / 256 - 32768;
  }

  const b = meta.bbox ?? BBOX;
  const yTop = mercY(b.north);
  const yBottom = mercY(b.south);
  const span = yTop - yBottom;

  function sample(lon: number, lat: number): number {
    const fx = ((lon - b.west) / (b.east - b.west)) * (w - 1);
    const fy = ((yTop - mercY(lat)) / span) * (h - 1);
    if (fx < 0 || fy < 0 || fx > w - 1 || fy > h - 1) return 0;
    const x0 = Math.floor(fx);
    const y0 = Math.floor(fy);
    const x1 = Math.min(x0 + 1, w - 1);
    const y1 = Math.min(y0 + 1, h - 1);
    const tx = fx - x0;
    const ty = fy - y0;
    const a = data[y0 * w + x0];
    const bb = data[y0 * w + x1];
    const c = data[y1 * w + x0];
    const d = data[y1 * w + x1];
    return (a * (1 - tx) + bb * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty;
  }

  return { meta, data, w, h, sample };
}
