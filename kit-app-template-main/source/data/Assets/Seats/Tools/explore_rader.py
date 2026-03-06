"""Explore RADER LINE entities: how many boundary lines per section, geometry."""
import ezdxf, os, math
import numpy as np
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.normpath(os.path.join(SCRIPT_DIR, "..")), "Data")
DXF_PATH = os.path.join(DATA_DIR, "260113 Scandinavium Arenaplan.dxf")

doc = ezdxf.readfile(DXF_PATH)
msp = doc.modelspace()

# Parse RADER lines
rader_lines = defaultdict(list)
for e in msp.query("LINE"):
    layer = e.dxf.layer.strip()
    if "RADER" not in layer or "-" not in layer:
        continue
    section = layer.split("-", 1)[0]
    tier_part = layer.split("-", 1)[1]
    if "TELE_2" in tier_part:
        tier = "lower2"
    elif "TELE" in tier_part:
        tier = "lower"
    else:
        tier = "upper"
    sx, sy = e.dxf.start.x, e.dxf.start.y
    ex, ey = e.dxf.end.x, e.dxf.end.y
    rader_lines[(section, tier)].append(((sx, sy), (ex, ey)))

# Parse seat texts for coordinate reference
seat_texts = defaultdict(list)
for e in msp.query("TEXT"):
    layer = e.dxf.layer.strip()
    if "STOLNUMMER" not in layer or "-" not in layer:
        continue
    section = layer.split("-", 1)[0]
    seat_texts[section].append((e.dxf.insert.x, e.dxf.insert.y))

# Analyze each section's RADER
print("=== RADER LINES per (section, tier) ===")
for (sec, tier) in sorted(rader_lines.keys()):
    lines = rader_lines[(sec, tier)]
    print(f"\n  {sec}-{tier}: {len(lines)} lines")

    # Try to group lines into boundary curves by connecting endpoints
    # Lines sharing an endpoint (within tolerance) are part of the same boundary
    tol = 10.0  # mm
    endpoints = []
    for (sx, sy), (ex, ey) in lines:
        endpoints.append((sx, sy))
        endpoints.append((ex, ey))

    # Build adjacency: lines sharing an endpoint
    adj = defaultdict(set)
    for i, ((s1x, s1y), (e1x, e1y)) in enumerate(lines):
        for j, ((s2x, s2y), (e2x, e2y)) in enumerate(lines):
            if i >= j:
                continue
            pts1 = [(s1x, s1y), (e1x, e1y)]
            pts2 = [(s2x, s2y), (e2x, e2y)]
            for p1 in pts1:
                for p2 in pts2:
                    if math.hypot(p1[0]-p2[0], p1[1]-p2[1]) < tol:
                        adj[i].add(j)
                        adj[j].add(i)

    # Connected components = boundaries
    visited = set()
    boundaries = []
    for i in range(len(lines)):
        if i in visited:
            continue
        component = set()
        stack = [i]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            component.add(cur)
            stack.extend(adj[cur] - visited)
        boundaries.append(component)

    # Compute boundary centroids
    boundary_centroids = []
    for b in boundaries:
        all_pts = []
        for li in b:
            (sx, sy), (ex, ey) = lines[li]
            all_pts.extend([(sx, sy), (ex, ey)])
        cx = np.mean([p[0] for p in all_pts])
        cy = np.mean([p[1] for p in all_pts])
        boundary_centroids.append((cx, cy, len(b)))

    print(f"    Boundaries: {len(boundaries)} "
          f"(segments/boundary: {[len(b) for b in sorted(boundaries, key=lambda b: -len(b))]})")

    if (sec, tier) == ("A", "upper") and len(boundaries) > 0:
        # Detailed dump for section A
        print(f"    Boundary centroids:")
        for i, (cx, cy, n_segs) in enumerate(sorted(boundary_centroids, key=lambda b: (b[0], b[1]))):
            print(f"      [{i}] centroid=({cx:9.1f}, {cy:9.1f}) segments={n_segs}")
