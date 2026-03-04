"""Extract seat data from Skandinavium DXF and assign rows.

Algorithm:
1. For each section, estimate the local center of curvature by intersecting
   perpendicular rays cast from each seat's rotation angle.
2. Compute each seat's radial distance from that center.
3. K-gap clustering on radial distances (k = expected rows from RADNUMMER).
4. Auto-increment k if within-row duplicate seat numbers remain.
5. Map clusters to row numbers from RADNUMMER labels.

Requires: ezdxf, numpy
"""

import ezdxf
import json
import math
import os
import random
from collections import Counter, defaultdict

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DXF_PATH = os.path.join(SCRIPT_DIR, "260113 Scandinavium Arenaplan.dxf")
OUTPUT_PATH = os.path.join(SCRIPT_DIR, "extracted_seats_with_rows.json")

# ---------------------------------------------------------------------------
# Layer classification
# ---------------------------------------------------------------------------

_LAYER_MAP = {
    "STOLNUMMER":        ("seat",      "upper"),
    "STOLNUMMER_TELE":   ("seat",      "lower"),
    "STOLNUMMER_TELE_2": ("seat",      "lower2"),
    "RADNUMMER":         ("row_label", "upper"),
    "RADNUMMER_TELE":    ("row_label", "lower"),
}


def classify_layer(layer: str):
    layer = layer.strip()
    if "STOLNR RULLSTOLSPLATS" in layer:
        return layer.split("-", 1)[0], "wheelchair", None
    if "EXTRA STOLNUMMER_TELE" in layer:
        return layer.split("-", 1)[0], "seat", "extra_lower"
    if "-" not in layer:
        return None, None, None
    section, rest = layer.split("-", 1)
    if rest in _LAYER_MAP:
        return section, *_LAYER_MAP[rest]
    return None, None, None


# ---------------------------------------------------------------------------
# DXF parsing
# ---------------------------------------------------------------------------

def parse_dxf(dxf_path):
    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()
    seats, row_labels, wheelchair = [], [], []

    for e in msp.query("TEXT"):
        layer = e.dxf.layer.strip()
        section, cat, tier = classify_layer(layer)
        if cat is None:
            continue
        rec = dict(section=section, text=e.dxf.text.strip(), tier=tier,
                   x=e.dxf.insert.x, y=e.dxf.insert.y,
                   rotation=float(getattr(e.dxf, "rotation", 0.0)), layer=layer)
        {"seat": seats, "row_label": row_labels, "wheelchair": wheelchair}[cat].append(rec)

    return seats, row_labels, wheelchair


# ---------------------------------------------------------------------------
# Center-of-curvature estimation
# ---------------------------------------------------------------------------

def _toward_center_sign(seats, gcx, gcy):
    """Return -1 if theta-90 points toward center, +1 if theta+90 does."""
    avg_x = float(np.mean([s["x"] for s in seats]))
    avg_y = float(np.mean([s["y"] for s in seats]))
    avg_t = math.radians(float(np.mean([s["rotation"] for s in seats])))

    to_c = (gcx - avg_x, gcy - avg_y)
    tc_len = math.hypot(*to_c)
    if tc_len < 1e-6:
        return -1
    tc = (to_c[0] / tc_len, to_c[1] / tc_len)

    d_minus = (math.sin(avg_t), -math.cos(avg_t))
    d_plus = (-math.sin(avg_t), math.cos(avg_t))

    return -1 if (d_minus[0] * tc[0] + d_minus[1] * tc[1]) >= \
                 (d_plus[0] * tc[0] + d_plus[1] * tc[1]) else 1


