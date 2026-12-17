#!/usr/bin/env python3
"""Bake a terrain heightmap for the lesson from public Terrarium tiles.

Source: https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png
Derived from SRTM / ETOPO — public domain.  Tiles are cached on disk so the
bake step works offline after the first run.

Output
  data/dem/china_height.png   RGB, terrarium encoding: h = (r*256 + g + b/256) - 32768
  data/dem/dem.json           bbox, size, encoding, source note

Usage: python3 legacy/system/tools/build_dem.py [--z 5] [--out data/dem]
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
UA = "Mozilla/5.0 (compatible; lesson-terrain-bake/1.0)"

# roughly China + the Song/Jin theatre; generous on purpose so camera moves never
# run off the edge
BBOX = dict(west=100.0, east=125.0, south=18.0, north=45.0)


def lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    lat_r = math.radians(max(min(lat, 85.0), -85.0))
    y = int((1.0 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2.0 * n)
    return x, y


def tile_to_lonlat(x: int, y: int, z: int) -> tuple[float, float]:
    n = 2 ** z
    lon = x / n * 360.0 - 180.0
    lat_r = math.atan(math.sinh(math.pi * (1 - 2 * y / n)))
    return lon, math.degrees(lat_r)


def fetch_tile(z: int, x: int, y: int, cache: Path) -> Image.Image:
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / f"{z}_{x}_{y}.png"
    if path.exists() and path.stat().st_size > 100:
        return Image.open(path).convert("RGB")
    req = urllib.request.Request(TILE_URL.format(z=z, x=x, y=y), headers={"User-Agent": UA})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            if len(data) < 100:
                raise IOError("short tile")
            path.write_bytes(data)
            return Image.open(io.BytesIO(data)).convert("RGB")
        except Exception as exc:  # noqa: BLE001
            wait = 2 ** attempt
            print(f"  tile {z}/{x}/{y} failed ({exc}); retry in {wait}s", file=sys.stderr)
            time.sleep(wait)
    raise SystemExit(f"could not fetch tile {z}/{x}/{y}")


def decode(arr: np.ndarray) -> np.ndarray:
    r, g, b = arr[..., 0].astype(np.float32), arr[..., 1].astype(np.float32), arr[..., 2].astype(np.float32)
    return r * 256.0 + g + b / 256.0 - 32768.0


def encode(height: np.ndarray) -> np.ndarray:
    """Terrarium packing: v = h + 32768 -> R = (v >> 8) & 255, G = v & 255, B = frac(v) * 256.

    Getting these weights wrong (24-bit instead of 16-bit) silently flattens the
    whole terrain, so this is the one function to unit-test.
    """
    v = np.clip(height + 32768.0, 0, 65535.999)
    r = (np.floor(v / 256.0)).astype(np.uint32) & 255
    g = (np.floor(v)).astype(np.uint32) & 255
    b = (np.floor((v - np.floor(v)) * 256.0)).astype(np.uint32) & 255
    return np.stack([r, g, b], axis=-1).astype(np.uint8)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--z", type=int, default=5)
    ap.add_argument("--out", default="legacy/system/data/dem")
    ap.add_argument("--width", type=int, default=768)
    ap.add_argument("--name", default="china_height")
    ap.add_argument("--bbox", default="", help="west,east,south,north")
    args = ap.parse_args()
    if args.bbox:
        w, e, s_, n = [float(x) for x in args.bbox.split(",")]
        BBOX.update(west=w, east=e, south=s_, north=n)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cache = out / "tiles"

    x0, y0 = lonlat_to_tile(BBOX["west"], BBOX["north"], args.z)
    x1, y1 = lonlat_to_tile(BBOX["east"], BBOX["south"], args.z)
    xs, ys = range(x0, x1 + 1), range(y0, y1 + 1)
    print(f"z={args.z}  tiles x {x0}..{x1}  y {y0}..{y1}  ({len(list(xs))*len(list(ys))} tiles)")

    rows = []
    for y in ys:
        row = []
        for x in xs:
            img = fetch_tile(args.z, x, y, cache)
            row.append(np.asarray(img))
            print(f"  ok {x},{y}", file=sys.stderr)
        rows.append(np.concatenate(row, axis=1))
    mosaic = np.concatenate(rows, axis=0)
    height = decode(mosaic)

    # pixel -> lon/lat bounds of the mosaic
    m_west, m_north = tile_to_lonlat(x0, y0, args.z)
    m_east, m_south = tile_to_lonlat(x1 + 1, y1 + 1, args.z)
    mh, mw = height.shape
    print(f"mosaic {mw}x{mh}  extent {m_west:.3f},{m_north:.3f} .. {m_east:.3f},{m_south:.3f}")
    print(f"height range {height.min():.0f} .. {height.max():.0f} m")

    # crop to bbox in pixel space (linear is fine at this scale)
    def to_px(lon: float, lat: float) -> tuple[int, int]:
        px = (lon - m_west) / (m_east - m_west) * mw
        # approximate: lat->y via mercator
        y = (math.log(math.tan(math.radians(90 + lat) / 2)) - math.log(math.tan(math.radians(90 + m_north) / 2)))
        y /= (math.log(math.tan(math.radians(90 + m_south) / 2)) - math.log(math.tan(math.radians(90 + m_north) / 2)))
        return int(px), int(y * mh)

    px0, py0 = to_px(BBOX["west"], BBOX["north"])
    px1, py1 = to_px(BBOX["east"], BBOX["south"])
    crop = height[py0:py1, px0:px1]
    print(f"crop {crop.shape[1]}x{crop.shape[0]}")

    ratio = args.width / crop.shape[1]
    target = (args.width, int(round(crop.shape[0] * ratio)))
    # resize in float space so the encode stays monotonic
    small = np.asarray(Image.fromarray(crop.astype(np.float32), mode="F").resize(target, Image.BILINEAR))
    print(f"resized {target[0]}x{target[1]}  range {small.min():.0f}..{small.max():.0f} m")

    png = encode(small)
    Image.fromarray(png, mode="RGB").save(out / f"{args.name}.png", optimize=True)

    meta = {
        "encoding": "terrarium",
        "formula": "h = (r*256 + g + b/256) - 32768",
        "source": "Terrarium tiles (SRTM/ETOPO derived, public domain)",
        "z": args.z,
        "bbox": BBOX,
        "size": [int(target[0]), int(target[1])],
        "min_m": float(small.min()),
        "max_m": float(small.max()),
        "note": "Stylised relief basemap. No political or historical boundaries are drawn.",
    }
    (out / f"{args.name}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", out / f"{args.name}.png", (out / f"{args.name}.png").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
