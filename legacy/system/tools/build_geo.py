#!/usr/bin/env python3
"""Clip Natural Earth rivers to the theatre bbox and emit a compact polyline set.

Source: Natural Earth 10m rivers + lake centre lines (public domain).
Output: data/geo/rivers.json  {"bbox": {...}, "lines": [[[lon,lat],...], ...]}

Usage: python3 legacy/system/tools/build_geo.py --shp /tmp/nerivers/ne_10m_rivers_lake_centerlines.shp
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import shapefile

BBOX = (104.0, 124.0, 22.0, 42.0)  # west, east, south, north


def inside(p):
    return BBOX[0] <= p[0] <= BBOX[1] and BBOX[2] <= p[1] <= BBOX[3]


def segment_hits_bbox(a, b):
    if inside(a) or inside(b):
        return True
    if max(a[0], b[0]) < BBOX[0] or min(a[0], b[0]) > BBOX[1]:
        return False
    if max(a[1], b[1]) < BBOX[2] or min(a[1], b[1]) > BBOX[3]:
        return False
    return True


def simplify(points, step_km=4.0):
    out = [points[0]]
    for p in points[1:]:
        q = out[-1]
        dx = (p[0] - q[0]) * 111.0 * math.cos(math.radians(32))
        dy = (p[1] - q[1]) * 111.0
        if math.hypot(dx, dy) >= step_km:
            out.append(p)
    if out[-1] != points[-1]:
        out.append(points[-1])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shp", required=True)
    ap.add_argument("--out", default="legacy/system/data/geo/rivers.json")
    args = ap.parse_args()

    r = shapefile.Reader(args.shp)
    lines = []
    total = 0
    for sr in r.iterShapeRecords():
        pts = sr.shape.points
        parts = list(sr.shape.parts) + [len(pts)]
        for i in range(len(parts) - 1):
            seg = [list(p) for p in pts[parts[i]:parts[i + 1]]]
            total += 1
            if len(seg) < 2:
                continue
            if not any(segment_hits_bbox(seg[k], seg[k + 1]) for k in range(len(seg) - 1)):
                continue
            pad = 0.4
            kept = [p for p in seg if BBOX[0] - pad <= p[0] <= BBOX[1] + pad and BBOX[2] - pad <= p[1] <= BBOX[3] + pad]
            if len(kept) < 2:
                kept = seg
            lines.append(simplify(kept))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "source": "Natural Earth 10m rivers + lake centre lines (public domain)",
        "bbox": BBOX,
        "note": "Clipped and decimated to ~4 km for the 3D basemap.",
        "count": len(lines),
        "lines": lines,
    }, ensure_ascii=False), encoding="utf-8")
    pts = sum(len(l) for l in lines)
    print(f"kept {len(lines)} of {total} parts, {pts} points -> {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