def estimate_center(seats, sign, max_pairs=3000, max_dist=400000):
    """Estimate center of curvature by intersecting toward-center rays."""
    rads = [(s["x"], s["y"], math.radians(s["rotation"])) for s in seats]
    n = len(rads)
    if n < 3:
        return None

    random.seed(42)
    total_pairs = n * (n - 1) // 2
    if total_pairs <= max_pairs:
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
    else:
        pairs = [tuple(random.sample(range(n), 2)) for _ in range(max_pairs)]

    intersections = []
    for i, j in pairs:
        x1, y1, t1 = rads[i]
        x2, y2, t2 = rads[j]
        if sign == -1:
            d1x, d1y = math.sin(t1), -math.cos(t1)
            d2x, d2y = math.sin(t2), -math.cos(t2)
        else:
            d1x, d1y = -math.sin(t1), math.cos(t1)
            d2x, d2y = -math.sin(t2), math.cos(t2)

        det = d1x * d2y - d1y * d2x
        if abs(det) < 1e-8:
            continue
        t = ((x2 - x1) * d2y - (y2 - y1) * d2x) / det
        if t <= 0:
            continue
        intersections.append((x1 + t * d1x, y1 + t * d1y))

    if len(intersections) < 3:
        return None

    cx = float(np.median([p[0] for p in intersections]))
    cy = float(np.median([p[1] for p in intersections]))

    scx = float(np.mean([s["x"] for s in seats]))
    scy = float(np.mean([s["y"] for s in seats]))
    if math.hypot(cx - scx, cy - scy) > max_dist:
        return None

    return (cx, cy)


# ---------------------------------------------------------------------------
# K-gap clustering on radial distances
# ---------------------------------------------------------------------------

def _kgap_clusters(dists, k):
    """Split 1-D values into k clusters using the k-1 largest gaps."""
    n = len(dists)
    if n == 0 or k <= 0:
        return []
    order = np.argsort(dists).tolist()
    if k >= n:
        return [[idx] for idx in order]
    svals = np.array(dists)[order]
    gaps = np.diff(svals)
    splits = sorted(np.argsort(gaps)[::-1][:k - 1].tolist())
    clusters, start = [], 0
    for si in splits:
        clusters.append(order[start:si + 1])
        start = si + 1
    clusters.append(order[start:])
    return clusters


def _within_row_dups(clusters, seats):
    """Count total within-cluster duplicate seat numbers."""
    total = 0
    for cl in clusters:
        sns = [seats[i]["text"] for i in cl]
        total += len(sns) - len(set(sns))
    return total


def assign_rows_kgap(seats, labels, dists, max_extra=2, clamp=False):
    """Assign rows using k-gap clustering on distances.
    Try k from labels up to k + max_extra.  For each, run post-process
    duplicate fix and keep the result with fewest remaining dups.
    If clamp is True, force rows into the labeled range.
    """
    row_nums = sorted({int(lb["text"]) for lb in labels
                       if lb["text"].lstrip("-").isdigit()})
    if not row_nums:
        return None

    base_k = len(row_nums)
    min_row, max_row = row_nums[0], row_nums[-1]

    if clamp:
        clamp_range = (min_row, max_row)
    else:
        clamp_range = (min_row, max_row + max_extra)

    best_assignments = None
    best_dups = float("inf")

    for extra in range(max_extra + 1):
        k = base_k + extra
        if k > len(seats):
            break
        clusters = _kgap_clusters(dists, k)
        centroids = [(float(np.mean([dists[i] for i in cl])), cl)
                     for cl in clusters]
        centroids.sort(key=lambda x: x[0])

        assignments = [0] * len(seats)
        for rank, (_, cl) in enumerate(centroids):
            if rank < len(row_nums):
                rn = row_nums[rank]
            else:
                rn = row_nums[-1] + (rank - len(row_nums) + 1)
            for idx in cl:
                assignments[idx] = rn

        assignments = [max(clamp_range[0], min(clamp_range[1], a))
                       for a in assignments]
        assignments = _fix_row_duplicates(assignments, seats, dists,
                                         clamp_range)

        dups = 0
        row_groups = defaultdict(list)
        for i, rn in enumerate(assignments):
            row_groups[rn].append(seats[i]["text"])
        dups = sum(len(sns) - len(set(sns)) for sns in row_groups.values())

        if dups < best_dups:
            best_dups = dups
            best_assignments = assignments
        if dups == 0:
            break

    return best_assignments


# ---------------------------------------------------------------------------
# Fallback: K-gap with no labels
# ---------------------------------------------------------------------------

