// Equirectangular world projection, used by every view so they share one space.
// 1 world unit = 1 km. North is -Z, east is +X, so the map reads like a sheet.

export const LON0 = 114.0;
export const LAT0 = 32.0;
const KM_PER_DEG = 111.0;
const KX = KM_PER_DEG * Math.cos((LAT0 * Math.PI) / 180);

export const BBOX = { west: 104, east: 124, south: 22, north: 42 };

export const WORLD = {
  width: (BBOX.east - BBOX.west) * KX,
  depth: (BBOX.north - BBOX.south) * KM_PER_DEG,
  kx: KX,
};

export function project(lon: number, lat: number): [number, number] {
  return [(lon - LON0) * KX, -(lat - LAT0) * KM_PER_DEG];
}

export function unproject(x: number, z: number): [number, number] {
  return [x / KX + LON0, -z / KM_PER_DEG + LAT0];
}

// Mercator helpers: the DEM we baked is a Mercator mosaic, so vertical sampling
// must follow the same curve or the terrain shears.
export function mercY(lat: number): number {
  return Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
}

export function invMercY(y: number): number {
  return (Math.atan(Math.exp(y)) * 360) / Math.PI - 90;
}

export type LonLat = { lon: number; lat: number };