def assign_rows_uniform(seats, labels, dists, clamp=False):
    """Assign rows by grid-searching over (spacing, offset) to find
    the uniform binning that minimises within-row duplicate seat numbers."""
    row_nums = sorted({int(lb["text"]) for lb in labels
                       if lb["text"].lstrip("-").isdigit()})
    if not row_nums or len(row_nums) < 2:
        return None

    k = len(row_nums)
    d_sorted = sorted(dists)
    d_min, d_max = d_sorted[0], d_sorted[-1]
    d_range = d_max - d_min
    if d_range < 1e-6:
        return None

    base_spacing = d_range / (k - 1)
    best_assignments = None
    best_dups = float("inf")

    for sp_pct in range(70, 131, 2):
        spacing = base_spacing * sp_pct / 100.0
        if spacing < 1e-6:
            continue
        for off_pct in range(-60, 61, 3):
            offset = d_min + off_pct / 100.0 * spacing

            assignments = []
            for d in dists:
                bi = round((d - offset) / spacing)
                bi = max(0, min(k - 1, bi))
                assignments.append(row_nums[bi])

            rg = defaultdict(list)
            for i, rn in enumerate(assignments):
                rg[rn].append(seats[i]["text"])
            dups = sum(len(v) - len(set(v)) for v in rg.values())

            if dups < best_dups:
                best_dups = dups
                best_assignments = assignments
            if dups == 0:
                return best_assignments

    if best_assignments and clamp:
        mn, mx = row_nums[0], row_nums[-1]
        best_assignments = [max(mn, min(mx, a)) for a in best_assignments]

    return best_assignments


# ---------------------------------------------------------------------------
# Voronoi assignment anchored on RADNUMMER label positions
# ---------------------------------------------------------------------------

def assign_rows_voronoi(seats, labels, dists, center=None, max_extra=2,
                        clamp=False):
    """Assign rows via Voronoi binning using RADNUMMER label distances.

    Unlike k-gap (which splits at the largest data gaps), this places bin
    boundaries at the midpoints between label reference distances — so
    the bins are anchored to the known row positions.

    If *center* is given, each label's reference distance is computed as
    its own radial distance from that center (best when *dists* are also
    radial from the same center).  Otherwise the distance of the nearest
    seat to each label is used as the reference.
    """
    row_nums = sorted({int(lb["text"]) for lb in labels
                       if lb["text"].lstrip("-").isdigit()})
    if not row_nums or len(row_nums) < 2:
        return None

    rd = defaultdict(list)
    for lb in labels:
        try:
            rn = int(lb["text"])
        except ValueError:
            continue
        if center:
            ref = math.hypot(lb["x"] - center[0], lb["y"] - center[1])
        else:
            best_d = float("inf")
            ref = None
            for j, s in enumerate(seats):
                ed = math.hypot(lb["x"] - s["x"], lb["y"] - s["y"])
                if ed < best_d:
                    best_d = ed
                    ref = dists[j]
            if ref is None:
                continue
        rd[rn].append(ref)

    if len(rd) < 2:
        return None

    refs = sorted([(rn, float(np.median(ds))) for rn, ds in rd.items()],
                  key=lambda x: x[1])

    spacings = [refs[i + 1][1] - refs[i][1] for i in range(len(refs) - 1)]
    avg_sp = float(np.median(spacings))

    ext = list(refs)
    vmin, vmax = min(dists), max(dists)
    for _ in range(max_extra):
        if vmax > ext[-1][1] + avg_sp * 0.3:
            ext.append((ext[-1][0] + 1, ext[-1][1] + avg_sp))

    bounds = [(ext[i][1] + ext[i + 1][1]) / 2.0
              for i in range(len(ext) - 1)]

    min_row, max_row = row_nums[0], row_nums[-1]
    if clamp:
        cr = (min_row, max_row)
    else:
        cr = (min_row, ext[-1][0])

    assignments = []
    for d in dists:
        bi = 0
        for b in bounds:
            if d > b:
                bi += 1
            else:
                break
        bi = max(0, min(bi, len(ext) - 1))
        rn = ext[bi][0]
        rn = max(cr[0], min(cr[1], rn))
        assignments.append(rn)

    assignments = _fix_row_duplicates(assignments, seats, dists, cr)
    return assignments


def assign_fallback_kgap(seats, gcx, gcy, tier, k=6):
    dists = [math.hypot(s["x"] - gcx, s["y"] - gcy) for s in seats]
    n = len(dists)
    order = np.argsort(dists).tolist()
    svals = np.array(dists)[order]
    gaps = np.diff(svals)

    if len(gaps) < k - 1:
        k = len(gaps) + 1

    splits = sorted(np.argsort(gaps)[::-1][:k - 1].tolist())
    clusters, start = [], 0
    for si in splits:
        clusters.append(order[start:si + 1])
        start = si + 1
    clusters.append(order[start:])

    centroids = [float(np.mean([dists[i] for i in cl])) for cl in clusters]
    rank_order = np.argsort(centroids).tolist()

    start_row = 0 if tier in ("lower", "lower2", "extra_lower") else 6
    result = [0] * n
    for rank, ci in enumerate(rank_order):
        for idx in clusters[ci]:
            result[idx] = start_row + rank
    return result


# ---------------------------------------------------------------------------
# Post-process: fix remaining duplicates by moving boundary seats
# ---------------------------------------------------------------------------

def _try_cascade(assignments, seats, dists, row_map,
                 move_i, sn, from_rn, direction, clamp_range, depth=0):
    """Recursively move seat to adjacent row, cascading blockers."""
    if depth > 8:
        return False
    target_rn = from_rn + direction
    if clamp_range and (target_rn < clamp_range[0] or target_rn > clamp_range[1]):
        return False

    target_indices = row_map.get(target_rn, [])
    target_sns = {seats[j]["text"] for j in target_indices}

    if sn not in target_sns:
        assignments[move_i] = target_rn
        row_map[from_rn].remove(move_i)
        row_map.setdefault(target_rn, []).append(move_i)
        return True

    blockers = [j for j in target_indices if seats[j]["text"] == sn]
    if not blockers:
        return False

    target_med = (float(np.median([dists[j] for j in target_indices]))
                  if target_indices else 0)
    blocker = max(blockers, key=lambda j: abs(dists[j] - target_med))

    if _try_cascade(assignments, seats, dists, row_map,
                    blocker, sn, target_rn, direction, clamp_range, depth + 1):
        assignments[move_i] = target_rn
        row_map[from_rn].remove(move_i)
        row_map[target_rn].append(move_i)
        return True
    return False


def _fix_row_duplicates(assignments, seats, dists, clamp_range=None):
    """Fix within-row duplicate seat numbers via cascade moves."""
    assignments = list(assignments)

    for _ in range(200):
        row_map = defaultdict(list)
        for i, rn in enumerate(assignments):
            row_map[rn].append(i)

        moved = False
        for rn in sorted(row_map.keys()):
            indices = row_map[rn]
            sn_groups = defaultdict(list)
            for i in indices:
                sn_groups[seats[i]["text"]].append(i)

            for sn, group in sn_groups.items():
                if len(group) < 2:
                    continue

                row_med = float(np.median([dists[i] for i in indices]))
                group.sort(key=lambda i: abs(dists[i] - row_med), reverse=True)

                move_i = group[0]
                d_i = dists[move_i]
                direction = 1 if d_i > row_med else -1

                if _try_cascade(assignments, seats, dists, row_map,
                                move_i, sn, rn, direction, clamp_range):
                    moved = True
                    break
                if _try_cascade(assignments, seats, dists, row_map,
                                move_i, sn, rn, -direction, clamp_range):
                    moved = True
                    break
            if moved:
                break
        if not moved:
            break

    return assignments


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print(f"Reading DXF: {DXF_PATH}")
    seats, row_labels, wheelchair = parse_dxf(DXF_PATH)
    print(f"  Seats: {len(seats)},  Row labels: {len(row_labels)},  "
          f"Wheelchair: {len(wheelchair)}")

    gcx = float(np.mean([s["x"] for s in seats]))
    gcy = float(np.mean([s["y"] for s in seats]))
    print(f"  Global centroid: ({gcx:.0f}, {gcy:.0f})")

    seat_groups = defaultdict(list)
    for s in seats:
        seat_groups[(s["section"], s["tier"])].append(s)
    label_groups = defaultdict(list)
    for lb in row_labels:
        label_groups[(lb["section"], lb["tier"])].append(lb)

    # Estimate ONE center per section using ALL seats (all tiers combined)
    section_all = defaultdict(list)
    for s in seats:
        section_all[s["section"]].append(s)

    section_centers = {}
    for sec, all_seats in section_all.items():
        sign = _toward_center_sign(all_seats, gcx, gcy)
        center = estimate_center(all_seats, sign)
        section_centers[sec] = center
    print(f"  Centers estimated for {sum(1 for v in section_centers.values() if v)} / "
          f"{len(section_centers)} sections")

    results = []
    quality = {}

    for (section, tier), group in sorted(seat_groups.items()):
        label_tier = "lower" if tier in ("lower", "lower2", "extra_lower") else "upper"
        labels = label_groups.get((section, label_tier), [])

        center = section_centers.get(section)

        # Try both radial distance from center AND projection onto
        # section outward axis; keep the result with fewer within-row dups.
        scx = float(np.mean([s["x"] for s in group]))
        scy = float(np.mean([s["y"] for s in group]))
        dx, dy = scx - gcx, scy - gcy
        proj_len = math.hypot(dx, dy)
        axis = (dx / proj_len, dy / proj_len) if proj_len > 1e-6 else (1, 0)
        dists_proj = [(s["x"] - gcx) * axis[0] + (s["y"] - gcy) * axis[1]
                      for s in group]

        if center:
            cx, cy = center
            dists_radial = [math.hypot(s["x"] - cx, s["y"] - cy)
                            for s in group]
        else:
            dists_radial = dists_proj

        method = "kgap"
        assignments = None

        is_lower = tier in ("lower", "lower2", "extra_lower")
        max_extra = 0 if is_lower else 2
        clamp = is_lower

        # Third metric: projection onto rotation-derived across-row direction
        avg_rot_rad = math.radians(float(np.mean([s["rotation"] for s in group])))
        sign = _toward_center_sign(group, gcx, gcy)
        if sign == -1:
            rot_axis = (math.sin(avg_rot_rad), -math.cos(avg_rot_rad))
        else:
            rot_axis = (-math.sin(avg_rot_rad), math.cos(avg_rot_rad))
        dists_rot = [(s["x"] - gcx) * rot_axis[0] + (s["y"] - gcy) * rot_axis[1]
                     for s in group]

        if labels:
            def _count_wd(asgn, ss):
                rg = defaultdict(list)
                for i, rn in enumerate(asgn):
                    rg[rn].append(ss[i]["text"])
                return sum(len(v) - len(set(v)) for v in rg.values())

            def _label_acc(asgn, ss, lbs):
                correct = 0
                for lb in lbs:
                    try:
                        expected = int(lb["text"])
                    except ValueError:
                        continue
                    j = min(range(len(ss)),
                            key=lambda j: math.hypot(lb["x"] - ss[j]["x"],
                                                     lb["y"] - ss[j]["y"]))
                    if asgn[j] == expected:
                        correct += 1
                return correct

            candidates = []

            # K-gap on each distance metric
            for dv, mname in [
                (dists_radial, "radial"),
                (dists_proj, "proj"),
                (dists_rot, "rot"),
            ]:
                a = assign_rows_kgap(group, labels, dv,
                                     max_extra=max_extra, clamp=clamp)
                if a is not None:
                    wd = _count_wd(a, group)
                    la = _label_acc(a, group, labels)
                    candidates.append((wd, -la, mname, a, dv))

            # Uniform-spacing grid search on each distance metric
            for dv, mname in [
                (dists_radial, "u_rad"),
                (dists_proj, "u_proj"),
                (dists_rot, "u_rot"),
            ]:
                a = assign_rows_uniform(group, labels, dv, clamp=clamp)
                if a is not None:
                    wd = _count_wd(a, group)
                    la = _label_acc(a, group, labels)
                    candidates.append((wd, -la, mname, a, dv))

            # Voronoi using label's own radial distance from center
            if center:
                a = assign_rows_voronoi(group, labels, dists_radial,
                                        center=center,
                                        max_extra=max_extra, clamp=clamp)
                if a is not None:
                    wd = _count_wd(a, group)
                    la = _label_acc(a, group, labels)
                    candidates.append((wd, -la, "vor_c", a, dists_radial))

            # Voronoi using nearest-seat distance
            for dv, mname in [
                (dists_radial, "vor_rad"),
                (dists_proj, "vor_proj"),
                (dists_rot, "vor_rot"),
            ]:
                a = assign_rows_voronoi(group, labels, dv,
                                        center=None,
                                        max_extra=max_extra, clamp=clamp)
                if a is not None:
                    wd = _count_wd(a, group)
                    la = _label_acc(a, group, labels)
                    candidates.append((wd, -la, mname, a, dv))

            if candidates:
                candidates.sort(key=lambda c: (c[0], c[1]))
                _, _, method, assignments, dists_best = candidates[0]
            else:
                assignments = None

        if assignments is None:
            method = "kgap_fb"
            dists_best = dists_radial
            assignments = assign_fallback_kgap(group, gcx, gcy, tier)
            assignments = _fix_row_duplicates(assignments, group, dists_best, None)

        n_expected = len({int(lb["text"]) for lb in labels
                         if lb["text"].lstrip("-").isdigit()})
        found_rows = sorted(set(assignments))

        row_seats = defaultdict(list)
        for seat, rn in zip(group, assignments):
            row_seats[rn].append(seat["text"])
        within_dups = sum(len(sn) - len(set(sn)) for sn in row_seats.values())

        if labels and '_label_acc' in dir():
            la = _label_acc(assignments, group, labels)
            la_total = sum(1 for lb in labels
                           if lb["text"].lstrip("-").isdigit())
        else:
            la, la_total = 0, 0

        quality[(section, tier)] = dict(
            expected=n_expected, found=len(found_rows),
            rows=f"{found_rows[0]}-{found_rows[-1]}" if found_rows else "?",
            method=method, within_dups=within_dups,
            label_acc=la, label_total=la_total)

        tier_suffix = ""
        if tier == "lower2":
            tier_suffix = "b"
        elif tier == "extra_lower":
            tier_suffix = "e"

        for seat, rn in zip(group, assignments):
            results.append(dict(
                id=f"{section}{tier_suffix}-{rn}-{seat['text']}",
                section=f"{section}{tier_suffix}",
                row=int(rn), seat_number=seat["text"],
                tier=tier, x=round(seat["x"], 2), y=round(seat["y"], 2),
                rotation=round(seat["rotation"], 2)))

    for ws in wheelchair:
        results.append(dict(
            id=f"{ws['section']}-WC-{ws['text']}",
            section=ws["section"], row="WC", seat_number=ws["text"],
            tier="wheelchair", x=round(ws["x"], 2), y=round(ws["y"], 2),
            rotation=round(ws["rotation"], 2)))

    # --- Summary ---
    row_stats = defaultdict(lambda: dict(seats=0, rows=set()))
    for r in results:
        if r["row"] == "WC":
            continue
        key = f"{r['section']}-{r['tier']}"
        row_stats[key]["seats"] += 1
        row_stats[key]["rows"].add(r["row"])

    print(f"\n{'Group':<20s} {'Seats':>6s} {'Rows':>5s}  {'Range':8s}  "
          f"{'Exp':>4s} {'WDup':>5s} {'LAcc':>8s} {'Method':<11s}")
    print("-" * 85)
    for key in sorted(row_stats.keys()):
        s = row_stats[key]
        rows = sorted(s["rows"])
        rng = f"{rows[0]:>2d}-{rows[-1]:<2d}"
        sec, ti = key.rsplit("-", 1)
        q = quality.get((sec, ti), {})
        la_str = f"{q.get('label_acc', 0)}/{q.get('label_total', 0)}"
        print(f"  {key:<18s} {s['seats']:>6d} {len(rows):>5d}  {rng:<8s}  "
              f"{q.get('expected', '?'):>4}  {q.get('within_dups', 0):>5d}  "
              f"{la_str:>8s} {q.get('method', '?'):<11s}")

    total_seats = sum(1 for r in results if r["row"] != "WC")
    total_wc = sum(1 for r in results if r["row"] == "WC")
    unique_ids = set(r["id"] for r in results)
    duplicates = len(results) - len(unique_ids)

    print(f"\n  Total seats: {total_seats}  (+ {total_wc} wheelchair)")
    print(f"  Unique IDs:  {len(unique_ids)}")

    if duplicates:
        print(f"  Duplicate IDs: {duplicates}")
        id_counts = Counter(r["id"] for r in results)
        dups = [(k, v) for k, v in id_counts.items() if v > 1]
        sec_dup = defaultdict(int)
        for did, cnt in dups:
            sec_dup[did.split("-")[0]] += cnt - 1
        for sec in sorted(sec_dup):
            print(f"    Section {sec}: {sec_dup[sec]} extra")
        for did, cnt in sorted(dups)[:10]:
            print(f"    {did}: {cnt}x")
        if len(dups) > 10:
            print(f"    ... and {len(dups) - 10} more")
    else:
        print("  No duplicate IDs!")

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\n  Saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
